"""Remoção de TESTE (observação e C1) com página falsa: nada na GC. Cada teste diz a proteção que cobre."""
import ast
import os
from datetime import date, datetime

import pytest

from app_unico import config, remocao_teste as rt
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.remocao_teste import api
from modulos.garga import core, security

ADMIN = "42"
HOJE = date(2026, 12, 5)
TEXTO = "TESTE-GARGA-0512 observacao do teste"


def linha_obs(obsid, texto, por=ADMIN, quando="2026-12-05 10:00:00", botao=True):
    return {"id": "", "celulas": [
        {"texto": quando, "colspan": 1, "href": "", "obsid": ""},
        {"texto": "Staff", "colspan": 1, "href": f"/player/{por}", "obsid": ""},
        {"texto": texto, "colspan": 1, "href": "", "obsid": ""},
        {"texto": "Remover" if botao else "", "colspan": 1, "href": "", "obsid": obsid if botao else ""}]}


def linha_pun(id_, nivel="1", por=ADMIN, aplicado="05/12/2026, 10:00:00", visivel="12/12/2026", detalhe=""):
    def c(t, href=""):
        return {"texto": t, "colspan": 1, "href": href, "obsid": ""}

    principal = {"id": "", "celulas": [c(str(id_)), c("Staff", f"/player/{por}"), c("Antijogo"), c(""), c("15"),
                                       c(nivel), c("20/12/2026"), c(visivel), c(aplicado), c("Detalhes")]}
    extra = {"id": f"punishment_detail_{id_}", "celulas": [{"texto": f"OBSERVAÇÃO INTERNA {detalhe}", "colspan": 10,
                                                            "href": "", "obsid": ""}]}
    return [principal, extra]


class Site:
    """O que a GC faz: `disableOBS` tira a linha; `removePunishment` tira a ÚLTIMA (maior ID) punição visível."""

    def __init__(self, obs=(), puns=()):
        self.obs, self.puns = list(obs), [x for p in puns for x in p]
        self.cliques, self.esperas, self.aba = [], 0, ""
        self.obedece = True               # False: o clique não muda nada (a GC pediu confirmação, por exemplo)
        self.dialogo = None               # (tipo, mensagem): a GC abre um confirm() ao clicar; só age se for aceito
        self.ouvintes, self.aceitou = [], []

    def on(self, evento, funcao):
        assert evento == "dialog"
        self.ouvintes.append(funcao)

    def remove_listener(self, evento, funcao):
        self.ouvintes.remove(funcao)

    def evaluate(self, js, arg=None):
        return None

    def wait_for_timeout(self, ms):
        self.esperas += 1

    def locator(self, seletor):
        site = self
        existe = {rt.BOTAO_PUN: 1 if any(l["id"] == "" and l["celulas"][0]["texto"] for l in self.puns) else 0}
        n = existe.get(seletor, sum(1 for l in self.obs if seletor.endswith(f'[data-obsid="{l["celulas"][3]["obsid"]}"]')
                                    and l["celulas"][3]["obsid"]))

        class Alvo:
            first = property(lambda s: s)

            def count(s):
                return n

            def click(s, **k):
                site.cliques.append(seletor)
                if site.dialogo is not None:
                    d = type("D", (), {"type": site.dialogo[0], "message": site.dialogo[1],
                                       "accept": lambda self: site.aceitou.append(1), "dismiss": lambda self: None})()
                    for f in list(site.ouvintes):
                        f(d)
                    if not site.aceitou:
                        return                                   # confirm() cancelado: nada acontece (como no teste real)
                if site.obedece:
                    site._efeito(seletor)

        return Alvo()

    def _efeito(self, seletor):
        if seletor.startswith(rt.BOTAO_OBS):
            self.obs = [l for l in self.obs if f'[data-obsid="{l["celulas"][3]["obsid"]}"]' not in seletor]
        else:
            ids = [int(l["celulas"][0]["texto"]) for l in self.puns if l["id"] == ""]
            ultimo = max(ids)
            self.puns = [l for l in self.puns if l["celulas"][0]["texto"] != str(ultimo)
                         and l["id"] != f"punishment_detail_{ultimo}"]


@pytest.fixture(autouse=True)
def mundo(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "APP_DIR", str(tmp_path))
    monkeypatch.setattr(core, "LOCAL_PREFS_FILE", str(tmp_path / "prefs.json"))
    security.salvar_criptografado(core.LOCAL_PREFS_FILE, {"admin_id": ADMIN}, core.APP_DIR)
    monkeypatch.setattr(rt, "_agora", lambda: datetime(2026, 12, 5, 12, 0, 0))
    monkeypatch.setattr(rt, "_abrir_membro", lambda pagina, admin: pagina.cliques.append(("abrir", admin)) or None)

    def ler(pagina, aba, seletor):
        pagina.aba = aba
        return list(pagina.obs if aba == rt.ABA_OBS else pagina.puns)

    monkeypatch.setattr(rt, "_ler", ler)
    monkeypatch.setattr(config, "REMOCAO_DE_TESTE_LIGADA", True)
    api._pedidos.clear()


def erro(fn, *a, **k):
    with pytest.raises(ErroDeRota) as e:
        fn(*a, **k)
    return e.value.status, e.value.codigo


# ----------------------------------------------------------------- observação
def test_ler_traz_o_href_do_por_e_o_obsid_que_o_leitor_geral_nao_traz():
    """No teste real de 05/12 a leitura usava o leitor geral (sem href nem obsid): a linha do teste parecia de outro admin."""
    assert "href" in rt.JS_LINHAS and "obsid" in rt.JS_LINHAS and "data-obsid" in rt.JS_LINHAS
    corpo = open(rt.__file__, encoding="utf-8").read()
    assert "JS_LINHAS, seletor" in corpo and "_esperar_linhas" not in corpo


def test_remove_a_observacao_do_teste_e_so_ela():
    site = Site(obs=[linha_obs("1", "outra coisa"), linha_obs("2", TEXTO), linha_obs("3", "mais uma")])
    assert rt.remover("observacao", TEXTO, site) == {"removida": True, "tipo": "observacao"}
    assert site.cliques == [("abrir", ADMIN), f'{rt.BOTAO_OBS}[data-obsid="2"]']
    assert [l["celulas"][3]["obsid"] for l in site.obs] == ["1", "3"]


@pytest.mark.parametrize("linhas,codigo", [
    ([linha_obs("1", "nada a ver")], "linha_nao_encontrada"),
    ([linha_obs("1", TEXTO), linha_obs("2", TEXTO + " de novo")], "linha_ambigua"),
    ([linha_obs("1", TEXTO, por="99")], "linha_de_outro_admin"),
    ([linha_obs("1", TEXTO, por="")], "linha_de_outro_admin"),
    ([linha_obs("1", TEXTO, quando="2026-12-04 23:59:00")], "linha_nao_e_de_hoje"),
    ([linha_obs("1", TEXTO, quando="")], "linha_nao_e_de_hoje"),
    ([linha_obs("1", TEXTO, botao=False)], "linha_sem_botao"),
])
def test_observacao_na_duvida_nao_clica(linhas, codigo):
    site = Site(obs=linhas)
    assert erro(rt.remover, "observacao", TEXTO, site) == (409, codigo)
    assert site.cliques == [("abrir", ADMIN)]


def test_observacao_que_a_gc_nao_tirou_fica_incerta_e_nao_repete():
    site = Site(obs=[linha_obs("2", TEXTO)])
    site.obedece = False
    assert erro(rt.remover, "observacao", TEXTO, site) == (502, "resultado_incerto")
    assert len([c for c in site.cliques if isinstance(c, str)]) == 1 and site.esperas == rt.ESPERA_CONFIRMAR_S


def test_botao_duplicado_nao_clica(monkeypatch):
    site = Site(obs=[linha_obs("2", TEXTO)])
    monkeypatch.setattr(site, "locator", lambda s: type("A", (), {"count": lambda self: 2})())
    assert erro(rt.remover, "observacao", TEXTO, site) == (409, "botao_nao_unico")


# ----------------------------------------------------------------- C1
def punicoes_com(*extras, nossa=None):
    return [*extras, *(nossa if nossa is not None else linha_pun(500, detalhe=TEXTO))]


def test_remove_o_c1_do_teste_quando_e_a_ultima():
    site = Site(puns=[linha_pun(300, aplicado="01/12/2026, 09:00:00"), linha_pun(500, detalhe=TEXTO)])
    assert rt.remover("c1", TEXTO, site) == {"removida": True, "tipo": "c1"}
    assert site.cliques == [("abrir", ADMIN), rt.BOTAO_PUN]
    assert [l["celulas"][0]["texto"] for l in site.puns if l["id"] == ""] == ["300"]


@pytest.mark.parametrize("outras,nossa,codigo", [
    ([], {"nivel": "2"}, "nao_e_c1"),
    ([], {"nivel": "ban"}, "nao_e_c1"),
    ([], {"por": "99"}, "linha_de_outro_admin"),
    ([], {"aplicado": "04/12/2026, 23:00:00"}, "linha_nao_e_de_hoje"),
    ([], {"visivel": "01/12/2026"}, "nao_esta_visivel"),
    ([linha_pun(600, aplicado="05/12/2026, 11:00:00")], {}, "nao_e_a_ultima"),          # ID maior
    ([linha_pun(100, aplicado="05/12/2026, 11:00:00")], {}, "nao_e_a_ultima"),          # mais recente
    ([linha_pun(100, aplicado="")], {}, "nao_e_a_ultima"),                               # data ilegível: na dúvida
])
def test_c1_na_duvida_nao_clica(outras, nossa, codigo):
    site = Site(puns=[*outras, linha_pun(500, detalhe=TEXTO, **nossa)])
    assert erro(rt.remover, "c1", TEXTO, site) == (409, codigo)
    assert rt.BOTAO_PUN not in site.cliques


def test_c1_sem_texto_ou_texto_repetido_ou_tabela_ilegivel_nao_clica():
    assert erro(rt.remover, "c1", TEXTO, Site(puns=[linha_pun(500, detalhe="outro")]))[1] == "linha_nao_encontrada"
    dupla = Site(puns=[linha_pun(500, detalhe=TEXTO), linha_pun(501, detalhe=TEXTO)])
    assert erro(rt.remover, "c1", TEXTO, dupla)[1] == "linha_ambigua"
    assert erro(rt.remover, "c1", TEXTO, Site())[1] == "tabela_nao_lida"
    assert erro(rt.remover, "c1", TEXTO, Site(puns=[linha_pun("x", detalhe=TEXTO)]))[1] == "tabela_nao_lida"


def test_confirm_do_navegador_e_aceito_uma_vez_quando_fala_em_remover():
    site = Site(puns=[linha_pun(500, detalhe=TEXTO)])
    site.dialogo = ("confirm", "Deseja remover a última punição?")
    assert rt.remover("c1", TEXTO, site) == {"removida": True, "tipo": "c1"}
    assert site.aceitou == [1] and site.ouvintes == []                # o ouvinte sai depois do clique


@pytest.mark.parametrize("dialogo", [("alert", "Remover a punição"), ("confirm", "Bom dia"), ("prompt", "remover")])
def test_dialogo_que_nao_e_a_confirmacao_esperada_e_cancelado(dialogo):
    site = Site(puns=[linha_pun(500, detalhe=TEXTO)])
    site.dialogo = dialogo
    assert erro(rt.remover, "c1", TEXTO, site) == (502, "resultado_incerto") and site.aceitou == []


def test_c1_que_tira_mais_de_uma_ou_outra_fica_incerto():
    """Se depois do clique sumir outra linha (ou a nossa não sair), não é sucesso: o conjunto tem de ser exato."""
    site = Site(puns=[linha_pun(300, aplicado="01/12/2026, 09:00:00"), linha_pun(500, detalhe=TEXTO)])
    efeito = site._efeito
    site._efeito = lambda s: (efeito(s), setattr(site, "puns", []))      # a GC levou tudo
    assert erro(rt.remover, "c1", TEXTO, site) == (502, "resultado_incerto")
    nada = Site(puns=[linha_pun(500, detalhe=TEXTO)])
    nada.obedece = False
    assert erro(rt.remover, "c1", TEXTO, nada) == (502, "resultado_incerto")


# ----------------------------------------------------------------- conta e entrada
@pytest.mark.parametrize("tipo,texto", [("ban", TEXTO), ("c2", TEXTO), ("", TEXTO)])
def test_so_observacao_e_c1_ban_fica_fora(tipo, texto):
    assert erro(rt.remover, tipo, texto, Site()) == (400, "tipo_invalido")


@pytest.mark.parametrize("texto", ["curto", "x" * 201, " " + TEXTO, TEXTO + " ", "a\nb" + "c" * 10, None, 5])
def test_texto_fora_da_regra_e_recusado(texto):
    assert erro(rt.remover, "observacao", texto, Site())[1] == "texto_invalido"


@pytest.mark.parametrize("prefs", [{}, {"admin_id": ""}, {"admin_id": "0"}, {"admin_id": "abc"}, {"admin_id": "042"}])
def test_sem_admin_valido_nem_abre_a_pagina(prefs):
    security.salvar_criptografado(core.LOCAL_PREFS_FILE, prefs, core.APP_DIR)
    site = Site(obs=[linha_obs("2", TEXTO)])
    assert erro(rt.remover, "observacao", TEXTO, site) == (409, "admin_nao_configurado") and site.cliques == []


def test_prefs_ilegiveis_nao_viram_admin():
    open(core.LOCAL_PREFS_FILE, "wb").write(b"lixo")
    assert erro(rt.remover, "observacao", TEXTO, Site())[0] == 503


def test_a_conta_aberta_e_sempre_a_do_admin_salvo():
    site = Site(obs=[linha_obs("2", TEXTO)])
    rt.remover("observacao", TEXTO, site)
    assert site.cliques[0] == ("abrir", ADMIN)


def test_so_estes_dois_seletores_sao_clicados_e_so_aqui():
    codigo = open(rt.__file__, encoding="utf-8").read()
    arvore = ast.parse(codigo)
    chamadas = [n for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_clicar"]
    assert len(chamadas) == 2
    cliques = [n for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in
               ("click", "fill", "press", "check", "select_option", "dispatch_event")]
    assert len(cliques) == 1                                  # o do `_clicar`


# ----------------------------------------------------------------- rota protegida
def uso(tipo="observacao", texto=TEXTO, **extra):
    return {"tipo": tipo, "texto": texto, **extra}


def test_chave_desligada_e_501_e_nada_e_preparado(monkeypatch):
    monkeypatch.setattr(config, "REMOCAO_DE_TESTE_LIGADA", False)
    assert erro(api.preparar, uso()) == (501, "acao_real_desligada") and not api._pedidos
    assert config.REMOCAO_DE_TESTE_LIGADA is False or True       # (o valor de fábrica é conferido abaixo)


def test_a_chave_vem_desligada_de_fabrica():
    import importlib
    assert importlib.reload(config).REMOCAO_DE_TESTE_LIGADA is False


def test_preparar_e_executar_com_confirmacao(monkeypatch):
    chamadas = []
    monkeypatch.setattr(rt, "remover", lambda tipo, texto: chamadas.append((tipo, texto)) or {"removida": True})
    saida = api.preparar(uso())
    assert saida["confirmacao_exigida"] == api.CONFIRMACAO and chamadas == []
    assert api.executar(uso(confirmacao=api.CONFIRMACAO), saida["pedido"]) == {"removida": True}
    assert chamadas == [("observacao", TEXTO)]
    assert erro(api.executar, uso(confirmacao=api.CONFIRMACAO), saida["pedido"]) == (401, "pedido_vencido")   # uso único


@pytest.mark.parametrize("troca,codigo", [({"texto": TEXTO + "x"}, "pedido_diferente"),
                                          ({"tipo": "c1"}, "pedido_diferente"),
                                          ({"confirmacao": "sim"}, "confirmacao_ausente")])
def test_executar_recusa_pedido_trocado_ou_sem_confirmacao(monkeypatch, troca, codigo):
    monkeypatch.setattr(rt, "remover", lambda *a: pytest.fail("não podia remover"))
    saida = api.preparar(uso())
    corpo = {**uso(confirmacao=api.CONFIRMACAO), **troca}
    assert erro(api.executar, corpo, saida["pedido"])[1] == codigo


def test_executar_sem_pedido_ou_vencido_ou_campo_a_mais(monkeypatch):
    monkeypatch.setattr(rt, "remover", lambda *a: pytest.fail("não podia remover"))
    assert erro(api.executar, uso(confirmacao=api.CONFIRMACAO), None) == (401, "pedido_vencido")
    assert erro(api.executar, uso(confirmacao=api.CONFIRMACAO, id="1"), "x") == (400, "campos_invalidos")
    saida = api.preparar(uso())
    api._pedidos[saida["pedido"]]["vence"] = 0
    assert erro(api.executar, uso(confirmacao=api.CONFIRMACAO), saida["pedido"]) == (401, "pedido_vencido")


def test_chave_desligada_depois_de_preparar_nao_executa(monkeypatch):
    monkeypatch.setattr(rt, "remover", lambda *a: pytest.fail("não podia remover"))
    saida = api.preparar(uso())
    monkeypatch.setattr(config, "REMOCAO_DE_TESTE_LIGADA", False)
    assert erro(api.executar, uso(confirmacao=api.CONFIRMACAO), saida["pedido"]) == (501, "acao_real_desligada")


def test_so_a_remocao_de_teste_entra_na_lista_fechada_alem_do_limpar():
    assert ("remocao_teste", "executar") in config.ROTAS_AGIR_LIBERADAS
    assert ("remocao_teste", "preparar") in config.ROTAS_QUE_EMITEM_ACAO
    assert len(config.ROTAS_AGIR_LIBERADAS) == 5          # Limpar, remoção de teste, os dois do Devolver RP e os antigos do Replay
    reg = Registro()
    reg.adicionar("remocao_teste", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    assert sorted((e, r) for _s, r, e in reg.listar()) == [("agir", "executar"), ("ler", "preparar")]
