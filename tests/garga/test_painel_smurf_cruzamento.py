"""'As partidas se cruzam?': rota /api/cruzar e o passo a passo do leitor (sem navegador)."""
import inspect
import json

import pytest

from modulos.garga.painel_smurf import coletor, leitor_cruzamento, leitor_par, servidor
from tests.garga.test_painel_smurf_servidor import ColetorFalso, _logar, _req

A, B = "76561198635481448", "76561199375285263"


@pytest.fixture(autouse=True)
def _cache_limpo():
    leitor_par.limpar_cache()
    leitor_par._gc_lidos.clear()
    yield
    leitor_par.limpar_cache()
    leitor_par._gc_lidos.clear()


class CruzamentoFalso:
    criados = []

    def __init__(self, steams, gcs, meses, estado, invisivel=True):
        CruzamentoFalso.criados.append((*steams, *gcs, meses))

    def start(self):
        pass


@pytest.fixture
def painel(tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    CruzamentoFalso.criados = []
    p = servidor.PainelSmurf(porta=0, pasta=str(tmp_path), criar_coletor=ColetorFalso)
    p.criar_cruzamento = CruzamentoFalso
    p.iniciar()
    yield p
    p.encerrar()


def _abrir_par(gc_a="111", gc_b="222"):
    leitor_par._guardar(A, {"steam": A, "emac": {"gc_id": gc_a}})
    leitor_par._guardar(B, {"steam": B, "emac": {"gc_id": gc_b}})


def test_cruzar_exige_o_par_aberto_valida_e_usa_os_ids_da_gc_lidos(painel):
    sessao = _logar(painel)
    corpo = {"steam_a": A, "steam_b": B, "meses": 3}
    r, dados = _req(painel, "POST", "/api/cruzar", corpo, cabecalhos=sessao)
    assert r.status == 400 and "Abra as contas" in json.loads(dados)["erro"]           # sem ficha no cache
    _abrir_par(gc_b="22a")
    assert _req(painel, "POST", "/api/cruzar", corpo, cabecalhos=sessao)[0].status == 400      # GC não numérico
    _abrir_par()
    for meses in (0, 7, "3", True):
        assert _req(painel, "POST", "/api/cruzar", {**corpo, "meses": meses}, cabecalhos=sessao)[0].status == 400
    assert _req(painel, "POST", "/api/cruzar", corpo)[0].status == 401
    assert _req(painel, "POST", "/api/cruzar", corpo, cabecalhos={**sessao, "Origin": "https://evil.com"})[0].status == 403
    assert _req(painel, "POST", "/api/cruzar", corpo, cabecalhos=sessao)[0].status == 202
    assert CruzamentoFalso.criados == [(A, B, "111", "222", 3)]
    r, dados = _req(painel, "GET", "/api/cruzar", cabecalhos=sessao)
    assert json.loads(dados)["estado"] == "buscando"
    assert _req(painel, "POST", "/api/par", {"steam_a": A, "steam_b": B}, cabecalhos=sessao)[0].status == 409
    assert _req(painel, "GET", "/api/cruzar")[0].status == 401


def test_le_a_depois_b_e_guarda_o_resultado_do_cruzamento():
    lidas = []

    def ler_partidas(pagina, gc, meses):
        lidas.append((gc, meses))
        return [{"id": gc}]
    estado = leitor_cruzamento.EstadoCruzamento()
    leitor_cruzamento.cruzar_contas("p", ler_partidas, lambda pa, pb: {"total_a": len(pa), "outra": pb}, ["1", "2"], 3,
                                    estado)
    assert lidas == [("1", 3), ("2", 3)]
    r = estado.foto()["resultado"]
    assert estado.foto()["estado"] == "pronto" and r["total_a"] == 1 and r["outra"] == [{"id": "2"}]
    assert r["partidas_a"] == [{"id": "1"}] and r["partidas_b"] == [{"id": "2"}] and r["contas"] == ["A", "B"]


def test_tres_contas_cruza_todos_os_pares_lendo_cada_uma_uma_vez():
    lidas = []

    def ler_partidas(pagina, gc, meses):
        lidas.append(gc)
        return [gc]
    estado = leitor_cruzamento.EstadoCruzamento()
    leitor_cruzamento.cruzar_contas("p", ler_partidas, lambda pa, pb: {"x": pa + pb}, ["1", "2", "3"], 3, estado)
    r = estado.foto()["resultado"]
    assert lidas == ["1", "2", "3"] and r["contas"] == ["A", "B", "C"]
    assert [(p["a"], p["b"], p["x"]) for p in r["pares"]] == [("A", "B", ["1", "2"]), ("A", "C", ["1", "3"]),
                                                              ("B", "C", ["2", "3"])]
    assert "partidas_a" not in r


def test_cancelar_entre_as_contas():
    estado = leitor_cruzamento.EstadoCruzamento()

    def ler_partidas(pagina, gc, meses):
        estado.cancelar.set()
        return []
    with pytest.raises(coletor.BuscaCancelada):
        leitor_cruzamento.cruzar_contas("p", ler_partidas, lambda a, b: {}, ["1", "2"], 3, estado)


def test_leitor_do_cruzamento_nao_pune_nem_clica():
    fonte = inspect.getsource(leitor_cruzamento).lower()
    for proibido in ("enforcer", "aplicar_punic", ".click(", ".fill(", ".post(", "is_smurf"):
        assert proibido not in fonte, proibido


# ------------------------------------------------------------------ contas abertas na tela e "Abra as contas antes"
def _ler(fichas):
    """Abre o par como o LeitorPar: `fichas` é {steam: ficha de contas.ler_conta}."""
    estado = leitor_par.EstadoPar(1, list(fichas))
    leitor_par.ler_par(lambda: "pagina", lambda p, s: fichas[s], 1, list(fichas), estado, reler=True)
    return estado


def _ficha(gc, **o):
    return {"emac": {"gc_id": gc}, "perfil_publico": {}, "admin": {}, "erros": {}, **o}


def test_ficha_aberta_ha_mais_de_5_min_ainda_verifica_as_partidas(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(leitor_par, "_relogio", lambda: t[0])
    _ler({A: _ficha("111"), B: _ficha("222")})
    t[0] += leitor_par.VALIDADE_CACHE_SEG + 1
    assert leitor_cruzamento.ids_da_gc([A, B]) == ["111", "222"]


def test_login_caido_so_no_admin_nao_perde_o_id_que_o_emac_mostrou_nem_vai_para_o_cache():
    _ler({A: _ficha("111"), B: _ficha("222", admin=None, erros={"admin": "login"})})
    with leitor_par._trava_cache:
        assert leitor_par._do_cache(B) is None               # item 15: continua fora do cache
    assert leitor_cruzamento.ids_da_gc([A, B]) == ["111", "222"]


def test_reabrir_o_painel_pelo_menu_nao_derruba_as_abas_abertas():
    _ler({A: _ficha("111"), B: _ficha("222")})
    leitor_par.limpar_cache()                                 # o menu do app limpa as fichas (relê), as abas continuam
    assert leitor_cruzamento.ids_da_gc([A, B]) == ["111", "222"]


@pytest.mark.parametrize("ficha, motivo", [
    (_ficha(""), "não mostra o ID da GC"),
    ({"emac": None, "perfil_publico": None, "admin": None, "erros": {"emac": "login"}}, "não foi lido"),
])
def test_sem_o_id_diz_qual_conta_e_por_que_e_nao_usa_o_id_velho(ficha, motivo):
    _ler({A: _ficha("111"), B: _ficha("222")})
    _ler({A: _ficha("111"), B: ficha})                        # relida: vale a última leitura, nunca o ID antigo
    with pytest.raises(ValueError) as e:
        leitor_cruzamento.ids_da_gc([A, B])
    assert "conta B" in str(e.value) and motivo in str(e.value) and "conta A" not in str(e.value)


def test_conta_que_nao_confere_com_o_id_digitado_nao_fica_anotada():
    estado = _ler({A: _ficha("111"), B: _ficha("222")})
    with pytest.raises(leitor_par.ContaNaoAchada):
        leitor_par.conferir_gc(estado, [A, "gc:999"], [A, B])
    with pytest.raises(ValueError, match="conta B"):
        leitor_cruzamento.ids_da_gc([A, B])


def test_id_da_gc_vindo_da_pagina_e_ignorado(painel):
    sessao = _logar(painel)
    corpo = {"steam_a": A, "steam_b": B, "meses": 3, "gcs": ["111", "222"], "gc_a": "111", "gc_b": "222"}
    assert _req(painel, "POST", "/api/cruzar", corpo, cabecalhos=sessao)[0].status == 400
    assert CruzamentoFalso.criados == []
