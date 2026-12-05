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
        from . import navegador

        self.estado.atualizar(estado="buscando", mensagem="Abrindo o painel do EMAC...", pagina=0, lidos=0, pares=[])
        try:
            achados, cortou = navegador.sessao.executar(lambda aberto: self._no_navegador(core, aberto),
                                                        invisivel=self.invisivel)
            fim = f"{len(achados)} pares no intervalo."
            if cortou:
                fim += f" Parei em {pares.MAX_PAGINAS} páginas: divida o intervalo para ver o resto."
            self.estado.atualizar(estado="pronto", mensagem=fim, pares=achados)
        except BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Busca cancelada.")
        except (navegador.NavegadorOcupado, navegador.SessaoEncerrada) as e:
            self.estado.atualizar(estado="erro", mensagem=str(e))
        except Exception as e:
            log.warning("Painel de Smurf: busca falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem=_mensagem_de_erro(e))

    def _no_navegador(self, core, aberto):
        """Roda na thread do navegador compartilhado (`navegador.sessao`): o Edge já está aberto."""
        ctx, pagina = aberto.ctx, aberto.pagina()
        garantir_login_emac(core, pagina, self.estado, self.invisivel)   # abre o painel; pede login na janela
        aberto.login_ok = True
        pagina.wait_for_selector("select.custom-select", timeout=30000)
        cabecalhos = capturar_cabecalhos(pagina)
        try:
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


def capturar_cabecalhos(pagina):
    """Clica em "Pesquisar" (só busca) e devolve os cabeçalhos do pedido que a própria página montou (com a sessão do
    staff). Ficam só na memória de quem chamou."""
    botao = pagina.get_by_role("button", name="Pesquisar", exact=True)
    checar_partes([botao.inner_text(timeout=5000), botao.get_attribute("title"),
                   botao.get_attribute("aria-label")])     # trava de ações: nunca clicar em remover/desfazer
    with pagina.expect_response(lambda r: _e_da_api(r.url) and r.request.method == "GET", timeout=30000) as info:
        botao.click()
    resposta = info.value
    if resposta.status in (401, 403):
        raise PermissionError("login")
    return _cabecalhos_reaproveitaveis(resposta.request.all_headers())


HOST_EMAC = "ac.gcsys.ws"
ESPERA_LOGIN_S = 600           # quanto tempo a janela espera o staff entrar antes de desistir
PASSO_LOGIN_S = 2.0
LEITURAS_DE_LOGIN = 3          # "logado" só depois de 3 leituras seguidas no painel


def _emac_pede_login(core, pagina):
    """True enquanto a janela NÃO está numa página logada do EMAC. Só LÊ a página (nunca navega). Fora do site do EMAC
    (Google, Steam, verificação no celular) conta como "ainda entrando": a tela "verifique no celular" não tem "login"
    na URL nem campo de senha, e o `_precisa_login` do Garga sozinho acharia que já terminou."""
    try:
        texto, titulo, url = core._estado_sync(pagina)
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
        return True
    if urlsplit(url).hostname != HOST_EMAC:
        return True
    return bool(core._precisa_login(titulo, url, texto))


def garantir_login_emac(core, pagina, estado, invisivel=True, espera_max=ESPERA_LOGIN_S, passo=PASSO_LOGIN_S,
                        dormir=time.sleep, agora=time.monotonic):
    """Abre o painel do EMAC. Se ele pedir login, traz a janela do navegador para a tela (mesmo no modo fantasma) e ESPERA
    o staff entrar: a senha e a verificação são dele, o robô não digita nada. Durante a espera nada é recarregado.
    Ao entrar, esconde a janela de novo e deixa a página no painel. Cancelar, janela fechada ou prazo esgotado: nada é
    lido (PermissionError('login') no prazo)."""
    pagina.goto(URL_PAINEL, wait_until="domcontentloaded", timeout=30000)
    if not _emac_pede_login(core, pagina):
        return
    # F3: o staff entra; o robô só OBSERVA (`toxigarga_core.seguranca.login.esperar_login`: nunca digita, para em 10 min)
    from toxigarga_core.seguranca.login import LoginNaoFeito, esperar_login

    def aviso():
        estado.atualizar(mensagem="O EMAC pediu login. Entre na janela do navegador que abriu; a leitura continua sozinha.")
        core._mostrar_janela_sync(pagina)

    def dormir_ou_cancelar(segundos):
        if estado.cancelar.is_set():
            raise BuscaCancelada()
        dormir(segundos)

    falhas = []
    seguidas = [0]

    def logado():
        try:
            if _emac_pede_login(core, pagina):
                seguidas[0] = 0
                return False
            seguidas[0] += 1           # a volta do login (Steam/GC) passa por páginas que parecem logadas por um instante
            return seguidas[0] >= LEITURAS_DE_LOGIN
        except Exception as e:          # janela fechada etc.: para de esperar e devolve o erro (como antes)
            falhas.append(e)
            return True

    try:
        esperar_login(logado, espera_max_s=espera_max, passo_s=passo, agora=agora, dormir=dormir_ou_cancelar, aviso=aviso)
        if falhas:
            raise falhas[0]
    except LoginNaoFeito:
        raise PermissionError("login") from None
    finally:
        if invisivel:
            core._ocultar_janela_sync(pagina)
    estado.atualizar(mensagem="Login feito. Lendo...")
    pagina.goto(URL_PAINEL, wait_until="domcontentloaded", timeout=30000)     # confirma a sessão já com a janela escondida
    if _emac_pede_login(core, pagina):
        raise PermissionError("login")


def _mensagem_de_erro(e):
    if isinstance(e, PermissionError):
        return "O EMAC pediu login e ninguém entrou a tempo. Busque de novo e entre na janela do navegador que abrir."
    if "Timeout" in type(e).__name__:
        return "O EMAC demorou para responder. Tente de novo."
    if isinstance(e, RuntimeError):
        return str(e)
    return "Não consegui ler o painel do EMAC. Veja o registro do Garga."
