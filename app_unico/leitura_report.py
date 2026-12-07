"""B4: leitura AO VIVO da página de um report. SÓ LÊ: abre o endereço, espera o login do staff e lê o texto visível.

Nada aqui clica, preenche ou grava (há um teste estático). Usa o mesmo perfil de navegador e a mesma trava do motor.
Abrir um report pendente é o mesmo que a Análise do Clássico faz; por isso só roda quando o staff pede aquele report.

`ler(numero)` devolve `Pagina`. O cabeçalho tem de mostrar o número pedido: quem chama confere (`Pagina.numero`).
`situacao` é a regra de `toxigarga_core.acoes.resolvido` (pendente só com duas leituras seguidas; na dúvida, "duvida").

Log: só tipo de exceção. Nunca report, ID, nick, link ou texto da página.
"""
from __future__ import annotations

import contextlib
import logging
import time
from dataclasses import dataclass
from typing import Callable, Optional

from modulos.toxi import analise_report as ar
from toxigarga_core.acoes import resolvido

log = logging.getLogger("app_unico.leitura_report")

ESPERA_CABECALHO_S = 15
ESPERA_LOGIN_S = 10 * 60
SELECT_RESULTADO = "#reportResult"

_leitor: Optional[Callable[[str], "Pagina"]] = None       # teste troca; None = navegador


class LeituraIndisponivel(RuntimeError):
    """A página não pôde ser lida agora (navegador, perfil em uso, login não feito). Nada foi gravado."""


@dataclass(frozen=True)
class Pagina:
    numero: str            # o do cabeçalho "ANALISANDO REPORT ID" ("" se não apareceu)
    situacao: str          # resolvido.PENDENTE, RESOLVIDO ou DUVIDA
    dados: dict            # `analise_report.extrair_dados_report` do texto visível


@contextlib.contextmanager
def _sessao():
    from playwright.sync_api import sync_playwright
    from modulos.garga import core
    from toxigarga_core.seguranca.perfil_lock import PerfilOcupado, usar_perfil
    try:
        with usar_perfil(core.SESSAO_PATH, lock_local=core._lock_navegador):
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge", headless=False,
                                                           no_viewport=True, args=core._args_navegador(True))
                try:
                    yield ctx
                finally:
                    core._fechar(ctx)
    except PerfilOcupado:
        raise LeituraIndisponivel("perfil em uso") from None


def situacao_de(pagina, numero: str) -> str:
    """Pendente, resolvido ou dúvida, lendo a página que já está aberta."""
    def texto():
        if not pagina.locator(SELECT_RESULTADO).count():
            raise RuntimeError("página sem o select do resultado")
        return pagina.inner_text("body", timeout=5000)

    try:
        resolvido.exigir_pendente(texto, numero, esperar=lambda s: pagina.wait_for_timeout(int(s * 1000)))
    except resolvido.NaoPendente as erro:
        return erro.motivo
    return resolvido.PENDENTE


def url_do_report(numero: str) -> str:
    """O endereço de `aplicar_punicoes` (o teste confere), com o host do motor: importar de lá traria o executor."""
    from modulos.garga import core
    return f"https://{core.HOST_DO_REPORT}/admin/toxicidade/analisar/{numero}"


def _ler_no_navegador(numero: str) -> Pagina:
    from modulos.garga import core
    from toxigarga_core.seguranca.login import LoginNaoFeito
    url = url_do_report(numero)
    with _sessao() as ctx:
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            pagina.goto(url, wait_until="domcontentloaded", timeout=15000)
            if core._pagina_em_login(pagina):
                # a janela vem sozinha para a frente; o staff entra e o robô só observa (F3)
                core.esperar_login_na_janela(pagina, url, espera_max_s=ESPERA_LOGIN_S)
            fim = time.monotonic() + ESPERA_CABECALHO_S
            while True:
                texto = pagina.inner_text("body", timeout=5000)
                if core.numero_do_report(texto) is not None or time.monotonic() >= fim:
                    break
                pagina.wait_for_timeout(300)
            estado = situacao_de(pagina, numero)
            texto = pagina.inner_text("body", timeout=5000)      # os dados são os da mesma página já conferida
        except LoginNaoFeito:
            raise LeituraIndisponivel("login não feito") from None
        except Exception as erro:
            log.warning("leitura da página falhou (%s)", type(erro).__name__)
            raise LeituraIndisponivel("página indisponível") from None
    return Pagina(str(core.numero_do_report(texto) or ""), estado, ar.extrair_dados_report(texto))


def ler(numero: str) -> Pagina:
    return (_leitor or _ler_no_navegador)(str(numero))


_leitor_nicks: Optional[Callable] = None     # teste troca
_nicks: dict = {}                            # por ID, nesta abertura do app; falha não entra


def ler_nicks(ids) -> dict:
    """ID -> nick lido no perfil do jogador, como o antigo. SÓ para a tela: as travas comparam o que a página do report
    mostra. Sem navegador ou com falha, volta o que der (nunca levanta)."""
    faltam = [i for i in dict.fromkeys(str(i) for i in ids) if i.isdigit() and i not in _nicks]
    if faltam:
        try:
            if _leitor_nicks is not None:
                _nicks.update(_leitor_nicks(faltam))
            elif _leitor is None:                # com o leitor do report trocado (teste), não abre navegador
                from types import SimpleNamespace
                from modulos.toxi import leitor_nick
                with _sessao() as ctx:
                    sessao = SimpleNamespace(pagina=ctx.pages[0] if ctx.pages else ctx.new_page())
                    for jid in faltam:
                        try:
                            _nicks[jid] = leitor_nick.ler_nick(sessao, jid)
                        except Exception as erro:
                            log.warning("nick não lido (%s)", type(erro).__name__)
        except Exception as erro:
            log.warning("nicks não lidos (%s)", type(erro).__name__)
    return {str(i): _nicks[str(i)] for i in ids if str(i) in _nicks}

