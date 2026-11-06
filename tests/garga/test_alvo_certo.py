"""Auditoria: nenhuma ação grava ou pune sem provar que a página aberta é o alvo certo, e um passo refeito depois do
relogin não repete o que já foi feito."""
import queue
import threading
from types import SimpleNamespace

import pytest

from modulos.garga import core

STEAM_A, STEAM_B = "76561198000000001", "76561198000000002"


def _motor(**k):
    base = dict(modo=core.MODO_SMURF, main_id="111111", smurfs_ids=["222222"], obs_principal="", obs_smurfs="",
                admin_id="1", nivel_punicao="2 (x)", main_inativa=False, fila_eventos=queue.Queue(),
                evento_login=threading.Event(), invisivel=False)
    base.update(k)
    return core.GargaEnforcer(**base)


# ------------------------------------------------------------------ _ir_para: o ID inteiro, não um pedaço
@pytest.mark.parametrize("url,alvo,esperado", [
    ("https://gamersclub.com.br/player/186184", "186184", True),
    ("https://gamersclub.com.br/player/1861849", "186184", False),     # outro jogador cujo ID começa igual
    ("https://gamersclub.com.br/player/1186184", "186184", False),
    ("https://cx.gamersclub.com.br/admin/toxicidade/analisar/186196", "186184", False),
    ("https://cx.gamersclub.com.br/admin/toxicidade/analisar/186184", "186184", True),
    ("https://gamersclub.com.br/admins/membros/view/186184/", "186184", True),
    ("https://gamersclub.com.br/player/186184-nick", "186184", True),
])
def test_url_precisa_ter_o_id_inteiro_do_alvo(url, alvo, esperado):
    assert core._url_e_do_alvo(url, alvo) is esperado


class _PaginaNav:
    def __init__(self, url_final):
        self.url = url_final
        self.vai = 0

    def goto(self, url, **k):
        self.vai += 1

    def wait_for_timeout(self, ms): pass


def test_redirecionamento_para_id_parecido_nao_passa(monkeypatch):
    monkeypatch.setattr(core, "_estado_sync", lambda pg: ("jogador", "perfil", ""))
    pg = _PaginaNav("https://gamersclub.com.br/player/1861849")
    with pytest.raises(RuntimeError, match="não corresponde ao alvo"):
        _motor()._ir_para(pg, "https://gamersclub.com.br/player/186184")


def test_pagina_do_proprio_alvo_passa(monkeypatch):
    monkeypatch.setattr(core, "_estado_sync", lambda pg: ("jogador", "perfil", ""))
    _motor()._ir_para(_PaginaNav("https://gamersclub.com.br/player/186184"), "https://gamersclub.com.br/player/186184")


# ------------------------------------------------------------------ resultado do report: a página mostra o report certo
def test_numero_do_report_na_pagina():
    assert core.numero_do_report("Menu\nANALISANDO REPORT ID 186184\nProvas") == "186184"
    assert core.numero_do_report("Analisando report id: 186184") == "186184"
    assert core.numero_do_report("lista de pendentes") is None


class _PaginaReport:
    def __init__(self, corpo):
        self.corpo, self.cliques = corpo, 0

    def inner_text(self, seletor, timeout=0):
        return self.corpo

    def wait_for_timeout(self, ms):
        pass


class _PaginaTituloAtrasado(_PaginaReport):
    """A GC desenha o formulário antes do título: as primeiras leituras do corpo vêm sem o número."""

    def __init__(self, corpo, leituras_sem_titulo):
        super().__init__(corpo)
        self.faltam = leituras_sem_titulo

    def inner_text(self, seletor, timeout=0):
        self.faltam -= 1
        return "Resultado da análise" if self.faltam >= 0 else self.corpo

    def get_by_role(self, *a, **k):
        return SimpleNamespace(count=lambda: 0)

    def locator(self, *a, **k):
        return SimpleNamespace(count=lambda: 0)


def _acao(report="186184"):
    return {"tipo": "resultado_report", "url": f"https://cx.gamersclub.com.br/admin/toxicidade/analisar/{report}",
            "resultado": "Cartão 1", "comentario": "Celso - toxicidade"}


def _motor_report(monkeypatch):
    m = _motor()
    salvou = []

    class Sel:
        def select_option(self, **k): salvou.append("select")

    class Campo:
        def fill(self, t): salvou.append("fill")

    monkeypatch.setattr(m, "_ir_para", lambda pg, url: None)
    monkeypatch.setattr(m, "_ler_formulario_resultado", lambda pg: (Sel(), Campo(), ["Cartão 1"], "Cartão 1", "Celso - toxicidade"))
    monkeypatch.setattr(core, "_clicar", lambda loc: salvou.append("clicou"))
    return m, salvou


def test_resultado_nao_grava_na_pagina_de_outro_report(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    estado, detalhe = m._salvar_resultado(_PaginaReport("ANALISANDO REPORT ID 186184"), "186196", _acao("186196"))
    assert estado == "falhou" and "186196" in detalhe and "Nada foi salvo" in detalhe
    assert salvou == []


def test_resultado_nao_grava_se_a_pagina_nao_mostra_o_numero(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    estado, _ = m._salvar_resultado(_PaginaReport("lista de pendentes"), "186184", _acao())
    assert estado == "falhou" and salvou == []


def test_resultado_espera_o_titulo_que_aparece_depois_do_formulario(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    m._salvar_resultado(_PaginaTituloAtrasado("ANALISANDO REPORT ID 186184", 5), "186184", _acao())
    assert salvou[:2] == ["select", "fill"]


def test_resultado_reabre_a_pagina_uma_vez_se_o_titulo_nao_aparecer(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    aberturas = []
    monkeypatch.setattr(m, "_ir_para", lambda pg, url: aberturas.append(url))
    leituras = core.ESPERA_TITULO_REPORT_MS // core.PASSO_TITULO_REPORT_MS
    m._salvar_resultado(_PaginaTituloAtrasado("ANALISANDO REPORT ID 186184", leituras), "186184", _acao())
    assert len(aberturas) == 2 and salvou[:2] == ["select", "fill"]


def test_resultado_nao_reabre_nem_grava_quando_o_titulo_e_de_outro_report(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    aberturas = []
    monkeypatch.setattr(m, "_ir_para", lambda pg, url: aberturas.append(url))
    estado, _ = m._salvar_resultado(_PaginaTituloAtrasado("ANALISANDO REPORT ID 186184", 3), "186196", _acao("186196"))
    assert estado == "falhou" and salvou == [] and len(aberturas) == 1


def test_navegador_fechado_durante_a_espera_do_titulo_nao_vira_pagina_errada(monkeypatch):
    m, salvou = _motor_report(monkeypatch)

    class Fechada(_PaginaReport):
        def inner_text(self, seletor, timeout=0):
            raise RuntimeError("Target page, context or browser has been closed")

    with pytest.raises(core.NavegadorFechado):
        m._salvar_resultado(Fechada(""), "186184", _acao())
    assert salvou == []


class _PaginaComSalvar(_PaginaReport):
    """Página com o botão Salvar; `corpos` são as leituras do corpo em sequência (a última se repete)."""

    def __init__(self, corpos, salvou):
        super().__init__("")
        self.corpos, self.salvou = list(corpos), salvou

    def inner_text(self, seletor, timeout=0):
        return self.corpos.pop(0) if len(self.corpos) > 1 else self.corpos[0]

    def get_by_role(self, *a, **k):
        return SimpleNamespace(count=lambda: 1, first="botão")


def test_resultado_nao_clica_em_salvar_se_a_pagina_mudou_depois_de_preencher(monkeypatch):
    m, salvou = _motor_report(monkeypatch)
    pagina = _PaginaComSalvar(["ANALISANDO REPORT ID 186184", "ANALISANDO REPORT ID 186196"], salvou)
    estado, detalhe = m._salvar_resultado(pagina, "186184", _acao())
    assert estado == "falhou" and "Nada foi salvo" in detalhe and "clicou" not in salvou


def test_confirmacao_nao_vale_na_pagina_de_outro_report(monkeypatch):
    m, _ = _motor_report(monkeypatch)
    corpo = "ANALISANDO REPORT ID 186196 Resultado do Report Cartão 1 Celso - toxicidade Resultado da análise"
    assert m._resultado_gravado(_PaginaReport(corpo), "186184", "Cartão 1", "Celso - toxicidade") is False
    assert m._resultado_gravado(_PaginaReport(corpo), "186196", "Cartão 1", "Celso - toxicidade") is True


# ------------------------------------------------------------------ Steam64 da URL do painel
class _PaginaEmac:
    def __init__(self, dados):
        self.dados, self.atual = dados, None

    def wait_for_function(self, *a, **k): pass

    def evaluate(self, js):
        return self.dados[self.atual]


def _com_painel(monkeypatch, m, dados):
    pag = _PaginaEmac(dados)
    monkeypatch.setattr(m, "_pagina", lambda: pag)
    monkeypatch.setattr(m, "_ir_para", lambda p, url: setattr(p, "atual", url.rsplit("/", 1)[-1]))


def test_painel_que_mostra_outro_steam_aborta(monkeypatch):
    m = _motor(main_id=STEAM_A, smurfs_ids=["222222"])
    _com_painel(monkeypatch, m, {STEAM_A: {"gc_id": "111111", "steam": STEAM_B}})
    with pytest.raises(RuntimeError, match="Nada foi aplicado"):
        m._resolver_ids_steam(None)


def test_painel_do_steam_certo_passa(monkeypatch):
    m = _motor(main_id=STEAM_A, smurfs_ids=["222222"])
    _com_painel(monkeypatch, m, {STEAM_A: {"gc_id": "111111", "steam": STEAM_A}})
    m._resolver_ids_steam(None)
    assert m.main_id == "111111"


def test_principal_e_smurf_que_viram_a_mesma_conta_abortam(monkeypatch):
    m = _motor(main_id=STEAM_A, smurfs_ids=["111111"])
    _com_painel(monkeypatch, m, {STEAM_A: {"gc_id": "111111", "steam": STEAM_A}})
    with pytest.raises(RuntimeError, match="mesma conta"):
        m._resolver_ids_steam(None)


def test_dois_alvos_que_viram_a_mesma_conta_abortam(monkeypatch):
    m = _motor(modo=core.MODO_COMPARTILHAMENTO, main_id="", smurfs_ids=[STEAM_A, "111111"])
    _com_painel(monkeypatch, m, {STEAM_A: {"gc_id": "111111", "steam": STEAM_A}})
    with pytest.raises(RuntimeError, match="mesma conta"):
        m._resolver_ids_steam(None)


def test_id_repetido_e_punido_uma_vez_so():
    m = _motor(modo=core.MODO_COMPARTILHAMENTO, main_id="", smurfs_ids=["222222", "333333", "222222"])
    assert [alvo for alvo, _, _ in m._montar_plano()] == ["222222", "333333"]


# ------------------------------------------------------------------ relogin no meio do passo
def test_relogin_no_meio_da_inversao_nao_desbane_de_novo(monkeypatch):
    m = _motor(modo=core.MODO_INVERSAO, main_id="111111", smurfs_ids=["222222"])
    chamadas = []
    caiu = {"vez": 0}
    monkeypatch.setattr(m, "_pagina", lambda: object())
    monkeypatch.setattr(m, "_desbanir", lambda pg, alvo: chamadas.append("desbanir"))

    def punir(pg, alvo, acao):
        chamadas.append("punir")
        if caiu["vez"] == 0:
            caiu["vez"] = 1
            raise core.SessaoExpirada("url")

    monkeypatch.setattr(m, "_aplicar_punicao", punir)
    monkeypatch.setattr(m, "_relogin", lambda p, ctx, url: None)
    monkeypatch.setattr(core, "update_local_score", lambda *a: (0, 0))
    monkeypatch.setattr(m, "_historico_nuvem", lambda *a, **k: None)
    alvo, acoes, info = m._montar_plano()[0]
    m._com_sessao(None, lambda: m._executar_alvo(alvo, acoes, info, 1, 2), alvo)
    assert chamadas == ["desbanir", "punir", "punir"]
    assert m._falhas == 0


def test_relogin_depois_do_envio_nao_reenvia_a_mensagem(monkeypatch):
    m = _motor(modo=core.MODO_ALERTA, main_id="", smurfs_ids=["222222"],
               toxicidade={"nome": "x", "obs": "x", "assunto": "A", "texto": "T"})
    envios = []

    class Loc:
        first = None

        def __init__(self): self.first = self
        def wait_for(self, **k): pass

    class Pag:
        def locator(self, _): return Loc()

    monkeypatch.setattr(m, "_ir_para", lambda *a, **k: None)
    monkeypatch.setattr(core, "_preencher", lambda *a, **k: None)
    monkeypatch.setattr(core, "_parar", lambda pg: None)
    monkeypatch.setattr(core, "preparar_e_capturar_modal", lambda *a, **k: None)
    monkeypatch.setattr(core, "_clicar", lambda loc: envios.append("clique"))
    tentativas = {"n": 0}

    def registrar(pg, alvo, acao, caminho):
        tentativas["n"] += 1
        if tentativas["n"] == 1:
            raise core.SessaoExpirada("url")

    monkeypatch.setattr(m, "_registrar_print", registrar)
    acao = {"tipo": "mensagem", "nome": "x", "obs": "x", "assunto": "A", "texto": "T"}
    with pytest.raises(core.SessaoExpirada):
        m._enviar_mensagem(Pag(), "222222", acao)
    m._enviar_mensagem(Pag(), "222222", acao)           # o passo é refeito depois do relogin
    assert envios.count("clique") == 2                  # envelope + Enviar, uma vez só (sem reenviar a mensagem)
    assert tentativas["n"] == 2


# ------------------------------------------------------------------ EMAC / painel admin de outra conta
def test_emac_de_outro_steam_nao_preenche_o_jogador():
    j = core._novo_jogador(STEAM_A)
    ligadas = core.aplicar_emac(j, {"steam": STEAM_B, "nick": "Outro", "nome": "Fulano", "gc_id": "999999",
                                    "contas": [{"steam": "76561198000000009"}]})
    assert ligadas == [] and j["nick"] == "-" and j["gc_id"] == "Não encontrado"


def test_emac_do_proprio_steam_preenche():
    j = core._novo_jogador(STEAM_A)
    core.aplicar_emac(j, {"steam": STEAM_A, "nick": "Eu", "gc_id": "111111"})
    assert j["nick"] == "Eu" and j["gc_id"] == "111111"


def test_emac_sem_campo_steam_continua_valendo():
    j = core._novo_jogador(STEAM_A)
    core.aplicar_emac(j, {"nick": "Eu", "gc_id": "111111"})
    assert j["nick"] == "Eu"


# ------------------------------------------------------------------ revisão do Cyber
def test_id_na_query_ou_no_fragmento_nao_prova_o_alvo():
    assert core._url_e_do_alvo("https://gamersclub.com.br/player/999?ref=186184", "186184") is False
    assert core._url_e_do_alvo("https://gamersclub.com.br/player/999#186184", "186184") is False
    assert core._url_e_do_alvo("https://gamersclub.com.br/player/186184?ref=1", "186184") is True


def test_painel_sem_o_campo_steam_falha_fechado(monkeypatch):
    m = _motor(main_id=STEAM_A, smurfs_ids=["222222"])
    _com_painel(monkeypatch, m, {STEAM_A: {"gc_id": "111111"}})
    with pytest.raises(RuntimeError, match="Nada foi aplicado"):
        m._resolver_ids_steam(None)
    assert m.main_id == STEAM_A


def test_jogador_com_id_igual_ao_do_report_nao_pula_o_resultado(monkeypatch):
    m = _motor(modo=core.MODO_TOXICIDADE, main_id="", smurfs_ids=["186184"])
    chamadas = []
    monkeypatch.setattr(m, "_pagina", lambda: object())
    monkeypatch.setattr(m, "_aplicar_punicao", lambda pg, alvo, acao: chamadas.append("punicao"))
    monkeypatch.setattr(m, "_salvar_resultado", lambda pg, alvo, acao: chamadas.append("resultado"))
    monkeypatch.setattr(m, "_registrar", lambda *a: None)
    punir = {"tipo": "punicao"}
    m._executar_alvo("186184", [punir], core.INFO_TOX_PUNICAO, 1, 2)
    m._executar_alvo("186184", [{"tipo": "resultado_report"}], core.INFO_RESULTADO, 2, 2)
    assert chamadas == ["punicao", "resultado"]
