"""Marca o par no EMAC ("É smurf?" Sim/Não) depois do veredito dado no Painel. AÇÃO REAL: na dúvida, para sem clicar.

Quando roda (quem decide é o servidor, nunca uma rota que a página chama com um ID):
- "Não punir" confirmado no pop-up -> "Não";
- punição pelo Painel concluída com todas as smurfs banidas -> "Sim".

Como marca: abre o painel de smurfs do EMAC, clica em "Pesquisar" (como o coletor), acha a ÚNICA linha que tem as duas
Steam do par e clica no ÚNICO botão "Sim" ou "Não" dessa linha, o mesmo que o staff clicaria. Não monta pedido à mão:
quem fala com a API é a própria página. Só conta como feito se a API do EMAC responder OK a esse clique.

Para sem clicar (e avisa para marcar no EMAC) quando: a linha não está na tela, aparece mais de uma, o botão não é único,
o texto do botão parece remover/desfazer, o EMAC abre uma confirmação (é recusada), ou a resposta não chega/não é OK.
"""
import logging
import re
from urllib.parse import urlsplit

from toxigarga_core.seguranca.trava_acoes import checar_partes

from . import coletor

log = logging.getLogger("garga.painel_smurf")

RESPOSTAS = {"sim": "Sim", "nao": "Não"}
ESPERA_RESPOSTA_MS = 10000
_STEAM = re.compile(r"7656\d{13}")


class NaoMarcou(Exception):
    """Mensagem curta para a página (sem texto do EMAC)."""


def eh_resposta_da_marcacao(url, metodo):
    """Pedido que muda dado na API do EMAC (não é a lista que o coletor lê)."""
    return urlsplit(url).hostname == coletor.HOST_API and str(metodo).upper() != "GET"


def validar(steam_a, steam_b, resposta):
    if resposta not in RESPOSTAS:
        raise ValueError("resposta inválida")
    if not (_STEAM.fullmatch(str(steam_a)) and _STEAM.fullmatch(str(steam_b))) or steam_a == steam_b:
        raise ValueError("par inválido")


def marcar_na_pagina(pagina, steam_a, steam_b, resposta):
    """Com a página já no painel de smurfs (logada): acha a linha e clica. Levanta NaoMarcou se não der."""
    validar(steam_a, steam_b, resposta)
    texto = RESPOSTAS[resposta]
    pagina.wait_for_selector("select.custom-select", timeout=30000)
    coletor.capturar_cabecalhos(pagina)          # "Pesquisar": a lista de pares sem categoria aparece na tabela
    pagina.wait_for_timeout(800)
    linhas = pagina.locator("tr").filter(has_text=steam_a).filter(has_text=steam_b)
    n = linhas.count()
    if n == 0:
        raise NaoMarcou("O par não apareceu na primeira página do EMAC.")
    if n > 1:
        raise NaoMarcou("O par apareceu mais de uma vez na tela do EMAC.")
    exato = re.compile(rf"^\s*{texto}\s*$")
    botoes = linhas.first.locator("button, a.btn, [role=button]").filter(has_text=exato)
    if botoes.count() != 1:
        raise NaoMarcou(f"Não achei um único botão \"{texto}\" na linha do par.")
    botao = botoes.first
    checar_partes([botao.inner_text(timeout=5000), botao.get_attribute("title"), botao.get_attribute("aria-label")])

    confirmacoes = []

    def recusar(dialogo):           # confirmação nativa: não aceitamos o que não conhecemos
        confirmacoes.append(1)
        try:
            dialogo.dismiss()
        except Exception:
            pass

    pagina.on("dialog", recusar)
    try:
        try:
            with pagina.expect_response(lambda r: eh_resposta_da_marcacao(r.url, r.request.method),
                                        timeout=ESPERA_RESPOSTA_MS) as info:
                botao.click()
            r = info.value
        except Exception as e:
            if type(e).__name__ == "TimeoutError" or "Timeout" in type(e).__name__:
                if confirmacoes:
                    raise NaoMarcou("O EMAC pediu uma confirmação: não confirmei.") from e
                raise NaoMarcou("O EMAC não confirmou a marcação.") from e
            raise
    finally:
        try:
            pagina.remove_listener("dialog", recusar)
        except Exception:
            pass
    if confirmacoes:
        raise NaoMarcou("O EMAC pediu uma confirmação: não confirmei.")
    if not r.ok:
        raise NaoMarcou(f"O EMAC recusou a marcação ({r.status}).")


def marcar(steam_a, steam_b, resposta, invisivel=True, sessao=None):
    """Roda na sessão do navegador. Devolve (ok, mensagem para a página)."""
    from modulos.garga import core

    from . import navegador
    sessao = sessao or navegador.sessao
    texto = RESPOSTAS.get(resposta, "?")

    class _Estado:                   # garantir_login_emac só usa atualizar/cancelar
        cancelar = type("E", (), {"is_set": staticmethod(lambda: False)})()

        def atualizar(self, **_):
            pass

    def no_navegador(aberto):
        pagina = aberto.pagina()
        coletor.garantir_login_emac(core, pagina, _Estado(), aberto.invisivel)
        aberto.login_ok = True
        marcar_na_pagina(pagina, steam_a, steam_b, resposta)

    try:
        sessao.executar(no_navegador, invisivel=invisivel, prioridade=navegador.URGENTE)
    except navegador.TempoEsgotado as e:
        log.warning("Painel de Smurf: marcar no EMAC passou do prazo (rodando=%s)", e.rodando)
        if e.rodando:          # o clique pode ter acontecido: dizer "não marquei" levaria a marcar de novo
            return False, f"Não sei se marquei \"{texto}\" no EMAC: o navegador demorou demais. Confira no EMAC antes de repetir."
        return False, f"Não marquei \"{texto}\" no EMAC: o navegador demorou demais. Marque lá."
    except NaoMarcou as e:
        log.warning("Painel de Smurf: não marquei o par no EMAC (%s)", e)
        return False, f"Não marquei \"{texto}\" no EMAC: {e} Marque lá."
    except Exception as e:
        log.warning("Painel de Smurf: marcar o par no EMAC falhou (%s)", type(e).__name__)
        return False, f"Não marquei \"{texto}\" no EMAC. Marque lá."
    log.info("Painel de Smurf: par marcado \"%s\" no EMAC", texto)
    return True, f"Marcado \"{texto}\" no EMAC."
