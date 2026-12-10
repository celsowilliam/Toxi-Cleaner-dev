"""Painel de Smurf, fase 2: ficha da conta (EMAC, perfil público e admin da GC), só leitura.

Três grupos: interpretação em Python puro; os JS contra fixtures anonimizadas com a ESTRUTURA das páginas reais
(Edge sem janela, pulado se não houver); e a orquestração com uma página falsa (bloco com erro vira None, a página
precisa provar que é a do jogador, só as abas de leitura são abertas).
"""
import json
import os

import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import contas

STEAM = "76561198000000001"
GC = "111111"
DADOS = os.path.join(os.path.dirname(__file__), "dados")


def _html(nome, **troca):
    texto = open(os.path.join(DADOS, nome), encoding="utf-8").read()
    for k, v in troca.items():
        texto = texto.replace(k, v)
    return texto


def _lin(*textos, id="", colspan=1):
    return {"id": id, "celulas": [{"texto": t, "colspan": colspan} for t in textos]}


# ------------------------------------------------------------------ interpretação (Python puro)
def test_card_lobby_com_vitorias_e_derrotas():
    assert contas.lobby_do_card({"partidas": "24 Partidas", "detalhe": "10 Vitórias 14 Derrotas"}) == {
        "lobby_partidas": 24, "vitorias": 10, "derrotas": 14}


def test_card_lobby_sem_partidas_e_zero_sem_detalhe():
    assert contas.lobby_do_card({"partidas": "0 Partidas", "detalhe": ""}) == {
        "lobby_partidas": 0, "vitorias": 0, "derrotas": 0}


def test_card_lobby_com_partidas_mas_sem_detalhe_nao_inventa_vitorias():
    assert contas.lobby_do_card({"partidas": "5 Partidas", "detalhe": ""}) == {
        "lobby_partidas": 5, "vitorias": None, "derrotas": None}


def test_card_lobby_ilegivel_falha():
    with pytest.raises(contas.Falha):
        contas.lobby_do_card({"partidas": "", "detalhe": ""})


def test_observacoes_pulam_a_linha_nenhum_registro():
    assert contas.observacoes_das_linhas([_lin("Nenhum registro.", colspan=6)]) == []
    linhas = [_lin("2026-10-14 16:12:35", "staff", "texto - alerta", "Remover")]
    assert contas.observacoes_das_linhas(linhas) == [{"data": "2026-10-14 16:12:35", "texto": "texto - alerta"}]


def test_punicoes_pulam_a_linha_de_detalhes():
    linhas = [_lin("21862", "222222", "Antijogo", "1", "0", "1", "23/09/2021", "06/01/2022", "16/09/2021", "botões"),
              _lin("nota", "x", "y", "z", "w", "a", "b", "c", "d", "e", id="punishment_detail_21862")]
    saida = contas.punicoes_das_linhas(linhas)
    assert len(saida) == 1 and saida[0]["id"] == "21862" and saida[0]["motivo"] == "Antijogo"
    assert saida[0]["punido_ate"] == "23/09/2021" and saida[0]["aplicado_em"] == "16/09/2021"


def test_ban_atual_com_motivo():
    d = {"alertas": ["Player está BANIDO: Uso de contas secundárias (smurf) por staff_a em 2026-09-19 10:00:00 até 2027-01-01 00:00:00"],
         "linha_ban": ""}
    ban = contas.ban_do_admin(d)
    assert ban["banido"] is True and ban["ja_foi_banido"] is True
    assert ban["motivo_ban"] == "Uso de contas secundárias (smurf)" and ban["motivo_tipo"] == "Smurf"


def test_ban_antigo_ja_desbanido_nao_conta_como_banido():
    d = {"alertas": ["Player já foi banido: Cheat por staff_a em 2025-01-01 e foi desbanido por staff_b em 2025-02-01"],
         "linha_ban": ""}
    assert contas.ban_do_admin(d) == {"banido": False, "ja_foi_banido": True, "motivo_ban": "", "motivo_tipo": ""}


def test_sem_aviso_nao_e_banido():
    assert contas.ban_do_admin({"alertas": ["Bem-vindo"], "linha_ban": ""})["banido"] is False


def test_aviso_fora_do_alert_ainda_e_visto():
    d = {"alertas": [], "linha_ban": "Player está BANIDO: Toxicidade por staff em 2026-01-01 até 2026-02-01"}
    assert contas.ban_do_admin(d)["banido"] is True


# ------------------------------------------------------------------ os JS contra a estrutura das páginas
@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        b = pw.chromium.launch(channel="msedge", headless=True)
    except Exception:
        pw.stop()
        pytest.skip("Edge não disponível para testar os JS")
    yield b
    b.close()
    pw.stop()


def _pagina(navegador, html):
    pg = navegador.new_page()
    pg.set_content(html)
    return pg


def test_js_emac_le_contas_hwids_e_system_uuid(navegador):
    d = _pagina(navegador, _html("emac_conta.html")).evaluate(core.JS_EMAC_COMPLETO)
    assert d["steam"] == STEAM and d["gc_id"] == GC and len(d["contas"]) == 3 and len(d["ips"]) == 2
    assert [h["valor"] for h in d["hwids"] if h["tipo"] == "SYSTEM UUID"] == ["{00000000-0000-0000-0000-00000000AAAA}"]


def test_js_perfil_publico_le_o_card_do_cs2_e_o_steam(navegador):
    d = _pagina(navegador, _html("perfil_publico_lobby.html")).evaluate(contas.JS_PERFIL_PUBLICO)
    assert d["steam"] == STEAM
    assert contas.lobby_do_card(d["lobby"]) == {"lobby_partidas": 24, "vitorias": 10, "derrotas": 14}   # não o card do CSGO (0)


def test_js_perfil_sem_card_devolve_none(navegador):
    assert _pagina(navegador, "<html><body>nada</body></html>").evaluate(contas.JS_PERFIL_PUBLICO)["lobby"] is None


def test_js_admin_le_steam_e_aviso(navegador):
    alerta = '<div class="alert alert-danger"><p>Player está BANIDO: Cheat por staff em 2026-01-01 até 2026-02-01</p></div>'
    d = _pagina(navegador, _html("admin_conta.html", **{"<!--ALERTA-->": alerta})).evaluate(contas.JS_ADMIN_CONTA)
    assert d["steam"] == STEAM and contas.ban_do_admin(d)["banido"] is True
    d = _pagina(navegador, _html("admin_conta.html")).evaluate(contas.JS_ADMIN_CONTA)
    assert contas.ban_do_admin(d)["banido"] is False


def test_js_das_listas_do_admin_ignoram_a_tabela_aninhada_dos_detalhes(navegador):
    pg = _pagina(navegador, _html("admin_conta.html"))
    obs = contas.observacoes_das_linhas(pg.evaluate(contas._LINHAS, contas.SEL_OBS))
    assert [o["data"] for o in obs] == ["2026-10-14 16:12:35", "2021-10-08 04:15:02"]
    assert obs[0]["texto"] == "https://exemplo.invalid/p.png- alerta"
    pun = contas.punicoes_das_linhas(pg.evaluate(contas._LINHAS, contas.SEL_PUNICOES))
    assert [p["id"] for p in pun] == ["21862", "21863"]       # a linha de detalhes e a tabela dentro dela não entram
    assert pun[1]["nivel"] == "2" and pun[1]["punido_ate"] == "08/10/2021"


def test_js_das_listas_sem_tabela_devolve_none_e_periodos_leem_o_select(navegador):
    assert _pagina(navegador, "<html></html>").evaluate(contas._LINHAS, contas.SEL_OBS) is None
    pg = _pagina(navegador, _html("admin_conta.html"))
    assert contas.partidas_por_mes({"partidas_lista": pg.evaluate(contas.JS_PERIODOS)}) == [("10/2026", 7), ("09/2026", 12)]
    assert _pagina(navegador, "<html></html>").evaluate(contas.JS_PERIODOS) is None


def test_nenhum_js_da_ficha_clica_em_nada():
    for js in (contas.JS_PERFIL_PUBLICO, contas.JS_ADMIN_CONTA, contas._LINHAS, contas.JS_PERIODOS, core.JS_EMAC_COMPLETO):
        assert "click" not in js and "submit" not in js


# ------------------------------------------------------------------ orquestração com página falsa
class Pagina:
    """Responde por URL; guarda as abas clicadas. `roteiro[trecho_da_url]` = respostas de cada leitura."""

    def __init__(self, roteiro, redireciona=None):
        self.roteiro, self.redireciona = roteiro, redireciona or {}
        self.url, self.abas, self.visitadas = "", [], []

    def goto(self, url, **k):
        self.visitadas.append(url)
        self.url = self.redireciona.get(url, url)

    def wait_for_timeout(self, ms): pass
    def wait_for_function(self, *a, **k): pass

    def _dados(self):
        return next(v for trecho, v in self.roteiro.items() if trecho in self.url)

    def evaluate(self, js, arg=None):
        if "a.click()" in js:
            self.abas.append(arg)
            return None
        d = self._dados()
        if js is core.JS_EMAC_COMPLETO: return d["emac"]
        if js is contas.JS_PERFIL_PUBLICO: return d["perfil"]
        if js is contas.JS_ADMIN_CONTA: return d["admin"]
        if js is contas.JS_PERIODOS: return d["periodos"]
        if js is contas.JS_STEAMS_DO_MEMBRO: return d["steams"]
        if js is contas._LINHAS:
            r = d["obs" if arg == contas.SEL_OBS else "pun"]
            if isinstance(r, Exception): raise r
            return r
        raise AssertionError("JS inesperado")


def _roteiro(**troca):
    emac = {"steam": STEAM, "gc_id": GC, "nick": "nick_exemplo", "level": "6", "tipo_conta": "Free",
            "ultimo_login": "01/01/2026 05:24", "ip_atual": "192.0.2.10",
            "contas": [{"steam": STEAM, "conta": "a", "ultimo": "x"}, {"steam": "76561198000000002", "conta": "b", "ultimo": "N/A"}],
            "hwids": [{"tipo": "HDD", "valor": "H1"}, {"tipo": "SYSTEM UUID", "valor": "{UUID-1}"}], "ips": [{"ip": "192.0.2.10"}]}
    r = {
        "/user/": {"emac": emac},
        "/player/": {"perfil": {"steam": STEAM, "lobby": {"partidas": "24 Partidas", "detalhe": "10 Vitórias 14 Derrotas"}}},
        "/admins/membros/view/": {
            "admin": {"steam": STEAM, "steams": [STEAM], "alertas": [], "linha_ban": ""}, "steams": [STEAM],
            "obs": [_lin("2026-10-14 16:12:35", "staff", "alerta", "Remover")],
            "pun": [_lin("1", "2", "Antijogo", "9", "0", "1", "a", "b", "c", "botões")],
            "periodos": ["10/2026 - 7 partidas jogadas"]},
    }
    for k, v in troca.items():
        r[k] = {**r[k], **v}
    return r


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch):
    monkeypatch.setattr(contas, "TENTATIVAS_LISTA", 3)
    monkeypatch.setattr(core, "_estado_sync", lambda pagina, timeout=1500: ("conteudo", "perfil", ""))


def test_ficha_completa():
    pg = Pagina(_roteiro())
    f = contas.ler_conta(pg, STEAM)
    assert f["erros"] == {}
    assert f["emac"]["gc_id"] == GC and f["emac"]["n_contas"] == 2 and f["emac"]["n_hwids"] == 2 and f["emac"]["n_ips"] == 1
    assert f["emac"]["system_uuid"] == "{UUID-1}"
    assert f["perfil_publico"] == {"lobby_partidas": 24, "vitorias": 10, "derrotas": 14, "em_partida": None}
    a = f["admin"]
    assert a["banido"] is False and a["observacoes"] == [{"data": "2026-10-14 16:12:35", "texto": "alerta"}]
    assert a["punicoes"][0]["motivo"] == "Antijogo" and a["partidas_por_mes"] == [{"mes": "10/2026", "partidas": 7}]
    assert set(pg.abas) == set(contas.ABAS_DE_LEITURA)


def test_ficha_sem_e_mail_nem_ip():
    texto = json.dumps(contas.ler_conta(Pagina(_roteiro()), STEAM), ensure_ascii=False)
    assert "192.0.2" not in texto and "ip_atual" not in texto      # o e-mail passou a ser lido em 10/12 (pedido do Celso); IP não


def test_steam_invalido_nao_abre_nada():
    pg = Pagina(_roteiro())
    with pytest.raises(ValueError):
        contas.ler_conta(pg, "123")
    assert pg.visitadas == []


def test_emac_de_outro_steam_derruba_o_emac_e_nao_abre_perfil_nem_admin():
    pg = Pagina(_roteiro(**{"/user/": {"emac": {"steam": "76561198000000009", "gc_id": GC}}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["emac"] is None and f["erros"]["emac"] == "steam_nao_confere"
    assert f["perfil_publico"] is None and f["admin"] is None
    assert not any("/player/" in u or "/admins/" in u for u in pg.visitadas)


def test_emac_sem_o_campo_steam_falha_fechado():
    pg = Pagina(_roteiro(**{"/user/": {"emac": {"gc_id": GC}}}))
    assert contas.ler_conta(pg, STEAM)["erros"]["emac"] == "steam_nao_confere"


def test_perfil_de_outro_steam_nao_derruba_o_admin():
    pg = Pagina(_roteiro(**{"/player/": {"perfil": {"steam": "76561198000000009", "lobby": {"partidas": "1", "detalhe": ""}}}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["perfil_publico"] is None and f["erros"]["perfil_publico"] == "steam_nao_confere"
    assert f["emac"] is not None and f["admin"] is not None


def test_admin_de_outro_steam_vira_none_e_nao_abre_as_abas():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"admin": {"steam": "76561198000000009", "alertas": [], "linha_ban": ""}}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"] is None and f["erros"]["admin"] == "steam_nao_confere"
    assert f["perfil_publico"] is not None and pg.abas == []


def test_pagina_redirecionada_para_id_parecido_nao_vale():
    pg = Pagina(_roteiro(), redireciona={f"{core.GC_LINK_PUBLICO}/player/{GC}": f"{core.GC_LINK_PUBLICO}/player/{GC}9"})
    f = contas.ler_conta(pg, STEAM)
    assert f["perfil_publico"] is None and f["erros"]["perfil_publico"] == "pagina_de_outro_alvo"


def test_pedido_de_login_vira_erro_login(monkeypatch):
    monkeypatch.setattr(core, "_estado_sync", lambda pagina, timeout=1500: ("sign in", "entrar", ""))
    f = contas.ler_conta(Pagina(_roteiro()), STEAM)
    assert f["emac"] is None and f["erros"]["emac"] == "login"


def test_lista_que_nao_carrega_so_zera_o_proprio_campo():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"obs": None}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"]["observacoes"] is None and f["erros"]["admin.observacoes"] == "lista_nao_carregou"
    assert f["admin"]["punicoes"] and f["admin"]["partidas_por_mes"]


def test_erro_inesperado_num_campo_nao_vaza_texto_da_pagina():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"pun": RuntimeError("conteúdo secreto da página")}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"]["punicoes"] is None and f["erros"]["admin.punicoes"] == "RuntimeError"
    assert "secreto" not in json.dumps(f, ensure_ascii=False)


def test_navegador_fechado_sobe():
    class Fechada(Pagina):
        def goto(self, url, **k):
            raise RuntimeError("Target page, context or browser has been closed")

    with pytest.raises(core.NavegadorFechado):
        contas.ler_conta(Fechada(_roteiro()), STEAM)


def test_so_as_abas_de_leitura_podem_ser_abertas():
    pg = Pagina(_roteiro())
    for href in ("#historicoPunicoes", "#historicoOBS", "#historicoPartidasLobby"):
        contas._abrir_aba(pg, href)
    for ruim in ("#", "#formBanir", "button.disableOBS", "#historicoOBS\"] , a[href=\"#x"):
        with pytest.raises(ValueError):
            contas._abrir_aba(pg, ruim)
    assert pg.abas == ["#historicoPunicoes", "#historicoOBS", "#historicoPartidasLobby"]


class _Resp:
    def __init__(self, corpo, url, status=200):
        self.corpo, self.url, self.status, self.ok = corpo, url, status, status == 200

    def json(self):
        return self.corpo


class PaginaComApi(Pagina):
    """Pagina + o GET da sessão (`pagina.context.request`), só o que o lobby-live-match usa."""

    def __init__(self, roteiro, ao_vivo):
        super().__init__(roteiro)
        self.pedidos = []
        pagina = self

        class Req:
            def get(self, url, **k):
                pagina.pedidos.append(url)
                return ao_vivo(url) if callable(ao_vivo) else _Resp(ao_vivo, url)

        self.context = type("Ctx", (), {"request": Req()})()


AO_VIVO = f"{core.GC_LINK_PUBLICO}/admins/players/lobby-live-match/{GC}"


def test_em_partida_vem_do_json_ao_vivo_do_admin():
    for corpo, esperado in (({"success": True, "data": []}, False), ({"success": True, "data": [{"x": 1}]}, True),
                            ({"success": False, "data": []}, None), ({"success": True}, None)):
        pg = PaginaComApi(_roteiro(), corpo)
        assert contas.ler_conta(pg, STEAM)["perfil_publico"]["em_partida"] is esperado
        assert pg.pedidos == [AO_VIVO]            # um GET só, e só no endereço do jogador provado


def test_em_partida_com_erro_do_json_nao_derruba_o_perfil():
    pg = PaginaComApi(_roteiro(), lambda url: _Resp({}, url, status=500))
    f = contas.ler_conta(pg, STEAM)
    assert f["perfil_publico"]["em_partida"] is None and f["perfil_publico"]["lobby_partidas"] == 24


def test_em_partida_nao_e_consultado_se_o_perfil_nao_prova_o_steam():
    pg = PaginaComApi(_roteiro(**{"/player/": {"perfil": {"steam": "76561198000000009", "lobby": {"partidas": "1", "detalhe": ""}}}}),
                      {"success": True, "data": []})
    assert contas.ler_conta(pg, STEAM)["perfil_publico"] is None and pg.pedidos == []


def test_em_partida_sem_a_sessao_da_pagina_fica_none():
    assert contas.ler_conta(Pagina(_roteiro()), STEAM)["perfil_publico"]["em_partida"] is None


# ------------------------------------------------------------------ resolver_steam (ID da GC -> Steam64)
def test_js_dos_steams_do_membro_le_so_o_campo_de_dados(navegador):
    assert _pagina(navegador, _html("admin_conta.html")).evaluate(contas.JS_STEAMS_DO_MEMBRO) == [STEAM]
    extra = ('<p class="form-control-static"><a href="https://steamcommunity.com/profiles/76561198000000002">x</a></p>'
             '<p class="form-control-static"><a href="https://steamcommunity.com/profiles/76561198000000002">repetido</a></p>')
    dois = _html("admin_conta.html", **{"<!--ALERTA-->": extra})
    assert sorted(_pagina(navegador, dois).evaluate(contas.JS_STEAMS_DO_MEMBRO)) == [STEAM, "76561198000000002"]
    fora = '<html><body><a href="https://steamcommunity.com/profiles/76561198000000009">solto</a></body></html>'
    assert _pagina(navegador, fora).evaluate(contas.JS_STEAMS_DO_MEMBRO) == []      # link fora do campo de dados não vale


def test_resolver_steam_le_o_steam_do_admin():
    pg = Pagina(_roteiro())
    assert contas.resolver_steam(pg, GC) == STEAM
    assert pg.visitadas == [f"{core.GC_BASE}/admins/membros/view/{GC}"]      # um só acesso, sem abas nem cliques
    assert pg.abas == []


def test_resolver_steam_gc_invalido_nao_abre_nada():
    pg = Pagina(_roteiro())
    for ruim in ("", "12a", "1/../2", None, "76561198000000001?x=1"):
        with pytest.raises(ValueError):
            contas.resolver_steam(pg, ruim)
    assert pg.visitadas == []


def test_resolver_steam_usa_o_perfil_publico_se_o_admin_nao_der_steam():
    for steams in ([], ["texto-solto"], ["123"]):
        pg = Pagina(_roteiro(**{"/admins/membros/view/": {"steams": steams}}))
        assert contas.resolver_steam(pg, GC) == STEAM
        assert pg.visitadas == [f"{core.GC_BASE}/admins/membros/view/{GC}", f"{core.GC_LINK_PUBLICO}/player/{GC}"]


def test_resolver_steam_nao_escolhe_entre_dois_steams_do_admin():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"steams": [STEAM, "76561198000000002"]},
                            "/player/": {"perfil": {"steam": "", "lobby": None}}}))
    with pytest.raises(contas.Falha) as e:
        contas.resolver_steam(pg, GC)
    assert str(e.value) == "steam_ambiguo"


def test_resolver_steam_sem_prova_em_nenhuma_pagina_falha_curto():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"steams": []}, "/player/": {"perfil": {"steam": "", "lobby": None}}}))
    with pytest.raises(contas.Falha) as e:
        contas.resolver_steam(pg, GC)
    assert str(e.value) == "steam_nao_encontrado"


def test_resolver_steam_pagina_de_outro_alvo_nao_vale():
    admin, perfil = f"{core.GC_BASE}/admins/membros/view/{GC}", f"{core.GC_LINK_PUBLICO}/player/{GC}"
    pg = Pagina(_roteiro(), redireciona={admin: admin + "9", perfil: perfil + "9"})
    with pytest.raises(contas.Falha) as e:
        contas.resolver_steam(pg, GC)
    assert str(e.value) == "pagina_de_outro_alvo"


def test_resolver_steam_admin_de_outro_alvo_ainda_tenta_o_perfil_certo():
    admin = f"{core.GC_BASE}/admins/membros/view/{GC}"
    assert contas.resolver_steam(Pagina(_roteiro(), redireciona={admin: admin + "9"}), GC) == STEAM


def test_resolver_steam_login_sobe_sem_tentar_o_fallback(monkeypatch):
    monkeypatch.setattr(core, "_estado_sync", lambda pagina, timeout=1500: ("sign in", "entrar", ""))
    pg = Pagina(_roteiro())
    with pytest.raises(contas.Falha) as e:
        contas.resolver_steam(pg, GC)
    assert str(e.value) == "login" and len(pg.visitadas) == 1


def test_resolver_steam_erro_inesperado_vira_falha_sem_texto_da_pagina():
    class Quebra(Pagina):
        def evaluate(self, js, arg=None):
            raise RuntimeError("conteúdo secreto da página")

    with pytest.raises(contas.Falha) as e:
        contas.resolver_steam(Quebra(_roteiro()), GC)
    assert str(e.value) == "RuntimeError"


def test_resolver_steam_navegador_fechado_sobe():
    class Fechada(Pagina):
        def goto(self, url, **k):
            raise RuntimeError("Target page, context or browser has been closed")

    with pytest.raises(core.NavegadorFechado):
        contas.resolver_steam(Fechada(_roteiro()), GC)


def test_js_do_resolver_nao_clica_em_nada():
    assert "click" not in contas.JS_STEAMS_DO_MEMBRO and "submit" not in contas.JS_STEAMS_DO_MEMBRO


# ------------------------------------------------------------------ bloco que não leu: registro e segunda tentativa
URL_ADMIN = f"{core.GC_BASE}/admins/membros/view/{GC}"


class PaginaAdminLenta(Pagina):
    """O admin abre em outro endereço nas primeiras `falhas` visitas (redirecionamento que não terminou)."""

    def __init__(self, roteiro, falhas):
        super().__init__(roteiro)
        self.falhas = falhas

    def goto(self, url, **k):
        self.visitadas.append(url)
        lento = url == URL_ADMIN and self.visitadas.count(URL_ADMIN) <= self.falhas
        self.url = f"{url}9" if lento else url


def test_admin_lento_na_primeira_vez_e_lido_na_segunda():
    pg = PaginaAdminLenta(_roteiro(), falhas=1)
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"] is not None and "admin" not in f["erros"]
    assert pg.visitadas.count(URL_ADMIN) == 2


def test_admin_que_continua_falhando_tenta_so_duas_vezes():
    pg = PaginaAdminLenta(_roteiro(), falhas=99)
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"] is None and f["erros"]["admin"] == "pagina_de_outro_alvo"
    assert pg.visitadas.count(URL_ADMIN) == 2


def test_steam_que_nao_confere_nao_e_repetido():
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"admin": {"steam": "76561198000000009", "alertas": [], "linha_ban": ""}}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["erros"]["admin"] == "steam_nao_confere" and pg.visitadas.count(URL_ADMIN) == 1


def test_login_nao_e_repetido(monkeypatch):
    monkeypatch.setattr(core, "_estado_sync", lambda pagina, timeout=1500: ("sign in", "entrar", ""))
    pg = Pagina(_roteiro())
    contas.ler_conta(pg, STEAM)
    assert pg.visitadas.count(URL_ADMIN) == 0        # sem GC ID (EMAC pediu login) nem chega ao admin


def test_motivo_da_falha_vai_para_o_registro_sem_texto_da_pagina(caplog):
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"pun": RuntimeError("conteúdo secreto da página")}}))
    with caplog.at_level("WARNING", logger="garga.painel_smurf"):
        contas.ler_conta(pg, STEAM)
    texto = " ".join(r.getMessage() for r in caplog.records)
    assert "admin.punicoes" in texto and "RuntimeError" in texto
    assert "secreto" not in texto


def test_admin_com_dois_steams_no_campo_vale_se_o_da_conta_esta_entre_eles():
    # o primeiro link da página é de outro Steam (observação/lista), mas o campo de dados do membro tem o da conta
    adm = {"steam": "76561198000000009", "steams": ["76561198000000009", STEAM], "alertas": [], "linha_ban": ""}
    f = contas.ler_conta(Pagina(_roteiro(**{"/admins/membros/view/": {"admin": adm}})), STEAM)
    assert f["admin"] is not None and "admin" not in f["erros"]


def test_admin_cujo_campo_nao_tem_o_steam_da_conta_continua_recusado():
    adm = {"steam": STEAM, "steams": ["76561198000000009"], "alertas": [], "linha_ban": ""}   # 1º link bate, mas o campo não
    pg = Pagina(_roteiro(**{"/admins/membros/view/": {"admin": adm}}))
    f = contas.ler_conta(pg, STEAM)
    assert f["admin"] is None and f["erros"]["admin"] == "steam_nao_confere" and pg.abas == []


def test_hardware_do_emac_sem_rede_nem_ip_e_limitado():
    hw = [{"tipo": "GPU", "valor": "NVIDIA RTX 3060"}, {"tipo": "gpu", "valor": "NVIDIA RTX 3060"},      # repetido some
          {"tipo": "WINDOWS", "valor": "Windows 10  Pro"}, {"tipo": "MAC", "valor": "AA:BB:CC:DD:EE:FF"},
          {"tipo": "MODEM MAC", "valor": "11:22"}, {"tipo": "IP", "valor": "192.0.2.10"},
          {"tipo": "SYSTEM UUID", "valor": "{U}"}, {"tipo": "HDD", "valor": ""}, {"tipo": "", "valor": "x"}]
    h = contas.hardware_do_emac(hw)
    assert set(h) == {"GPU", "WINDOWS"}
    assert [x["valor"] for x in h["GPU"]] == ["NVIDIA RTX 3060"] and h["WINDOWS"][0]["valor"] == "Windows 10 Pro"
    muitos = [{"tipo": "RAM", "valor": f"r{i}"} for i in range(20)] + [{"tipo": f"T{i}", "valor": "v"} for i in range(30)]
    h = contas.hardware_do_emac(muitos)
    assert len(h["RAM"]) == contas.HARDWARE_MAX_VALORES and len(h) <= contas.HARDWARE_MAX_TIPOS
    assert len(contas.hardware_do_emac([{"tipo": "GPU", "valor": "x" * 500}])["GPU"][0]["valor"]) == contas.HARDWARE_MAX_TEXTO


def test_valor_generico_de_fabrica_e_marcado_com_a_regra_do_scanner():
    # "Default string" e serial zerado batem em PCs sem relação: aparecem, mas marcados para nunca contar como vínculo
    h = contas.hardware_do_emac([
        {"tipo": "MOTHERBOARD", "valor": "Gigabyte Technology Co., Ltd. B760M H DDR4 x.x(Serial: Default string, Tag: Default string)"},
        {"tipo": "MOTHERBOARD", "valor": "Micro-Star PRO B660M-A DDR4 (MS-7D43) 1.0(Serial: 07D4310_LC1C064826, Tag: Default string)"},
        {"tipo": "RAM", "valor": "A-DATA 16GB @ 2667MHz(Serial: 00000000, Part: X)"},
        {"tipo": "RAM", "valor": "A-DATA 16GB @ 2667MHz(Serial: 11FB0300, Part: 9876543210)"}])
    assert [x["generico"] for x in h["MOTHERBOARD"]] == [True, False]
    assert [x["generico"] for x in h["RAM"]] == [True, False]


def test_ficha_leva_o_hardware_mas_nunca_mac_nem_ip():
    f = contas.ler_conta(Pagina(_roteiro()), STEAM)
    assert [x["valor"] for x in f["emac"]["hardware"]["HDD"]] == ["H1"] and set(f["emac"]["hardware"]) == {"HDD"}   # UUID tem campo próprio
    assert isinstance(f["emac"]["system_uuid_generico"], bool)     # o "{UUID-1}" do exemplo é curto: a regra o vê como genérico
    assert contas.valor_generico("SYSTEM UUID", "{03FF0210-04E0-0508-2606-5A0700080009}") is False
    assert "192.0.2.10" not in json.dumps(f)


# ------------------------------------------------------------------ dados da conta para a análise (criação, horas, PC)
def test_conta_do_admin_le_criacao_horas_verificado_e_assinatura():
    d = {"membro_desde": "2026-09-02 16:35:15", "horas_steam": "1.234", "verificado": True, "assinatura": "Premium"}
    assert contas.conta_do_admin(d) == {"membro_desde": "2026-09-02 16:35:15", "horas_steam": "1.234", "verificado": True,
                                        "assinatura": "Premium"}
    vazio = contas.conta_do_admin({"membro_desde": "Ainda não coletado", "horas_steam": "N/A", "verificado": "sim"})
    assert vazio == {"membro_desde": "", "horas_steam": "", "verificado": False, "assinatura": "Não"}   # só True conta


def test_campos_da_conta_so_entram_os_da_lista_branca():
    campos = {"tempo de conta da steam": "2 meses", "registrado em": "02/09/2026 16:35", "horas jogadas de counter strike": "Não informado",
              "email": "x@y.com", "nome": "Fulano", "localização do último login": "Belo Horizonte", "endereço ip": "192.0.2.10"}
    assert contas.campos_da_conta(campos) == {"tempo_steam": "2 meses", "registrado_em": "02/09/2026 16:35", "horas_cs": "Não informado"}


def test_pcs_do_emac_sem_repetir_e_limitado():
    pc = {"cpu": "Intel i5-12400F", "gpu": "RTX 3060", "ram": "16 GB", "windows": "Windows 10 Pro", "nome": "DESKTOP-ABC", "data": "12/11/2026"}
    saida = contas.pcs_do_emac([pc, dict(pc), {"cpu": "", "gpu": "", "windows": "", "nome": ""}] + [{**pc, "nome": f"PC{i}"} for i in range(20)])
    assert saida[0] == pc and len(saida) == contas.PCS_MAX
    assert all(p["nome"] for p in saida)


def test_ficha_traz_pc_campos_da_conta_nome_steam_e_email_mas_nunca_ip_ou_local():
    emac = {"steam": STEAM, "gc_id": GC, "nick": "nick_exemplo", "nome": "Droga Bololo", "level": "6", "contas": [], "hwids": [], "ips": [],
            "pcs": [{"cpu": "Intel i5", "gpu": "RTX 3060", "ram": "16 GB", "windows": "Windows 10", "nome": "DESKTOP-1", "data": "x"}],
            "campos": {"tempo de conta da steam": "2 meses", "email": "segredo@exemplo.com", "localização do último login": "Cidade X"}}
    f = contas.ler_conta(Pagina(_roteiro(**{"/user/": {"emac": emac}})), STEAM)
    e = f["emac"]
    assert e["pcs"][0]["cpu"] == "Intel i5" and e["tempo_steam"] == "2 meses" and e["nome_steam"] == "Droga Bololo"
    texto = json.dumps(f, ensure_ascii=False)
    assert e["email"] == "segredo@exemplo.com" and "Cidade X" not in texto


def test_admin_da_ficha_traz_os_dados_da_conta_na_gc():
    adm = {"steam": STEAM, "steams": [STEAM], "alertas": [], "linha_ban": "", "membro_desde": "2026-09-02 16:35:15", "horas_steam": "50",
           "verificado": True, "assinatura": "Plus"}
    a = contas.ler_conta(Pagina(_roteiro(**{"/admins/membros/view/": {"admin": adm}})), STEAM)["admin"]
    assert (a["membro_desde"], a["horas_steam"], a["verificado"], a["assinatura"]) == ("2026-09-02 16:35:15", "50", True, "Plus")
    assert a["banido"] is False


def test_admin_sem_o_campo_de_steam_falha_fechado_mesmo_com_o_primeiro_link_batendo():
    """Sem o campo de dados (`steams` vazio ou ausente) o primeiro link da página não serve de reserva: pode ser de uma
    observação ou lista de outra conta. Falha `steam_nao_confere` e o staff cola o Steam64 (se a GC mudar esse campo, é isso
    que vai aparecer: ver LEIAME de tests/fixtures/gc_real)."""
    for adm in ({"steam": STEAM, "steams": [], "alertas": [], "linha_ban": ""},
                {"steam": STEAM, "alertas": [], "linha_ban": ""}):
        pg = Pagina(_roteiro(**{"/admins/membros/view/": {"admin": adm}}))
        f = contas.ler_conta(pg, STEAM)
        assert f["admin"] is None and f["erros"]["admin"] == "steam_nao_confere" and pg.abas == []
