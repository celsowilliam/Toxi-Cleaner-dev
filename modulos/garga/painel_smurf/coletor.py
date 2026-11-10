"""Busca, SÓ LENDO, os pares de voz de um intervalo no painel "Suspeitos de smurfing" do EMAC.

Usa o perfil do navegador do robô (o mesmo do Scanner e da Punição; um uso por vez). O coletor abre a página, clica
uma vez em "Pesquisar" para a própria página montar o pedido com a sessão do staff, e repete esse pedido para as
próximas páginas da lista. Não clica em Sim/Não ("É smurf?"), em áudio nem em nada que categorize ou puna.
A sessão (cabeçalho de autorização) fica só na memória deste processo: nunca vai para log, disco ou para a página.
"""
import logging
import threading
import time
from urllib.parse import urlencode, urlsplit

from toxigarga_core.seguranca.trava_acoes import checar_partes

from . import pares

log = logging.getLogger("garga.painel_smurf")

URL_PAINEL = "https://ac.gcsys.ws/panel/smurfs"
HOST_API = "ac-panel-api.gcsys.ws"
CAMINHO_API = "/api/smurfs"
PAUSA_ENTRE_PAGINAS = 0.3      # s: não martelar a API


class BuscaCancelada(Exception):
    pass


class EstadoBusca:
    """Estado compartilhado entre o coletor (thread) e o servidor local. Só guarda o que a página mostra."""

    def __init__(self):
        self._trava = threading.Lock()
        self.cancelar = threading.Event()
        self._dados = {"estado": "parado", "mensagem": "", "pagina": 0, "lidos": 0, "pares": [], "intervalo": None}

    def atualizar(self, **campos):
        with self._trava:
            self._dados.update(campos)

    def foto(self):
        with self._trava:
            d = dict(self._dados)
            d["pares"] = list(d["pares"])
            return d

    def ocupado(self):
        with self._trava:
            return self._dados["estado"] == "buscando"


def url_da_pagina(numero):
    return f"https://{HOST_API}{CAMINHO_API}?" + urlencode({"page": numero, "limit": pares.POR_PAGINA,
                                                            "categorized": "no"})


def _e_da_api(url):
    partes = urlsplit(url)
    return partes.hostname == HOST_API and partes.path == CAMINHO_API


def _cabecalhos_reaproveitaveis(cabecalhos):
    """Os cabeçalhos do pedido que a página fez, sem os do HTTP/2 e os que o navegador recalcula."""
    return {k: v for k, v in cabecalhos.items() if not k.startswith(":") and k not in ("host", "content-length")}


def coletar(pedir_pagina, desde, ate, estado, max_paginas=pares.MAX_PAGINAS, hwid=True, ip=True):
    """Lê página por página até passar do começo do intervalo. `pedir_pagina(n)` devolve o JSON da página n.
    Separado do navegador para os testes."""
    brutos = []
    for numero in range(1, max_paginas + 1):
        if estado.cancelar.is_set():
            raise BuscaCancelada()
        dados = pedir_pagina(numero)
        lista = dados.get("suspects") if isinstance(dados, dict) else None
        if not isinstance(lista, list):
            raise RuntimeError("O EMAC respondeu num formato diferente do esperado.")
        brutos.extend(lista)
        achados = pares.filtrar(brutos, desde, ate, hwid=hwid, ip=ip)
        estado.atualizar(pagina=numero, lidos=len(brutos), pares=achados,
                         mensagem=f"Lendo a página {numero}: {len(achados)} pares no intervalo")
        if pares.pode_parar(lista, desde):
            return achados, False
        time.sleep(PAUSA_ENTRE_PAGINAS)
    return pares.filtrar(brutos, desde, ate, hwid=hwid, ip=ip), True


class ColetorPares(threading.Thread):
    def __init__(self, desde, ate, estado, hwid=True, ip=True, invisivel=True):
        super().__init__(daemon=True, name="garga-painel-smurf")
        self.desde, self.ate, self.estado = desde, ate, estado
        self.hwid, self.ip, self.invisivel = hwid, ip, invisivel

    def run(self):
        from modulos.garga import core

        class _Fila:            # o reservador avisa por fila; aqui o aviso vira a mensagem do painel
            def put(_, ev):
                self.estado.atualizar(estado="erro", mensagem=str(ev[-1]))

        self.estado.atualizar(estado="buscando", mensagem="Abrindo o painel do EMAC...", pagina=0, lidos=0, pares=[])
        if not core._tentar_reservar_navegador(_Fila()):
            return
        try:
            achados, cortou = self._com_navegador(core)
            fim = f"{len(achados)} pares no intervalo."
            if cortou:
                fim += f" Parei em {pares.MAX_PAGINAS} páginas: divida o intervalo para ver o resto."
            self.estado.atualizar(estado="pronto", mensagem=fim, pares=achados)
        except BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Busca cancelada.")
        except Exception as e:
            log.warning("Painel de Smurf: busca falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem=_mensagem_de_erro(e))
        finally:
            core._liberar_navegador()

    def _com_navegador(self, core):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge", headless=False,
                                                       no_viewport=True, args=core._args_navegador(self.invisivel))
            try:
                pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
                pagina.goto(URL_PAINEL, wait_until="domcontentloaded", timeout=30000)
                titulo = (pagina.title() or "").lower()
                if core._precisa_login(titulo, pagina.url, ""):
                    raise PermissionError("login")
                pagina.wait_for_selector("select.custom-select", timeout=30000)
                botao = pagina.get_by_role("button", name="Pesquisar", exact=True)
                checar_partes([botao.inner_text(timeout=5000), botao.get_attribute("title"),
                               botao.get_attribute("aria-label")])     # trava de ações: nunca clicar em remover/desfazer
                with pagina.expect_response(lambda r: _e_da_api(r.url) and r.request.method == "GET",
                                            timeout=30000) as info:
                    botao.click()
                resposta = info.value
                if resposta.status in (401, 403):
                    raise PermissionError("login")
                cabecalhos = _cabecalhos_reaproveitaveis(resposta.request.all_headers())

                def pedir_pagina(numero):
                    r = ctx.request.get(url_da_pagina(numero), headers=cabecalhos, timeout=30000)
                    if r.status in (401, 403):
                        raise PermissionError("login")
                    if not r.ok:
                        raise RuntimeError(f"O EMAC respondeu {r.status}.")
                    return r.json()

                return coletar(pedir_pagina, self.desde, self.ate, self.estado, hwid=self.hwid, ip=self.ip)
            finally:
                cabecalhos = None
                ctx.close()


def _mensagem_de_erro(e):
    if isinstance(e, PermissionError):
        return "O EMAC pediu login. Entre no EMAC pelo Scanner do Garga e tente de novo."
    if "Timeout" in type(e).__name__:
        return "O EMAC demorou para responder. Tente de novo."
    if isinstance(e, RuntimeError):
        return str(e)
    return "Não consegui ler o painel do EMAC. Veja o registro do Garga."
