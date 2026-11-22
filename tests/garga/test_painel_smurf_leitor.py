"""Painel de Smurf, fase 2: leitura das duas contas do par (sem navegador) e as rotas /api/par."""
import inspect
import json

import pytest

from modulos.garga.painel_smurf import coletor, leitor_par, servidor
from tests.garga.test_painel_smurf_servidor import ColetorFalso, _logar, _req, painel  # noqa: F401

A, B = "76561198635481448", "76561199375285263"


@pytest.fixture(autouse=True)
def _cache_limpo():
    leitor_par.limpar_cache()
    yield
    leitor_par.limpar_cache()


@pytest.mark.parametrize("corpo", [{"steam_a": A, "steam_b": A}, {"steam_a": A, "steam_b": "123"},
                                   {"steam_a": "https://evil.com", "steam_b": B}, {"id": "1; drop", "steam_a": A, "steam_b": B},
                                   {"id": -1, "steam_a": A, "steam_b": B}, {}])
def test_par_invalido(corpo):
    with pytest.raises(ValueError):
        leitor_par.validar_par(corpo)


def test_le_a_depois_b_e_usa_o_cache_no_segundo_clique():
    abertas, lidas = [], []

    def ler_conta(pagina, steam):
        lidas.append(steam)
        return {"steam64": steam, "emac": {"gc_id": "1"}, "perfil_publico": None, "admin": None,
                "erros": {"perfil_publico": "timeout"}}

    estado = leitor_par.EstadoPar(7, [A, B])
    leitor_par.ler_par(lambda: abertas.append(1) or "pagina", ler_conta, 7, [A, B], estado)
    foto = estado.foto()
    assert lidas == [A, B] and abertas == [1] and foto["estado"] == "pronto"
    lido_em = foto["contas"]["A"].pop("lido_em")
    assert len(lido_em) == 8 and lido_em.count(":") == 2
    assert foto["contas"]["A"] == {"steam": A, "emac": {"gc_id": "1"}, "perfil_publico": None, "admin": None,
                                   "falhas": ["perfil_publico"]}
    estado2 = leitor_par.EstadoPar(7, [A, B])
    leitor_par.ler_par(lambda: abertas.append(1), ler_conta, 7, [A, B], estado2)
    assert lidas == [A, B] and abertas == [1] and estado2.foto()["contas"]["B"]["steam"] == B   # sem abrir o navegador


def test_cancelar_para_entre_as_contas():
    estado = leitor_par.EstadoPar(1, [A, B])

    def ler_conta(pagina, steam):
        estado.cancelar.set()
        return {"steam64": steam}
    with pytest.raises(coletor.BuscaCancelada):
        leitor_par.ler_par(lambda: "p", ler_conta, 1, [A, B], estado)


class LeitorFalso:
    criados = []

    def __init__(self, pid, contas, estado, invisivel=True, reler=False):
        self.estado = estado
        LeitorFalso.criados.append((pid, *contas))

    def start(self):
        pass                      # fica "buscando": serve para testar o 409


@pytest.fixture
def painel_par(tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    LeitorFalso.criados = []
    p = servidor.PainelSmurf(porta=0, pasta=str(tmp_path), criar_coletor=ColetorFalso, criar_leitor=LeitorFalso)
    p.iniciar()
    yield p
    p.encerrar()


def test_rotas_do_par_exigem_sessao_validam_e_nao_rodam_duas(painel_par):
    p = painel_par
    corpo = {"id": 3, "steam_a": A, "steam_b": B}
    assert _req(p, "GET", "/api/par")[0].status == 401
    assert _req(p, "POST", "/api/par", corpo)[0].status == 401
    sessao = _logar(p)
    assert _req(p, "POST", "/api/par", {"steam_a": A, "steam_b": "x"}, cabecalhos=sessao)[0].status == 400
    assert _req(p, "POST", "/api/par", corpo, cabecalhos={**sessao, "Origin": "https://evil.com"})[0].status == 403
    assert _req(p, "POST", "/api/par", corpo, cabecalhos=sessao)[0].status == 202
    assert LeitorFalso.criados == [(3, A, B)]
    r, dados = _req(p, "GET", "/api/par", cabecalhos=sessao)
    assert r.status == 200 and json.loads(dados)["estado"] == "buscando"
    assert _req(p, "POST", "/api/par", corpo, cabecalhos=sessao)[0].status == 409             # um por vez
    assert _req(p, "POST", "/api/buscar", {"desde": "2026-09-18T00:00", "ate": "2026-09-19T00:00"},
                cabecalhos=sessao)[0].status == 409                                             # mesmo navegador


def test_leitor_nao_pune_nem_categoriza():
    fonte = inspect.getsource(leitor_par).lower()
    for proibido in ("enforcer", "aplicar_punic", "is_smurf", "/categor", ".click(", ".fill(", ".post("):
        assert proibido not in fonte, proibido


def _ler_conta_contando(lidas):
    def ler_conta(pagina, steam):
        lidas.append(steam)
        return {"steam64": steam, "emac": {}, "erros": {}}
    return ler_conta


def test_cache_vence_em_5_min_e_reler_ignora_o_cache(monkeypatch):
    agora = [1000.0]
    monkeypatch.setattr(leitor_par, "_relogio", lambda: agora[0])
    lidas = []
    ler = _ler_conta_contando(lidas)
    leitor_par.ler_par(lambda: "p", ler, 1, [A, B], leitor_par.EstadoPar())
    leitor_par.ler_par(lambda: "p", ler, 1, [A, B], leitor_par.EstadoPar())
    assert lidas == [A, B]                                         # dentro da validade: cache
    leitor_par.ler_par(lambda: "p", ler, 1, [A, B], leitor_par.EstadoPar(), reler=True)
    assert lidas == [A, B, A, B]                                   # Reler: lê de novo
    agora[0] += leitor_par.VALIDADE_CACHE_SEG + 1
    leitor_par.ler_par(lambda: "p", ler, 1, [A, B], leitor_par.EstadoPar())
    assert lidas == [A, B, A, B, A, B]                             # venceu: lê de novo


def test_cache_guarda_no_maximo_200_contas(monkeypatch):
    agora = [0.0]

    def relogio():
        agora[0] += 1
        return agora[0]
    monkeypatch.setattr(leitor_par, "_relogio", relogio)
    for i in range(leitor_par.MAX_CACHE + 5):
        leitor_par._guardar(str(i), {"steam": str(i)})
    assert len(leitor_par._cache) == leitor_par.MAX_CACHE and "0" not in leitor_par._cache


def test_cache_limpo_ao_abrir_o_painel_e_depois_de_punicao_ou_erro(painel_par):
    leitor_par._guardar(A, {"steam": A})
    painel_par.iniciar()
    assert not leitor_par._cache
    from modulos.garga import main as gmain
    for evento in ("_ev_fim_ban", "_ev_erro"):
        leitor_par._guardar(A, {"steam": A})
        fonte = inspect.getsource(getattr(gmain.GargaApp, evento))
        assert "_esquecer_contas_do_painel()" in fonte, evento
    gmain._esquecer_contas_do_painel()
    assert not leitor_par._cache


def test_reler_chega_ao_leitor(painel_par):
    criados = []

    class Leitor(LeitorFalso):
        def __init__(self, pid, contas, estado, invisivel=True, reler=False):
            criados.append(reler)
            self.estado = estado

        def start(self):
            self.estado.atualizar(estado="pronto")
    painel_par.criar_leitor = Leitor
    sessao = _logar(painel_par)
    _req(painel_par, "POST", "/api/par", {"steam_a": A, "steam_b": B, "reler": True}, cabecalhos=sessao)
    _req(painel_par, "POST", "/api/par", {"steam_a": A, "steam_b": B, "reler": "sim"}, cabecalhos=sessao)
    assert criados == [True, False]


def test_reler_so_uma_conta_le_so_essa_e_deixa_as_outras_no_cache():
    C = "76561198000000001"
    lidas = []
    ler = _ler_conta_contando(lidas)
    leitor_par.ler_par(lambda: "p", ler, None, [A, B, C], leitor_par.EstadoPar())
    assert lidas == [A, B, C]
    estado = leitor_par.EstadoPar()
    leitor_par.ler_par(lambda: "p", ler, None, [A, B, C], estado, reler=frozenset({"B"}))
    assert lidas == [A, B, C, B]                                   # só a B foi lida de novo
    assert sorted(estado.foto()["contas"]) == ["A", "B", "C"]      # as três aparecem na tela
    leitor_par.ler_par(lambda: "p", ler, None, [A, B, C], leitor_par.EstadoPar(), reler=True)
    assert lidas == [A, B, C, B, A, B, C]                          # reler: true continua lendo todas
    leitor_par.ler_par(lambda: "p", ler, None, [A, B, C], leitor_par.EstadoPar(), reler=frozenset())
    assert lidas == [A, B, C, B, A, B, C]                          # conjunto vazio não lê nada de novo


def test_pedido_reler_so_aceita_true_ou_letras_das_contas_lidas():
    assert leitor_par.pedido_reler({}, 3) is False
    assert leitor_par.pedido_reler({"reler": True}, 3) is True
    assert leitor_par.pedido_reler({"reler": "sim"}, 3) is False
    assert leitor_par.pedido_reler({"reler_contas": ["B", "C"]}, 3) == frozenset({"B", "C"})
    assert leitor_par.pedido_reler({"reler": True, "reler_contas": ["Z"]}, 3) is True   # true vale para todas
    for ruim in (["D"], [], "B", ["BB"], [1], ["a"], ["A"] * 7):
        with pytest.raises(ValueError):
            leitor_par.pedido_reler({"reler_contas": ruim}, 3)


def test_reler_contas_chega_ao_leitor_e_letra_invalida_da_400(painel_par):
    criados = []

    class Leitor(LeitorFalso):
        def __init__(self, pid, contas, estado, invisivel=True, reler=False):
            criados.append(reler)
            self.estado = estado

        def start(self):
            self.estado.atualizar(estado="pronto")
    painel_par.criar_leitor = Leitor
    sessao = _logar(painel_par)
    base = {"steam_a": A, "steam_b": B}
    assert _req(painel_par, "POST", "/api/par", {**base, "reler_contas": ["B"]}, cabecalhos=sessao)[0].status == 202
    assert _req(painel_par, "POST", "/api/par", {**base, "reler_contas": ["C"]}, cabecalhos=sessao)[0].status == 400   # só 2 contas
    assert _req(painel_par, "POST", "/api/par", {**base, "reler_contas": []}, cabecalhos=sessao)[0].status == 400
    assert criados == [frozenset({"B"})]                           # a inválida nem chegou a abrir leitura


def test_duas_requisicoes_ao_mesmo_tempo_so_uma_comeca(painel_par):
    import threading
    import time as _t
    comecos = []

    class Lento(LeitorFalso):
        def __init__(self, pid, contas, estado, invisivel=True, reler=False):
            _t.sleep(0.2)                 # alarga a janela entre "checar ocupado" e "trocar o estado"
            comecos.append(pid)
            self.estado = estado
    painel_par.criar_leitor = Lento
    sessao = _logar(painel_par)
    status = []
    ts = [threading.Thread(target=lambda i=i: status.append(
        _req(painel_par, "POST", "/api/par", {"id": i, "steam_a": A, "steam_b": B}, cabecalhos=sessao)[0].status))
        for i in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(status) == [202, 409] and len(comecos) == 1
    assert painel_par.estado_par.foto()["id"] == comecos[0]


# ------------------------------------------------------------------ Comparar contas (texto colado)
@pytest.mark.parametrize("texto, esperado", [
    (A, A), (f"https://ac.gcsys.ws/panel/user/{A}", A), ("2771747", "gc:2771747"),
    ("https://gamersclub.com.br/player/2771747", "gc:2771747"),
    ("https://gamersclub.com.br/admins/membros/view/2771747", "gc:2771747"),
])
def test_conta_da_entrada_aceita_steam_id_da_gc_e_urls(texto, esperado):
    assert leitor_par.conta_da_entrada(texto) == esperado


@pytest.mark.parametrize("texto", ["", "   ", "abc", None, 123, "x" * 301, "https://evil.com/"])
def test_conta_da_entrada_recusa_texto_sem_id(texto):
    with pytest.raises(ValueError):
        leitor_par.conta_da_entrada(texto)


def test_validar_par_com_entradas_e_mesma_conta():
    assert leitor_par.validar_par({"entrada_a": A, "entrada_b": "2771747"}) == (None, [A, "gc:2771747"])
    with pytest.raises(ValueError, match="repetida"):
        leitor_par.validar_par({"entrada_a": A, "entrada_b": f"https://ac.gcsys.ws/panel/user/{A}"})


def test_resolver_contas_troca_gc_por_steam_e_recusa_mesma_conta_ou_steam_invalido():
    estado = leitor_par.EstadoPar(None, [A, "gc:2771747"])
    assert estado.foto()["steam_a"] == A and estado.foto()["steam_b"] == ""
    pedidos = []
    assert leitor_par.resolver_contas(lambda: "p", lambda pg, gc: pedidos.append(gc) or B, [A, "gc:2771747"], estado) == [A, B]
    assert pedidos == ["2771747"] and (estado.foto()["steam_a"], estado.foto()["steam_b"]) == (A, B)
    with pytest.raises(leitor_par.ContaNaoAchada, match="mesma conta"):
        leitor_par.resolver_contas(lambda: "p", lambda pg, gc: A, [A, "gc:1234"], leitor_par.EstadoPar())
    with pytest.raises(leitor_par.ContaNaoAchada, match="Steam da conta 2"):
        leitor_par.resolver_contas(lambda: "p", lambda pg, gc: "123", [A, "gc:1234"], leitor_par.EstadoPar())

    def quebra(pg, gc):
        raise RuntimeError("texto da página que não pode vazar")
    with pytest.raises(leitor_par.ContaNaoAchada) as e:
        leitor_par.resolver_contas(lambda: "p", quebra, ["gc:1234", B], leitor_par.EstadoPar())
    assert "texto da página" not in str(e.value) and "conta 1" in str(e.value)


def test_rota_do_par_aceita_entradas_coladas(painel_par):
    sessao = _logar(painel_par)
    r = _req(painel_par, "POST", "/api/par", {"entrada_a": A, "entrada_b": "gamersclub.com.br/player/2771747"},
             cabecalhos=sessao)
    assert r[0].status == 202 and LeitorFalso.criados[-1] == (None, A, "gc:2771747")
    painel_par.estado_par.atualizar(estado="pronto")
    r, dados = _req(painel_par, "POST", "/api/par", {"entrada_a": "nada", "entrada_b": A}, cabecalhos=sessao)
    assert r.status == 400 and "Steam" in json.loads(dados)["erro"]
    assert _req(painel_par, "POST", "/api/cruzar", {"entrada_a": A, "entrada_b": B}, cabecalhos=sessao)[0].status == 400


def test_conferir_gc_recusa_ficha_de_outro_id_da_gc():
    estado = leitor_par.EstadoPar(None, [A, "gc:2771747"])
    estado.atualizar(contas={"A": {"emac": {"gc_id": "999"}}, "B": {"emac": {"gc_id": "2771747"}}})
    leitor_par.conferir_gc(estado, [A, "gc:2771747"], [A, B])                   # A veio por Steam: não confere GC
    estado.atualizar(contas={"A": {}, "B": {"emac": {"gc_id": "1234567"}}})
    leitor_par._guardar(B, {"steam": B})
    with pytest.raises(leitor_par.ContaNaoAchada, match="conta 2 não confere"):
        leitor_par.conferir_gc(estado, [A, "gc:2771747"], [A, B])
    assert B not in leitor_par._cache


def test_compara_ate_6_contas_em_ordem_e_recusa_7_ou_repetida():
    C = "76561198000000003"
    _, contas = leitor_par.validar_par({"entradas": [A, B, "2771747", C]})
    assert contas == [A, B, "gc:2771747", C]
    for ruim in ([A], [A, B, C, "1111", "2222", "3333", "4444"], [A, B, A], "texto"):
        with pytest.raises(ValueError):
            leitor_par.validar_par({"entradas": ruim})
    lidas = []
    estado = leitor_par.EstadoPar(None, [A, B, C])
    leitor_par.ler_par(lambda: "p", _ler_conta_contando(lidas), None, [A, B, C], estado)
    assert lidas == [A, B, C] and sorted(estado.foto()["contas"]) == ["A", "B", "C"]
    assert estado.foto()["steams"] == [A, B, C]


def test_conferir_gc_sem_id_no_emac_tambem_reprova():
    estado = leitor_par.EstadoPar(None, [A, "gc:2771747"])
    estado.atualizar(contas={"A": {}, "B": {"emac": None}})
    with pytest.raises(leitor_par.ContaNaoAchada, match="não confirmou"):
        leitor_par.conferir_gc(estado, [A, "gc:2771747"], [A, B])
