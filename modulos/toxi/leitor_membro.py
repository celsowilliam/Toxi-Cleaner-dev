"""Leitura SOMENTE LEITURA da página do membro (nick, punições, observações) para o card de Análise.

`ler_pagina_membro` trabalha sobre uma página Playwright já aberta (e é testada com páginas falsas).
`buscar` é o que o app pluga no LeitorAntecedentes: abre o navegador do Garga (perfil já logado, o mesmo
que o módulo Garga usa) por pouco tempo, lê e fecha. Nunca usa o navegador do robô de limpeza, nunca
clica em nada que escreva (só nas abas Punições e Observações) e jamais toca no botão Remover Última Punição.
Se o navegador do Garga estiver em uso, a sessão tiver expirado ou a tabela não carregar, levanta erro
(o card mostra só o ID): nunca devolve "sem antecedentes" por não ter conseguido ler.
"""
import time

from modulos.toxi import antecedentes as ant
from toxigarga_core.seguranca import checar_href_permitido

URL_MEMBRO = "https://gamersclub.com.br/admins/membros/view/{id}"
ABA_PUNICOES = "#historicoPunicoes"
ABA_OBSERVACOES = "#historicoOBS"
ESPERA_MAXIMA = 12.0   # segundos esperando cada tabela renderizar


class LeituraIndisponivel(RuntimeError):
    """Não foi possível ler com segurança (navegador ocupado, sessão expirada, tabela não carregou)."""


def _clicar_aba(pagina, href):
    # Só abre a aba (link de navegação da própria página); não envia nada.
    checar_href_permitido(href, (ABA_PUNICOES, ABA_OBSERVACOES))
    pagina.evaluate("(h) => { const a = document.querySelector('a[href=\"' + h + '\"]'); if (a) a.click(); }", href)


def _esperar_tabela(pagina, colunas, espera=ESPERA_MAXIMA):
    fim = time.monotonic() + espera
    while True:
        html = pagina.content()
        if ant.tabela_carregada(html, colunas):
            return html
        if time.monotonic() >= fim:
            raise LeituraIndisponivel("a tabela não carregou a tempo")
        pagina.wait_for_timeout(500)


def ler_pagina_membro(pagina, jid, url_template=URL_MEMBRO, espera=ESPERA_MAXIMA):
    """Abre a página do membro, abre as abas Punições e Observações e interpreta o HTML renderizado."""
    url = url_template.format(id=jid)
    pagina.goto(url, wait_until="domcontentloaded", timeout=20000)
    pagina.wait_for_timeout(1500)
    atual = (pagina.url or "").lower()
    if "login" in atual or "auth" in atual or f"/{jid}" not in atual:
        raise LeituraIndisponivel("sessão expirada ou página inesperada")
    _clicar_aba(pagina, ABA_PUNICOES)
    _esperar_tabela(pagina, ant.COLUNAS_PUNICOES, espera)
    _clicar_aba(pagina, ABA_OBSERVACOES)
    html = _esperar_tabela(pagina, ant.COLUNAS_OBSERVACOES, espera)
    return ant.ler_membro(html)


def buscar(jid):
    """Leitura real, em contexto próprio e fora do robô. Chamado em segundo plano, uma por vez."""
    from modulos.garga import core   # perfil logado do Garga e o lock "uma automação por vez"

    from toxigarga_core.seguranca.perfil_lock import ReservaPerfil   # vai sempre no exe
    reserva = ReservaPerfil(core.SESSAO_PATH, lock_local=core._lock_navegador)
    if not reserva.adquirir(0):     # sem espera: perfil ocupado por OUTRO processo = falha fechada, nada é aberto
        raise LeituraIndisponivel("navegador do Garga em uso")
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=core.SESSAO_PATH, channel="msedge", headless=True, no_viewport=True)
            try:
                pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
                return ler_pagina_membro(pagina, str(jid))
            finally:
                ctx.close()
    finally:
        reserva.liberar()
