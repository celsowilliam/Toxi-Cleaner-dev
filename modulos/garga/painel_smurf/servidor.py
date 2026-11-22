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
- a página só PEDE a punição (punicao.py: letras, resumo, token de uso único); não existe rota de ban, resultado ou
  "É smurf? Sim/Não" que receba ID: a marcação no EMAC (categorizar.py) é disparada pelo próprio servidor depois do
  veredito (Não punir confirmado, ou punição concluída com as smurfs banidas), só para um par da lista desta busca;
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

from . import categorizar, coletor, leitor_cruzamento, leitor_par, pares, punicao

log = logging.getLogger("garga.painel_smurf")

CABECALHO_SESSAO = "X-Painel"
TEMPO_CONEXAO = 10          # s: ler o corpo sem limite prenderia a thread
LIMITE_CORPO = 64 * 1024
PORTA_PADRAO = 8770
VALIDADE_SESSAO_SEG = 12 * 3600     # depois disso, reabrir pelo menu do app renova
CHAVES_PENDENTES = 5                # cliques seguidos no menu: cada link vale uma vez, por 2 min
VALIDADE_CHAVE_SEG = 120
MAX_VISTOS = 5000
VIGIA_PUNICAO_SEG = 30 * 60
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
        self.punicao = punicao.Punicao()          # sem a ponte do app, nada é executado (501)
        # só na memória deste processo (nada em disco nem no navegador): pares vistos, decididos e a marcação no EMAC
        self._trava_lista = threading.Lock()
        self.vistos = set()                     # Steam dos pares já abertos (a lista pinta de outra cor)
        self.decididos = set()                  # id dos pares com veredito: somem da lista
        self.marcacoes = {}                     # id -> {"estado": marcando|ok|falhou, "mensagem"}
        self.marcar = categorizar.marcar
        self.preler_contas = leitor_par.preler
        self.pedir_resumo = leitor_par.pedir_resumo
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
            return self._link_com_chave_nova()

    def _link_com_chave_nova(self):
        """Chamar com a trava. Link com chave nova de uso único (2 min), trocada pela MESMA sessão."""
        self.chave = secrets.token_urlsafe(32)
        agora = time.monotonic()
        self._chaves = [(c, t) for c, t in self._chaves if agora - t <= VALIDADE_CHAVE_SEG]
        self._chaves = (self._chaves + [(self.chave, agora)])[-CHAVES_PENDENTES:]
        self.ultimo_uso = agora
        return f"{self.origem}/#k={self.chave}"

    def link_outro_navegador(self, _corpo):
        """"Abrir em outro navegador": quem já tem a sessão pede um link de uso único (2 min) para colar em outro
        navegador. A URL sem a chave não abre nada, de propósito."""
        with self._trava:
            if not self.sessao:
                return 401, {"ok": False, "erro": "sem_sessao"}
            return 200, {"ok": True, "link": self._link_com_chave_nova(), "validade_seg": VALIDADE_CHAVE_SEG}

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
            reler = leitor_par.pedido_reler(corpo, len(contas))   # True (todas), letras (só essas) ou False
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        with self._trava_acao:
            if self.ocupado():
                return 409, {"ok": False, "erro": "Espere a leitura em andamento terminar."}
            estado = leitor_par.EstadoPar(pid, contas)
            estado.atualizar(estado="buscando", mensagem="Abrindo as contas...")
            self.estado_par = estado
            self.criar_leitor(pid, contas, estado, invisivel=self.invisivel(), reler=reler).start()
        if pid is not None:
            with self._trava_lista:
                if len(self.vistos) < MAX_VISTOS:
                    self.vistos.update(contas)
        return 202, {"ok": True}

    # ---------------------------------------------------------------- lista: vistos, decididos, resumo, pré-leitura
    def foto_estado(self):
        d = self.estado.foto()
        with self._trava_lista:
            d["pares"] = [p for p in d["pares"] if p.get("id") is None or p.get("id") not in self.decididos]
            d["vistos"] = sorted(self.vistos)
            d["marcacoes"] = [{"id": k, **v} for k, v in list(self.marcacoes.items())[-10:]]
        return d

    def marcar_visto(self, corpo):
        steam = str(corpo.get("steam") or "")
        if not leitor_par._STEAM.fullmatch(steam):
            return 400, {"ok": False, "erro": "Steam inválido."}
        with self._trava_lista:
            if len(self.vistos) < MAX_VISTOS:
                self.vistos.add(steam)
        return 200, {"ok": True}

    def resumo(self, corpo):
        """Cartão do mouse em cima da Steam (como o do EMAC). Já conhecido: 200; senão começa a ler e devolve 202."""
        try:
            r = self.pedir_resumo(str(corpo.get("steam") or ""), invisivel=self.invisivel())
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        return (200, {"ok": True, "resumo": r}) if r is not None else (202, {"ok": True, "pendente": True})

    def preler(self, corpo):
        """Lê em segundo plano as contas dos próximos pares (até 2), para a seta abrir na hora."""
        lista = corpo.get("pares")
        if not isinstance(lista, list) or len(lista) > 2:
            return 400, {"ok": False, "erro": "Pares inválidos."}
        steams = []
        for item in lista:
            try:
                _, contas = leitor_par.validar_par(item if isinstance(item, dict) else {})
            except ValueError as e:
                return 400, {"ok": False, "erro": str(e)}
            steams.extend(contas)
        invisivel = self.invisivel()
        threading.Thread(target=self._preler_seguro, args=(steams, invisivel), daemon=True,
                         name="garga-painel-smurf-preler").start()
        return 202, {"ok": True}

    def _preler_seguro(self, steams, invisivel):
        try:
            self.preler_contas(steams, invisivel=invisivel)
        except Exception as e:
            log.info("Painel de Smurf: pré-leitura parou (%s)", type(e).__name__)

    # ---------------------------------------------------------------- punir (o app executa; a página só pede)
    def definir_ponte(self, ponte):
        self.punicao.ponte = ponte

    def punir_estado(self):
        return 200, {"ok": True, **self.punicao.opcoes()}

    def punir_preparar(self, corpo):
        """"Não punir" vem duas vezes: a primeira só mostra o resumo; com `confirmado: true` o par sai da lista e é
        marcado "Não" no EMAC."""
        foto = self.estado_par.foto()
        status, dados = self.punicao.preparar(corpo, foto)
        if status == 200 and dados.get("sem_acao") and corpo.get("confirmado") is True:
            dados = {**dados, "marcando": self._decidir(foto, "nao", corpo.get("steams"))}
        return status, dados

    def punir_confirmar(self, corpo):
        foto = self.estado_par.foto()
        status, dados = self.punicao.confirmar(corpo, foto)
        if status == 202 and foto.get("id") is not None and self.punicao.ultimo_pedido:
            threading.Thread(target=self._vigiar_punicao, args=(foto, self.punicao.ultimo_pedido), daemon=True,
                             name="garga-painel-smurf-vigia").start()
        return status, dados

    def _vigiar_punicao(self, foto, pedido, passo=2.0, limite=None, dormir=time.sleep, agora=time.monotonic):
        """Espera o app terminar a punição. Só com TODAS as smurfs do pedido "concluido" o par vira "Sim" no EMAC e
        sai da lista. Recusada, falha, interrompida ou demorada demais: o par fica na lista e nada é marcado."""
        fim = agora() + (VIGIA_PUNICAO_SEG if limite is None else limite)
        while agora() < fim:
            dormir(passo)
            ex = self.punicao.execucao()
            if not ex:
                continue
            if ex.get("estado") == "recusada":
                return False
            if ex.get("estado") == "aceita" or ex.get("em_curso"):
                continue
            estados = {a.get("id"): a.get("estado") for a in ex.get("alvos") or []}
            smurfs = list(pedido.get("smurfs_ids") or [])
            if smurfs and all(estados.get(x) == "concluido" for x in smurfs):
                return self._decidir(foto, "sim", pedido.get("steams"))
            return False
        return False

    def _decidir(self, foto, resposta, steams_pagina):
        """Veredito dado: o par some da lista e o EMAC é marcado em segundo plano. Só para um par DESTA busca, com as
        mesmas Steam que o servidor leu E que a página mostra (`steams_pagina`: com duas abas, o estado lido é o da
        última que abriu um par). O Comparar contas não tem par no EMAC: não marca nada. Devolve se vai marcar."""
        if not punicao.par_da_pagina_confere({"steams": steams_pagina}, list(foto.get("steams") or [])):
            return False
        pid = foto.get("id")
        steams = list(foto.get("steams") or [])[:2]
        if pid is None or len(steams) != 2:
            return False
        par = next((p for p in self.estado.foto().get("pares") or [] if p.get("id") == pid), None)
        if par is None or {par.get("steam_a"), par.get("steam_b")} != set(steams):
            return False
        with self._trava_lista:
            if pid in self.decididos:
                return False                    # duplo clique / vigia repetida: marca uma vez só
            self.decididos.add(pid)
            self.marcacoes[pid] = {"estado": "marcando", "mensagem": "Marcando no EMAC..."}
        invisivel = self.invisivel()

        def rodar():
            try:
                ok, mensagem = self.marcar(par["steam_a"], par["steam_b"], resposta, invisivel=invisivel)
            except Exception:
                log.exception("Painel de Smurf: marcação no EMAC falhou")
                ok, mensagem = False, "Não marquei no EMAC. Marque lá."
            with self._trava_lista:
                self.marcacoes[pid] = {"estado": "ok" if ok else "falhou", "mensagem": mensagem}

        threading.Thread(target=rodar, daemon=True, name="garga-painel-smurf-marcar").start()
        return True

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
                return self._json(200, {"ok": True, **self.dono.foto_estado()})
            if caminho == "/api/par":
                return self._json(200, {"ok": True, **self.dono.estado_par.foto()})
            if caminho == "/api/cruzar":
                return self._json(200, {"ok": True, **self.dono.estado_cruzamento.foto()})
            if caminho == "/api/punir":
                status, dados = self.dono.punir_estado()
                return self._json(status, dados)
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
                 "/api/cancelar": self.dono.cancelar, "/api/punir/preparar": self.dono.punir_preparar,
                 "/api/punir/confirmar": self.dono.punir_confirmar, "/api/resumo": self.dono.resumo,
                 "/api/preler": self.dono.preler, "/api/visto": self.dono.marcar_visto,
                 "/api/link": self.dono.link_outro_navegador}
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


def abrir_no_navegador(invisivel=lambda: True, punir=None):
    """`punir` é a ponte do app (ver `punicao.Punicao`). Sem ela o Painel continua só leitura."""
    import webbrowser
    p = painel(invisivel)
    if punir is not None:
        p.definir_ponte(punir)
    url = p.iniciar()
    webbrowser.open(url)
    return url


def encerrar():
    if _painel["p"] is not None:
        _painel["p"].encerrar()
