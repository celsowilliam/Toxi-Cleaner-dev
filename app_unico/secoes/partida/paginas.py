"""Segunda escuta do app: entrega as páginas HTML do Replay em ORIGEM SEPARADA, só leitura.

- Porta fixa 8773, nunca sorteada: a origem guarda o volume por jogador no localStorage. Ocupada, a tela não abre.
- Caminho `/p/<token>/<arquivo>`: token imprevisível, preso a UMA partida e UMA aba, morre parado em 15 min e no máximo em 2 h.
- Só GET e HEAD, de uma lista fechada, casada contra o caminho CRU (nada é decodificado). Todo o resto: 404, ou 405.
- Nada é encaminhado ao Replay Clássico. Sem CORS. O JS destas páginas não alcança o app (outra origem, `connect-src 'self'`).
- Log: só rota-modelo, status e tipo de exceção.
"""
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app_unico import config
from app_unico.arquivos import intervalo

from . import leitura

log = logging.getLogger("app_unico.partida")

PORTA = config.PORTA_PAGINAS
OCIOSO_S = 15 * 60
MAXIMO_S = 2 * 3600
MAX_TOKENS = 16
TEMPO_SOCKET_S = 60

AVISO = "Só leitura: gravar, gerar e apagar continua no Replay antigo."
PAGINAS = {"replay": "index.html", "log": "index.html", "alertas": "index.html", "provas": "index.html",
           "voz": "voz.html", "chat": "chat.html"}
ABA_DO_REPLAY = {"log": "abaLog", "alertas": "abaAlertas", "provas": "abaProvas"}
# o que a tela esconde: tudo o que no Clássico grava, gera, apaga ou abre o Explorer
ESCONDER = {
    "index.html": "#pAudio,#selGerar,#btnResto,#btnRestoTopo,#mDemo,#pDrive,#pDriveNota,[data-pasta-prova],[data-buscar]",
    "voz.html": ".topo,#inicio,#recentes,#ia,#gerar,#drive,#demo",
    "chat.html": ".topo,#gerar,#drive,#atualizar,#demo",
}

_CASCA = r"""(() => {
  const C = __CONFIG__;
  const base = location.pathname.replace(/[^\/]*$/, "");
  const original = window.fetch.bind(window);
  let faixa = null;
  function avisa(texto) {
    if (!document.body) return;
    if (!faixa) {
      faixa = document.createElement("div"); faixa.id = "somente-leitura";
      faixa.style.cssText = "position:fixed;left:50%;bottom:6px;transform:translateX(-50%);z-index:2000;pointer-events:none;" +
        "background:#2a2f3b;color:#edeff4;border:1px solid #e8a838;border-radius:999px;padding:3px 14px;font:12px 'Segoe UI',sans-serif;white-space:nowrap;opacity:.92";
      document.body.appendChild(faixa);
    }
    faixa.textContent = texto;
  }
  // Caminhos do Replay ("/api/...", "http://127.0.0.1:porta/api/...") passam a valer só dentro do endereço desta partida.
  window.fetch = (alvo, op) => {
    const url = base + String(alvo).replace(/^https?:\/\/[^\/]*/i, "").replace(/^\/+/, "");
    if (op && op.method && !/^(get|head)$/i.test(op.method)) avisa(C.aviso);
    return original(url, op);
  };
  const estilo = document.createElement("style");
  estilo.textContent = C.esconder + "{display:none !important}";
  document.documentElement.appendChild(estilo);
  window.addEventListener("load", () => {
    avisa(C.aviso);
    if (C.aba) { const b = document.querySelector('#abas button[data-aba="' + C.aba + '"]'); if (b) b.click(); }
    const id = document.getElementById(C.pagina === "voz.html" ? "p-id" : "id");
    if (id && C.pagina !== "index.html") {
      id.value = C.partida; id.readOnly = true;
      if (C.pagina === "voz.html") { const i = document.getElementById("inicio"); document.getElementById("p-ok").click();
        // os jogadores aparecem dentro do bloco de entrada: só o resultado fica visível
        const r = document.getElementById("p-res"); if (i && r) i.parentNode.insertBefore(r, i); }
    }
  });
  setInterval(() => {
    if (document.visibilityState !== "visible") return;
    original(base + "viva").then(r => { if (!r.ok) avisa("Este endereço venceu. Abra a partida de novo."); })
      .catch(() => avisa("O app fechou. Abra a partida de novo."));
  }, 60000);
})();
"""


class Fichas:
    def __init__(self, agora=time.monotonic):
        self.agora = agora
        self.trava = threading.Lock()
        self.itens = {}

    def emitir(self, partida, aba):
        with self.trava:
            t = self.agora()
            self._varre(t)
            while len(self.itens) >= MAX_TOKENS:
                del self.itens[min(self.itens, key=lambda k: self.itens[k]["usado"])]
            token = secrets.token_urlsafe(32)
            self.itens[token] = {"partida": str(partida), "aba": aba, "criado": t, "usado": t}
            return token

    def _varre(self, t):
        for k in [k for k, v in self.itens.items() if t - v["usado"] > OCIOSO_S or t - v["criado"] > MAXIMO_S]:
            del self.itens[k]

    def usar(self, token):
        """(partida, aba) e renova o prazo parado; None se não existe ou venceu."""
        with self.trava:
            t = self.agora()
            self._varre(t)
            item = self.itens.get(token)
            if item is None:
                return None
            item["usado"] = t
            return item["partida"], item["aba"]


def modelo(nome):
    """(html em bytes, hashes dos scripts embutidos). O modelo vem do repositório do Replay, nunca da pasta da partida."""
    def interpretar(b):
        texto = b.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")      # o navegador faz o hash com LF
        if nome == "voz.html":
            texto = texto.replace("/voz/audio/", "voz/audio/")                       # <audio> não passa pelo fetch
        embutidos = re.findall(r"<script>(.*?)</script>", texto, re.S)
        if not embutidos or "<script" not in texto:
            raise ValueError("modelo")
        hashes = ["'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'" for s in embutidos]
        texto = texto.replace("<script", '<script src="casca.js"></script>\n<script', 1)
        return texto.encode("utf-8"), hashes

    return leitura.ler(leitura.pasta_replay(), ["replay_modelo", nome], interpretar=interpretar, tipo="modelo")


def csp(hashes=()):
    app = " ".join(f"http://{config.HOST}:{p}" for p in (config.PORTA_PADRAO, config.PORTA_RESERVA))
    scripts = " ".join(["'self'", *hashes]) if hashes else "'none'"
    return (f"default-src 'none'; script-src {scripts}; style-src 'unsafe-inline'; img-src 'self' data:; media-src 'self'; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
            f"frame-ancestors {app}; sandbox allow-scripts allow-same-origin")


# lista fechada: (rota-modelo, abas que podem pedir, padrão do caminho depois do token)
_REPLAY = ("replay", "log", "alertas", "provas")
ROTAS = (
    ("pagina", tuple(PAGINAS), re.compile(r"(index|voz|chat)\.html")),
    ("casca", tuple(PAGINAS), re.compile(r"casca\.js")),
    ("viva", tuple(PAGINAS), re.compile(r"viva")),
    ("data", _REPLAY, re.compile(r"data\.js")),
    ("app", _REPLAY, re.compile(r"app\.js")),
    ("versao", _REPLAY, re.compile(r"versao\.js")),
    ("mapa", _REPLAY, re.compile(r"(mapa|mapa_lower)\.png")),
    ("audio", _REPLAY, re.compile(r"audio/(\d{15,20})\.mp3")),
    ("voz_lista", ("voz", "chat"), re.compile(r"api/voz")),
    ("estado", ("voz", "chat"), re.compile(r"api/estado")),
    ("voz", ("voz",), re.compile(r"api/voz/partida/(\d{5,12})")),
    ("voz_audio", ("voz",), re.compile(r"voz/audio/(\d{5,12})/(\d{15,20})\.mp3")),
    ("chat", ("chat",), re.compile(r"api/chat/partida/(\d{5,12})")),
)
_CAMINHO = re.compile(r"/p/([A-Za-z0-9_-]{43})/(.+)")
JS = "text/javascript; charset=utf-8"
JSON = "application/json; charset=utf-8"
_STATUS = {"ausente": 404, "recusado": 404, "em_uso": 503, "grande": 413, "ilegivel": 502}


class _Manipulador(BaseHTTPRequestHandler):
    servico: "Paginas"
    server_version = "AppUnico"
    sys_version = ""
    protocol_version = "HTTP/1.0"
    timeout = TEMPO_SOCKET_S

    def log_message(self, formato, *args):
        pass

    def send_error(self, code, message=None, explain=None):          # a página de erro padrão repete o pedido
        self._responder(code, b"", "text/plain; charset=utf-8", "?")

    def _responder(self, status, corpo, tipo, rota, politica=None, extra=()):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", politica or csp())
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)
        log.info("partida %s -> %d", rota, status)

    def _json(self, status, obj, rota):
        self._responder(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), JSON, rota)

    def _host_ok(self):
        return (self.headers.get("Host") or "") == self.servico.host

    def _recusar(self):
        if not self._host_ok():
            return self._responder(421, b"", "text/plain; charset=utf-8", "?")
        n = self.headers.get("Content-Length") or ""
        if n.isdigit() and int(n) <= config.LIMITE_CORPO:
            self.rfile.read(int(n))                    # esvazia para o navegador receber a resposta; o conteúdo é ignorado
        # texto puro em JSON: as páginas do Replay mostram o corpo do erro como mensagem
        self._responder(405, json.dumps(AVISO, ensure_ascii=False).encode("utf-8"), JSON, "gravar", extra=(("Allow", "GET, HEAD"),))

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _recusar

    def do_GET(self):
        rota = "?"
        try:
            if not self._host_ok():
                return self._responder(421, b"", "text/plain; charset=utf-8", rota)
            caminho = self.path.split("?", 1)[0]       # cru: sem decodificar, então `..`, `%2e` e `\` não casam com nada
            m = _CAMINHO.fullmatch(caminho)
            if not m:
                return self._json(404, "Não existe.", rota)
            ficha = self.servico.fichas.usar(m[1])
            if ficha is None:
                return self._responder(403, "Este endereço venceu. Abra a partida de novo.".encode("utf-8"),
                                       "text/plain; charset=utf-8", "vencido")
            partida, aba = ficha
            for nome, abas, padrao in ROTAS:
                achado = padrao.fullmatch(m[2])
                if achado:
                    if aba not in abas:
                        break
                    rota = nome
                    return getattr(self, "_r_" + nome)(partida, aba, achado)
            return self._json(404, "Não existe.", rota)
        except leitura.Falha as e:
            self._json(_STATUS.get(e.codigo, 500), f"Não deu para ler agora ({e.codigo}).", rota)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            return
        except Exception as e:                         # só o tipo: a mensagem pode ter dado de jogador
            log.warning("partida %s falhou (%s)", rota, type(e).__name__)
            try:
                self._json(500, "Erro ao ler a partida.", rota)
            except OSError:
                pass

    do_HEAD = do_GET

    # -- rotas -----------------------------------------------------------------------------------------
    def _r_pagina(self, partida, aba, m):
        nome = m[0]
        if nome != PAGINAS[aba]:
            return self._json(404, "Não existe.", "pagina")
        html, hashes = modelo(nome)
        self._responder(200, html, "text/html; charset=utf-8", "pagina", politica=csp(hashes))

    def _r_casca(self, partida, aba, m):
        pagina = PAGINAS[aba]
        conf = {"partida": partida, "pagina": pagina, "aba": ABA_DO_REPLAY.get(aba), "aviso": AVISO, "esconder": ESCONDER[pagina]}
        self._responder(200, _CASCA.replace("__CONFIG__", json.dumps(conf)).encode("utf-8"), JS, "casca")

    def _r_viva(self, partida, aba, m):
        self._json(200, {"ok": True}, "viva")

    def _r_data(self, partida, aba, m):
        self._responder(200, leitura.data_js(partida), JS, "data")

    def _r_app(self, partida, aba, m):
        self._responder(200, leitura.app_js(partida), JS, "app")

    def _r_versao(self, partida, aba, m):
        self._responder(200, leitura.versao_js(partida), JS, "versao")

    def _r_mapa(self, partida, aba, m):
        def png(b):
            if not b.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("não é png")
            return b

        corpo = leitura.da_partida(partida, [m[0]], interpretar=png, tipo="png")
        self._responder(200, corpo, "image/png", "mapa")

    def _r_audio(self, partida, aba, m):
        self._midia(leitura.da_partida(partida, ["audio", f"{m[1]}.mp3"], limite=leitura.LIMITE_MIDIA), "audio")

    def _r_voz_audio(self, partida, aba, m):
        if m[1] != partida:
            return self._json(403, "Este endereço é de outra partida.", "voz_audio")
        self._midia(leitura.da_partida(partida, ["audio", f"{m[2]}.mp3"], limite=leitura.LIMITE_MIDIA), "voz_audio")

    def _midia(self, corpo, rota):
        """O arquivo já foi lido e fechado: o pedaço sai da memória."""
        total, pedido = len(corpo), self.headers.get("Range")
        extra = [("Accept-Ranges", "bytes")]
        if not pedido:
            return self._responder(200, corpo, "audio/mpeg", rota, extra=extra)
        r = intervalo(pedido, total)
        if r is None:
            return self._responder(416, b"", "audio/mpeg", rota, extra=[("Content-Range", f"bytes */{total}")])
        extra.append(("Content-Range", f"bytes {r[0]}-{r[1]}/{total}"))
        self._responder(206, corpo[r[0]:r[1] + 1], "audio/mpeg", rota, extra=extra)

    def _r_voz_lista(self, partida, aba, m):
        self._json(200, {"drives": [], "vozes": [], "ia": False}, "voz_lista")

    def _r_estado(self, partida, aba, m):
        self._json(200, {"atual": None, "fila": [], "feitas": [], "time": {}}, "estado")

    def _r_voz(self, partida, aba, m):
        if m[1] != partida:
            return self._json(403, "Este endereço é de outra partida.", "voz")
        self._json(200, leitura.voz_da_partida(partida), "voz")

    def _r_chat(self, partida, aba, m):
        if m[1] != partida:
            return self._json(403, {"erro": "Este endereço é de outra partida."}, "chat")
        try:
            corpo = leitura.chat_da_partida(partida)
        except leitura.Falha as e:
            # sempre 200 com `erro`: com "nada" a página do Replay pediria a leitura do admin em laço
            texto = "Esta partida não tem chat salvo. Leia o chat no Replay antigo." if e.codigo == "ausente" \
                else f"Não deu para ler o chat agora ({e.codigo})."
            return self._json(200, {"erro": texto}, "chat")
        self._json(200, corpo, "chat")


class _HTTP(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):       # o padrão imprime o rastro inteiro
        log.warning("conexão falhou (%s)", getattr(sys.exc_info()[0], "__name__", "?"))


class Paginas:
    def __init__(self, porta=PORTA, agora=time.monotonic):
        self.fichas = Fichas(agora)
        servico = self

        class Manipulador(_Manipulador):
            pass

        Manipulador.servico = servico
        self._http = _HTTP((config.HOST, porta), Manipulador)          # OSError: porta ocupada
        self.porta = self._http.server_address[1]
        self.host = f"{config.HOST}:{self.porta}"
        self.origem = f"http://{self.host}"
        threading.Thread(target=self._http.serve_forever, name="PaginasDaPartida", daemon=True).start()

    def url(self, partida, aba):
        token = self.fichas.emitir(partida, aba)
        fim = f"#id={int(partida)}" if aba == "chat" else ""
        return f"{self.origem}/p/{token}/{PAGINAS[aba]}{fim}"

    def parar(self):
        self._http.shutdown()
        self._http.server_close()
