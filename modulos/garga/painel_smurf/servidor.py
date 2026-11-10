"""Servidor local do Painel de Smurf: entrega a página (React, já compilada) e os dados dela, só neste PC.

Requisitos do Cyber (cada um tem teste em tests/garga/test_painel_smurf_servidor.py):
- escuta só em 127.0.0.1, na porta fixa 8770 (se outro programa a ocupa, porta aleatória), e só fecha junto com o
  app: fechar uma aba ou ficar parado não desliga nada (o staff abre várias abas e dá F5);
- bind exclusivo (sem SO_REUSEADDR; SO_EXCLUSIVEADDRUSE no Windows) e tempo limite por conexão;
- chave nova a cada clique no menu, no fragmento da URL (#k=...), de USO ÚNICO, trocada pela sessão do servidor;
  a sessão é UMA por abertura do app (todas as abas usam a mesma) e a página a guarda no localStorage da própria
  origem (127.0.0.1:porta: isola porta, ao contrário do cookie, que outro servidor em 127.0.0.1 receberia) e manda no
  cabeçalho X-Painel; reabrir o app gera outra sessão (a guardada no navegador perde o valor); toda rota de dados
  exige a sessão; comparação com hmac.compare_digest; nada disso vai para log;
- Host exato 127.0.0.1:<porta> (senão 421, contra DNS rebinding) e nenhum cabeçalho CORS;
- nada muda estado por GET; POST só com JSON, Origin igual à própria origem, sem Sec-Fetch-Site cross-site e
  corpo de até 64 KB;
- a página NÃO pune: não existe rota de punição, ban, resultado ou "É smurf? Sim/Não";
- arquivos só de uma lista fixa montada na abertura (sem caminho vindo do navegador), sem listagem de pasta,
  sem stack trace na resposta; Cache-Control no-store, CSP, nosniff, no-referrer, sem iframe.
"""
import hmac
import json
import logging
import mimetypes
import os
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import coletor, leitor_cruzamento, leitor_par, pares

log = logging.getLogger("garga.painel_smurf")

CABECALHO_SESSAO = "X-Painel"
TEMPO_CONEXAO = 10          # s: ler o corpo sem limite prenderia a thread
LIMITE_CORPO = 64 * 1024
PORTA_PADRAO = 8770
VALIDADE_SESSAO_SEG = 12 * 3600     # depois disso, reabrir pelo menu do app renova
CHAVES_PENDENTES = 5                # cliques seguidos no menu: cada link vale uma vez, por 2 min
VALIDADE_CHAVE_SEG = 120
CSP = ("default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2"}


def pasta_estatica():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "modulos", "garga", "painel_smurf", "estatico")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "estatico")


def arquivos_permitidos(pasta):
    """{'/caminho/na/url': caminho no disco} de tudo o que a página pode pedir, montado uma vez na abertura."""
    mapa = {}
    for raiz, _, nomes in os.walk(pasta):
        for nome in nomes:
            ext = os.path.splitext(nome)[1].lower()
            if ext not in TIPOS:
                continue
            completo = os.path.join(raiz, nome)
            url = "/" + os.path.relpath(completo, pasta).replace(os.sep, "/")
            mapa[url] = completo
    if "/index.html" in mapa:
        mapa["/"] = mapa["/index.html"]
    return mapa


class ServidorExclusivo(ThreadingHTTPServer):
    """Ninguém mais (nem outro usuário do Windows) consegue ligar na mesma porta enquanto o painel está aberto."""
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class PainelSmurf:
    """Uma instância por app. `iniciar()` devolve a URL para abrir no navegador (com a chave no fragmento)."""

    def __init__(self, pasta=None, criar_coletor=None, invisivel=lambda: True, criar_leitor=None, porta=PORTA_PADRAO):
        self.pasta = pasta or pasta_estatica()
        self.criar_coletor = criar_coletor or coletor.ColetorPares
        self.criar_leitor = criar_leitor or leitor_par.LeitorPar
        self.estado_par = leitor_par.EstadoPar()
        self.criar_cruzamento = leitor_cruzamento.LeitorCruzamento
        self.estado_cruzamento = leitor_cruzamento.EstadoCruzamento()
        self.porta_desejada = porta
        self.invisivel = invisivel
        self.estado = coletor.EstadoBusca()
        self._servidor = None
        self._thread = None
        self._trava = threading.Lock()
        self._trava_acao = threading.Lock()     # checar "ocupado" e começar a leitura num passo só
        self.chave = None
        self._chaves = []                       # [(chave, instante)] ainda não trocadas
        self.sessao = None
        self.sessao_criada = 0.0
        self.ultimo_uso = time.monotonic()

    # ---------------------------------------------------------------- ciclo de vida
    @property
    def porta(self):
        servidor = self._servidor
        return servidor.server_address[1] if servidor else None

    @property
    def origem(self):
        return f"http://127.0.0.1:{self.porta}"

    def iniciar(self):
        with self._trava:
            if self._servidor is None:
                self.arquivos = arquivos_permitidos(self.pasta)
                painel = self

                class _Handler(Manipulador):
                    dono = painel

                self._servidor = self._ligar(_Handler)
                self._thread = threading.Thread(target=self._servidor.serve_forever, daemon=True,
                                                name="garga-painel-smurf-http")
                self._thread.start()
                self.sessao = None
                log.info("Painel de Smurf aberto em 127.0.0.1:%d", self.porta)
            if not self.sessao or time.monotonic() - self.sessao_criada > VALIDADE_SESSAO_SEG:
                self.sessao = secrets.token_urlsafe(32)     # uma por abertura do app: todas as abas usam esta
                self.sessao_criada = time.monotonic()
            # a cada clique no menu: chave nova de uso único (as abas abertas continuam) e dados das contas relidos
            leitor_par.limpar_cache()
            self.chave = secrets.token_urlsafe(32)
            agora = time.monotonic()
            self._chaves = [(c, t) for c, t in self._chaves if agora - t <= VALIDADE_CHAVE_SEG]
            self._chaves = (self._chaves + [(self.chave, agora)])[-CHAVES_PENDENTES:]
            self.ultimo_uso = agora
            return f"{self.origem}/#k={self.chave}"

    def encerrar(self):
        with self._trava:
            servidor, self._servidor = self._servidor, None
            self.chave = self.sessao = None
            self._chaves = []
        self.estado.cancelar.set()
        self.estado_par.cancelar.set()
        self.estado_cruzamento.cancelar.set()
        if servidor is not None:
            servidor.shutdown()
            servidor.server_close()
            log.info("Painel de Smurf fechado")

    def _ligar(self, handler):
        """Porta fixa (endereço igual em todas as abas e depois de F5); ocupada por outro programa, porta aleatória."""
        if self.porta_desejada:
            try:
                return ServidorExclusivo(("127.0.0.1", self.porta_desejada), handler)
            except OSError:
                log.warning("Porta %d ocupada por outro programa: Painel de Smurf em porta aleatória",
                            self.porta_desejada)
        return ServidorExclusivo(("127.0.0.1", 0), handler)

    def trocar_chave(self, enviada):
        """Chave do link (uso único) -> sessão. Depois da primeira troca a chave deixa de valer."""
        enviada = str(enviada or "").encode()
        with self._trava:
            agora = time.monotonic()
            for i, (chave, t) in enumerate(self._chaves):
                if agora - t <= VALIDADE_CHAVE_SEG and hmac.compare_digest(enviada, chave.encode()):
                    del self._chaves[i]
                    if self.chave == chave:
                        self.chave = None
                    return self.sessao
            return None

    # ---------------------------------------------------------------- ações
    def buscar(self, corpo):
        try:
            desde, ate = pares.ler_intervalo(corpo.get("desde"), corpo.get("ate"))
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        with self._trava_acao:
            if self.ocupado():
                return 409, {"ok": False, "erro": "Já tem uma busca em andamento."}
            estado = coletor.EstadoBusca()
            estado.atualizar(estado="buscando", intervalo={"desde": corpo.get("desde"), "ate": corpo.get("ate")})
            self.estado = estado
            self.criar_coletor(desde, ate, estado, hwid=bool(corpo.get("hwid", True)), ip=bool(corpo.get("ip", True)),
                               invisivel=self.invisivel()).start()
        return 202, {"ok": True}

    def ocupado(self):
        return self.estado.ocupado() or self.estado_par.ocupado() or self.estado_cruzamento.ocupado()

    def cruzar(self, corpo):
        """'As partidas se cruzam?' do par já aberto (só leitura; mesmo navegador: uma leitura por vez)."""
        try:
            steams, meses = leitor_cruzamento.validar(corpo)
            gcs = leitor_cruzamento.ids_da_gc(steams)
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        with self._trava_acao:
            if self.ocupado():
                return 409, {"ok": False, "erro": "Espere a leitura em andamento terminar."}
            estado = leitor_cruzamento.EstadoCruzamento()
            estado.atualizar(estado="buscando", mensagem="Lendo as partidas...", steams=steams,
                             steam_a=steams[0], steam_b=steams[1])
            self.estado_cruzamento = estado
            self.criar_cruzamento(steams, gcs, meses, estado, invisivel=self.invisivel()).start()
        return 202, {"ok": True}

    def ver_par(self, corpo):
        """Lê as duas contas do par (só leitura). Uma leitura de par por vez, e nunca junto com a busca de pares
        (as duas usam o mesmo navegador)."""
        try:
            pid, contas = leitor_par.validar_par(corpo)
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        with self._trava_acao:
            if self.ocupado():
                return 409, {"ok": False, "erro": "Espere a leitura em andamento terminar."}
            estado = leitor_par.EstadoPar(pid, contas)
            estado.atualizar(estado="buscando", mensagem="Abrindo as contas...")
            self.estado_par = estado
            self.criar_leitor(pid, contas, estado, invisivel=self.invisivel(), reler=corpo.get("reler") is True).start()
        return 202, {"ok": True}

    def cancelar(self, _corpo):
        self.estado.cancelar.set()
        self.estado_par.cancelar.set()
        self.estado_cruzamento.cancelar.set()
        return 200, {"ok": True}


class Manipulador(BaseHTTPRequestHandler):
    dono: PainelSmurf = None
    server_version = "PainelSmurf"
    sys_version = ""
    timeout = TEMPO_CONEXAO

    def log_message(self, *args):       # o padrão escreve a URL (com a rota) no stderr: aqui não registra nada
        pass

    # ---------------------------------------------------------------- respostas
    def _cabecalhos_comuns(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")

    def _enviar(self, status, corpo=b"", tipo="text/plain; charset=utf-8", extra=None):
        self.send_response(status)
        self._cabecalhos_comuns()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def _json(self, status, dados, extra=None):
        self._enviar(status, json.dumps(dados, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                     extra)

    # ---------------------------------------------------------------- checagens
    def _host_ok(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.dono.porta}"

    def _sessao_ok(self):
        sessao = self.dono.sessao
        if not sessao or time.monotonic() - self.dono.sessao_criada > VALIDADE_SESSAO_SEG:
            return False
        enviada = self.headers.get(CABECALHO_SESSAO) or ""
        return hmac.compare_digest(enviada.encode(), sessao.encode())

    def _post_ok(self):
        if self.headers.get("Origin") != self.dono.origem:
            return False
        if (self.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return False
        return (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() == "application/json"

    def _corpo(self):
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if tamanho < 0 or tamanho > LIMITE_CORPO:
            return None
        try:
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            return None
        return dados if isinstance(dados, dict) else None

    # ---------------------------------------------------------------- rotas
    def do_GET(self):
        try:
            self._get()
        except Exception:
            log.exception("Painel de Smurf: erro no GET")
            self._enviar(500, b"Erro interno.")

    def do_POST(self):
        try:
            self._post()
        except Exception:
            log.exception("Painel de Smurf: erro no POST")
            self._enviar(500, b"Erro interno.")

    def _metodo_nao_permitido(self):
        self._enviar(405, b"Metodo nao permitido.", extra={"Allow": "GET, POST"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _metodo_nao_permitido

    def _get(self):
        if not self._host_ok():
            return self._enviar(421, b"Host invalido.")
        caminho = self.path.split("?", 1)[0].split("#", 1)[0]
        if caminho.startswith("/api/"):
            if not self._sessao_ok():
                return self._json(401, {"ok": False, "erro": "sem_sessao"})
            self.dono.ultimo_uso = time.monotonic()
            if caminho == "/api/estado":
                return self._json(200, {"ok": True, **self.dono.estado.foto()})
            if caminho == "/api/par":
                return self._json(200, {"ok": True, **self.dono.estado_par.foto()})
            if caminho == "/api/cruzar":
                return self._json(200, {"ok": True, **self.dono.estado_cruzamento.foto()})
            return self._json(404, {"ok": False, "erro": "rota"})
        arquivo = self.dono.arquivos.get(caminho)
        if arquivo is None:
            return self._enviar(404, b"Nao encontrado.")
        with open(arquivo, "rb") as f:
            corpo = f.read()
        self._enviar(200, corpo, TIPOS.get(os.path.splitext(arquivo)[1].lower()) or mimetypes.guess_type(arquivo)[0])

    def _post(self):
        if not self._host_ok():
            return self._enviar(421, b"Host invalido.")
        if not self._post_ok():
            return self._json(403, {"ok": False, "erro": "origem"})
        corpo = self._corpo()
        if corpo is None:
            return self._json(400, {"ok": False, "erro": "corpo"})
        caminho = self.path.split("?", 1)[0]
        if caminho == "/api/sessao":
            sessao = self.dono.trocar_chave(corpo.get("chave"))
            if sessao is None:
                return self._json(403, {"ok": False, "erro": "chave"})
            return self._json(200, {"ok": True, "sessao": sessao})
        if not self._sessao_ok():
            return self._json(401, {"ok": False, "erro": "sem_sessao"})
        self.dono.ultimo_uso = time.monotonic()
        rotas = {"/api/buscar": self.dono.buscar, "/api/par": self.dono.ver_par, "/api/cruzar": self.dono.cruzar,
                 "/api/cancelar": self.dono.cancelar}
        acao = rotas.get(caminho)
        if acao is None:
            return self._json(404, {"ok": False, "erro": "rota"})
        status, dados = acao(corpo)
        return self._json(status, dados)


_painel = {"p": None}


def painel(invisivel=lambda: True):
    if _painel["p"] is None:
        _painel["p"] = PainelSmurf(invisivel=invisivel)
    return _painel["p"]


def abrir_no_navegador(invisivel=lambda: True):
    import webbrowser
    url = painel(invisivel).iniciar()
    webbrowser.open(url)
    return url


def encerrar():
    if _painel["p"] is not None:
        _painel["p"].encerrar()
