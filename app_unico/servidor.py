"""Servidor local do app único (regra A, B e E).

- Só 127.0.0.1; Host EXATO `127.0.0.1:<porta>` (421); Origin exato nos POST (403); POST só com JSON de até 64 KB (413/415);
  sem CORS (nenhum `Access-Control-*`, OPTIONS não existe); CSP `'self'`; `no-store`.
- `/api/sessao`  : troca a chave de abertura (uso único) por um token `ler`.
- `/api/<secao>/<rota>` : POST JSON. ROTAS_LER e ROTAS_LOCAIS (escrita só neste PC) pedem token `ler`; ROTAS_AGIR (ação real) pedem token `acao` (uso único) e, até
  o passo 8, respondem 501 SEM chamar a função da seção.
- `/api/acao/preparar` (token `ler`) e `/api/acao/confirmar` (token `acao`): reservadas para o passo 8; hoje 501.
- `/arquivo/<id>?t=<token arquivo>`: arquivos registrados (regra B).
- GET do resto: estáticos de app_unico/estatico/ (ou do placeholder, se não houver build).
- Log: só método, rota-modelo, status e tipo da exceção (E1/E2). Nunca caminho bruto, query, corpo, token ou Steam.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple
from urllib.parse import unquote, urlsplit, parse_qs

from . import config
from . import acesso, falhas_fundo
from .arquivos import IndiceArquivos, intervalo
from toxigarga_core import erros

from .contrato import ErroDeRota, NOME_VALIDO, Registro
from .tokens import Tokens

log = logging.getLogger("app_unico.servidor")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; media-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
       f"frame-src http://{config.HOST}:{config.PORTA_PAGINAS} http://{config.HOST}:{config.PORTA_REPLAY}")      # só o Replay entra em iframe
CSP_ARQUIVO = "default-src 'none'; sandbox"
_TIPOS_ESTATICOS = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".ico": "image/x-icon",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".map": "application/json", ".txt": "text/plain; charset=utf-8",
}
_ID_ARQUIVO = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class Servidor:
    def __init__(self, porta: int, registro: Registro, tokens: Tokens, indice: Optional[IndiceArquivos] = None,
                 pasta_estatico: str = config.PASTA_ESTATICO, pasta_placeholder: str = config.PASTA_PLACEHOLDER,
                 tempo_socket_s: float = config.TEMPO_SOCKET_S, fluxo=None):
        self.fluxo = fluxo                                      # passo 8 (acoes_fluxo.Fluxo); None = nenhuma ação existe
        self.porta = int(porta)
        self.tempo_socket_s = float(tempo_socket_s)
        self.registro, self.tokens, self.indice = registro, tokens, indice
        if indice is not None:                                  # regra B: as seções que servem arquivo recebem o MESMO índice do servidor
            registro.ligar_indice(indice)
        self.host_exato = f"{config.HOST}:{self.porta}"
        self.origem_exata = f"http://{self.host_exato}"
        raiz = pasta_estatico if os.path.isfile(os.path.join(pasta_estatico, "index.html")) else pasta_placeholder
        self.raiz_estatico = os.path.realpath(raiz)
        self._http: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    # -- ciclo de vida ---------------------------------------------------------------------------------
    def iniciar(self) -> None:
        servidor = self

        class Manipulador(_Manipulador):
            app = servidor
            timeout = servidor.tempo_socket_s          # socket parado além disso: a conexão cai (BaseHTTPRequestHandler)

        class HTTP(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

        self._http = HTTP((config.HOST, self.porta), Manipulador)
        self._thread = threading.Thread(target=self._http.serve_forever, name="ServidorAppUnico", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        if self._http is not None:
            self._http.shutdown()
            self._http.server_close()
            self._http = None
            self.registro.encerrar()              # depois de fechar a porta: nada novo entra

    def url_abertura(self, chave: str) -> str:
        return f"{self.origem_exata}/#k={chave}"


class _Manipulador(BaseHTTPRequestHandler):
    app: Servidor
    server_version = "AppUnico"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    # nunca o log padrão (ele imprime a linha de requisição inteira, com query e caminho)
    def log_message(self, formato, *args):
        pass

    # -- respostas -------------------------------------------------------------------------------------
    def _cabecalhos_base(self, csp: str = CSP) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", csp)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")

    def _registrar(self, rota: str, status: int, extra: str = "") -> None:
        # tempo da rota (10/12): só aparece quando passa de 400 ms, para o log mostrar onde o app está lento
        ms = int((time.monotonic() - getattr(self, "_t0", time.monotonic())) * 1000)
        log.info("%s %s -> %d%s%s", self.command, rota, status, f" ({extra})" if extra else "", f" [{ms} ms]" if ms > 400 else "")

    def _json(self, status: int, corpo: dict, rota: str = "?", extra: str = "") -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self._cabecalhos_base()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(dados)
        self._registrar(rota, status, extra)

    def _erro(self, status: int, codigo: str, rota: str = "?") -> None:
        self._json(status, {"erro": codigo}, rota)

    def _falha(self, status: int, codigo: str, rota: str, causa: BaseException) -> None:
        """Falha de verdade: a tela recebe a explicação em português; o log, o detalhe técnico sem dado sensível."""
        log.warning("rota %s falhou: %s", rota, erros.detalhe_tecnico(causa))
        self._json(status, {"erro": codigo, "falha": erros.explicar(causa), "tecnico": erros.detalhe_tecnico(causa)}, rota)

    # -- verbos ----------------------------------------------------------------------------------------
    def do_GET(self):
        self._despachar()

    def do_HEAD(self):
        self._despachar()

    def do_POST(self):
        self._t0 = time.monotonic()
        self._despachar()

    def _nao_permitido(self):
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD, POST")
        self.send_header("Content-Length", "0")
        self._cabecalhos_base()
        self.end_headers()
        self._registrar("?", 405)

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _nao_permitido      # sem preflight de CORS: OPTIONS não existe

    # -- despacho --------------------------------------------------------------------------------------
    def _despachar(self) -> None:
        try:
            if (self.headers.get("Host") or "") != self.app.host_exato:                      # A1
                return self._erro(421, "host_invalido")
            partes = urlsplit(self.path)
            caminho = partes.path
            if self.command == "POST":
                if caminho == "/api/sessao":
                    return self._sessao()
                if caminho.startswith("/api/"):
                    return self._api(caminho)
                return self._erro(404, "nao_encontrado")
            if caminho.startswith("/arquivo/"):
                return self._arquivo(caminho, parse_qs(partes.query))
            if caminho.startswith("/api/"):
                return self._erro(405, "use_post", "/api")
            return self._estatico(caminho)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:                                  # E2: só o tipo da exceção
            log.warning("erro interno (%s)", type(e).__name__)
            try:
                self._erro(500, "erro_interno")
            except Exception:
                pass

    # -- POST: validações comuns (A1) ------------------------------------------------------------------
    def _ler_corpo_json(self, rota: str) -> Optional[dict]:
        """None quando já respondeu com o erro. Confere Origin, Content-Type e tamanho ANTES de ler o corpo."""
        if (self.headers.get("Origin") or "") != self.app.origem_exata:
            self._erro(403, "origem_invalida", rota)
            return None
        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if tipo != "application/json":
            self._erro(415, "so_json", rota)
            return None
        if self.headers.get("Transfer-Encoding"):
            self._erro(411, "tamanho_obrigatorio", rota)
            return None
        bruto = self.headers.get("Content-Length")
        if bruto is None or not (bruto.isascii() and bruto.isdigit()):
            self._erro(411, "tamanho_obrigatorio", rota)
            return None
        n = int(bruto)
        if n > config.LIMITE_CORPO:
            self._erro(413, "corpo_grande", rota)
            return None
        dados = self.rfile.read(n) if n else b""
        try:
            obj = json.loads(dados.decode("utf-8")) if dados else {}
        except (ValueError, UnicodeDecodeError):
            self._erro(400, "json_invalido", rota)
            return None
        if not isinstance(obj, dict):
            self._erro(400, "json_invalido", rota)
            return None
        return obj

    def _token(self) -> str:
        h = self.headers.get("Authorization") or ""
        return h[7:].strip() if h.lower().startswith("bearer ") else ""

    def _exigir(self, escopo: str, rota: str) -> Optional[dict]:
        """Valida o token no escopo. None se já respondeu 401/403."""
        res, dados = self.app.tokens.validar(self._token(), escopo)
        if res == "ausente":
            self._erro(401, "nao_autenticado", rota)
            return None
        if res == "usado":
            self._erro(403, "token_ja_usado", rota)
            return None
        if res == "escopo":
            self._erro(403, "escopo_invalido", rota)
            return None
        return dados

    # -- /api/sessao (A3) ------------------------------------------------------------------------------
    def _sessao(self) -> None:
        corpo = self._ler_corpo_json("/api/sessao")
        if corpo is None:
            return
        troca = self.app.tokens.trocar_chave(str(corpo.get("chave") or ""))
        if troca is None:
            return self._erro(403, "chave_invalida", "/api/sessao")
        token, vence = troca
        self._json(200, {"token": token, "expira_em": vence}, "/api/sessao")

    # -- /api/<secao>/<rota> ---------------------------------------------------------------------------
    def _api(self, caminho: str) -> None:
        pedacos = caminho.split("/")          # ["", "api", secao, rota]
        if len(pedacos) != 4 or not NOME_VALIDO.match(pedacos[2]) or not NOME_VALIDO.match(pedacos[3]):
            return self._erro(404, "nao_encontrado", "/api/?")
        secao, nome = pedacos[2], pedacos[3]
        rota = f"/api/{secao}/{nome}"
        corpo = self._ler_corpo_json(rota)
        if corpo is None:
            return

        if secao == "acao" and nome in ("preparar", "confirmar"):         # passo 8
            dados = self._exigir("ler" if nome == "preparar" else "acao", rota)
            if dados is None:
                return
            fluxo = self.app.fluxo
            if not config.ACOES_REAIS_LIGADAS or fluxo is None:
                return self._erro(501, "acao_real_desligada", rota)
            if "secao" in corpo:      # M5: um desenho só ({tipo, ...}). O pedido por seção (Ferramentas) segue desligado
                return self._erro(501, "acao_de_secao_desligada", rota)
            if not self._liberado(secao, nome, corpo, "agir", rota):
                return
            if nome == "preparar":
                return self._responder(rota, lambda: fluxo.preparar(corpo))
            return self._responder(rota, lambda: fluxo.confirmar(corpo, dados.get("pedido")))

        achada = self.app.registro.buscar(secao, nome)
        if achada is None:
            if self._exigir("ler", rota) is None:                         # não revela que a rota não existe a quem não logou
                return
            return self._erro(404, "nao_encontrado", rota)
        escopo, funcao = achada
        if escopo == "agir":
            if (secao, nome) in config.ROTAS_AGIR_LIBERADAS:             # lista fechada (config): token `acao`, uso único
                if not config.ACOES_REAIS_LIGADAS:                        # desligador geral: 501 SEM chamar a função
                    return self._erro(501, "acao_real_desligada", rota)
                dados = self._exigir("acao", rota)
                if dados is None or not self._liberado(secao, nome, corpo, escopo, rota):
                    return
                return self._responder(rota, lambda: funcao(corpo, dados.get("pedido")))
            if self._exigir("acao", rota) is None:
                return
            return self._erro(501, "acao_real_desligada", rota)           # a função NÃO é chamada (passo 8)
        # "ler" e "local" (escrita só neste PC, contrato.py) pedem o token `ler`; a Origin exata já foi conferida no corpo
        if escopo not in ("ler", "local"):
            return self._erro(501, "acao_real_desligada", rota)
        if self._exigir("ler", rota) is None or not self._liberado(secao, nome, corpo, escopo, rota):
            return
        if (secao, nome) in config.ROTAS_QUE_EMITEM_ACAO:
            return self._responder(rota, lambda: self._com_token_de_acao(funcao(corpo)))
        self._responder(rota, lambda: falhas_fundo.anexar(secao, nome, self._com_url_de_arquivo_se_dict(funcao(corpo))))

    def _liberado(self, secao: str, nome: str, corpo: dict, escopo: str, rota: str) -> bool:
        """Portão por pessoa (acesso.py). Desligado, não consulta nada. False = já respondeu 403."""
        try:
            acesso.exigir(secao, nome, corpo, escopo)
        except ErroDeRota as e:
            self._erro(e.status, e.codigo, rota)
            return False
        return True

    def _com_token_de_acao(self, resposta):
        """Rota da lista ROTAS_QUE_EMITEM_ACAO: o `pedido` que ela devolve vira um token `acao` preso a ele (nunca vai ao cliente)."""
        if not isinstance(resposta, dict) or not isinstance(resposta.get("pedido"), str):
            return resposta
        resposta = dict(resposta)
        pedido = resposta.pop("pedido")
        token, vence = self.app.tokens.emitir_acao(pedido)
        return {**resposta, "token": token, "expira_em": vence}

    def _responder(self, rota: str, chamar) -> None:
        try:
            resposta = chamar()
        except ErroDeRota as e:
            if e.status < 500 or e.status == 501:
                return self._erro(e.status, e.codigo, rota)
            return self._falha(e.status, e.codigo, rota, e.__context__ or e)
        except Exception as e:                                            # E2
            return self._falha(500, "erro_interno", rota, e)
        if not isinstance(resposta, dict):
            log.warning("rota %s devolveu %s", rota, type(resposta).__name__)
            return self._erro(500, "erro_interno", rota)
        self._json(200, resposta, rota)

    def _com_url_de_arquivo_se_dict(self, resposta):
        return self._com_url_de_arquivo(resposta) if isinstance(resposta, dict) else resposta

    def _com_url_de_arquivo(self, resposta: dict) -> dict:
        """Uma rota que registrou um arquivo no índice devolve `{"arquivo": <id>, "caso": <caso>}`; o servidor acrescenta `url`
        (`/arquivo/<id>?t=<token>`) com um token `arquivo` preso a ESSE caso (10 min). Só se o ID existe no índice e é do mesmo
        caso: um ID inventado ou de outro caso não ganha token."""
        id_, caso = resposta.get("arquivo"), resposta.get("caso")
        if self.app.indice is None or not isinstance(id_, str) or not isinstance(caso, str) or not _ID_ARQUIVO.match(id_):
            return resposta
        item = self.app.indice.abrir(id_)
        if item is None or item[1] != caso:
            return resposta
        token, vence = self.app.tokens.emitir_arquivo(caso)
        return {**resposta, "url": f"/arquivo/{id_}?t={token}", "expira_em": vence}

    # -- /arquivo/<id> (regra B) -----------------------------------------------------------------------
    def _arquivo(self, caminho: str, query: dict) -> None:
        rota = "/arquivo/<id>"
        if self.app.indice is None:
            return self._erro(404, "nao_encontrado", rota)
        id_ = unquote(caminho[len("/arquivo/"):])
        if not _ID_ARQUIVO.match(id_):                       # B1: nada de caminho, `..` nem barra
            return self._erro(404, "nao_encontrado", rota)
        token = (query.get("t") or [""])[0]
        res, dados = self.app.tokens.validar(token, "arquivo")
        if res == "ausente":
            return self._erro(401, "nao_autenticado", rota)
        if res in ("escopo", "usado"):
            return self._erro(403, "escopo_invalido", rota)
        item = self.app.indice.abrir(id_)
        if item is None:
            return self._erro(404, "nao_encontrado", rota)
        real, caso, mime = item
        if dados.get("caso") != caso:                        # B3: token preso ao caso
            return self._erro(403, "outro_caso", rota)
        try:
            tamanho = os.path.getsize(real)
            primeiro, ultimo, status = 0, tamanho - 1, 200
            cab_range = self.headers.get("Range")
            if cab_range:
                r = intervalo(cab_range, tamanho)
                if r is None:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{tamanho}")
                    self.send_header("Content-Length", "0")
                    self._cabecalhos_base(CSP_ARQUIVO)
                    self.end_headers()
                    return self._registrar(rota, 416)
                primeiro, ultimo = r
                status = 206
            n = max(ultimo - primeiro + 1, 0) if tamanho else 0
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(n))
            self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {primeiro}-{ultimo}/{tamanho}")
            if not mime.startswith("audio/"):
                self.send_header("Content-Disposition", "attachment")
            self._cabecalhos_base(CSP_ARQUIVO)
            self.end_headers()
            if self.command != "HEAD" and n:
                with open(real, "rb") as f:
                    f.seek(primeiro)
                    restante = n
                    while restante > 0:
                        bloco = f.read(min(65536, restante))
                        if not bloco:
                            break
                        self.wfile.write(bloco)
                        restante -= len(bloco)
            self._registrar(rota, status)
        except OSError as e:
            if isinstance(e, (BrokenPipeError, ConnectionResetError)):
                return
            log.warning("arquivo não lido (%s)", type(e).__name__)
            self._erro(404, "nao_encontrado", rota)

    # -- estáticos -------------------------------------------------------------------------------------
    def _estatico(self, caminho: str) -> None:
        rota = "/estatico"
        rel = unquote(caminho)
        if "\x00" in rel or "\\" in rel or any(p == ".." for p in rel.split("/")):
            return self._erro(404, "nao_encontrado", rota)
        rel = rel.lstrip("/") or "index.html"
        alvo = os.path.realpath(os.path.join(self.app.raiz_estatico, rel))
        raiz = self.app.raiz_estatico
        if os.path.commonpath([alvo, raiz]) != raiz or not os.path.isfile(alvo):
            return self._erro(404, "nao_encontrado", rota)
        tipo = _TIPOS_ESTATICOS.get(os.path.splitext(alvo)[1].lower())
        if tipo is None:                                           # só tipos conhecidos; nada de adivinhar
            return self._erro(404, "nao_encontrado", rota)
        with open(alvo, "rb") as f:
            dados = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self._cabecalhos_base()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(dados)
        self._registrar(rota, 200)
