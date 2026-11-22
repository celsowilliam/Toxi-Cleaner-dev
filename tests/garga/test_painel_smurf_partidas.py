"""Painel de Smurf: partidas de lobby de uma conta e o cruzamento das linhas do tempo de duas contas.

Fixtures anônimas montadas aqui. Cada item cru leva campos de terceiros (nicks, level, rating) de propósito: nenhum deles
pode aparecer no retorno.
"""
import json
from datetime import datetime

import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import partidas

GC = "111111"
BASE = f"{core.GC_LINK_PUBLICO}/admins/players/lobby-results/{GC}"
HOJE = datetime(2026, 11, 10, 12, 0)
PRIMEIRO = f"{BASE}/2026-11"       # o 1º pedido é sempre o mês atual explícito: sem mês a GC responde 404


def _item(pid, inicio, fim, a="13", b="7", status="Finalizada"):
    """Item cru como a GC devolve: inicio 'DD/MM/AAAA HH:MM', fim 'AAAA-MM-DD HH:MM:SS'."""
    return {"idlobby_game": str(pid), "created_at": inicio, "created_atp": fim, "score_a": a, "score_b": b,
            "map_name": "de_exemplo", "status": status, "game_type": "Competitivo",
            "admin_a": "NICK-TERCEIRO-A", "admin_b": "NICK-TERCEIRO-B", "room_a_name": "Time NICK-TERCEIRO-A",
            "level_initial": "6", "rating_final": "1358", "admin_id_a": "999001", "admin_id_b": "999002",
            "admin_avatar_a": "https://exemplo.invalid/a.jpg"}


def _resp(lista, meses=()):
    """`meses` como dict {mês: qtd} leva o 'qtd' do filters; como lista, o filters vem sem 'qtd'."""
    if isinstance(meses, dict):
        filtros = [{"qtd": q, "dateValue": m} for m, q in meses.items()]
    else:
        filtros = [{"dateValue": m} for m in meses]
    return {"success": True, "message": None, "filters": filtros, "lista": lista}


class Resposta:
    def __init__(self, corpo, status=200, url=None):
        self.corpo, self.status, self.url = corpo, status, url

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        if isinstance(self.corpo, Exception):
            raise self.corpo
        return self.corpo


class Requisicoes:
    """Só tem GET: qualquer outro método (POST, fetch) quebra o teste."""

    def __init__(self, rotas):
        self.rotas, self.pedidos = rotas, []

    def get(self, url, **k):
        self.pedidos.append(url)
        r = self.rotas[url]
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, Resposta) else Resposta(r, url=url)


class Pagina:
    def __init__(self, rotas):
        self.requisicoes = Requisicoes(rotas)
        self.context = type("Ctx", (), {"request": self.requisicoes})()


def _pagina_tres_meses():
    nov = _item(300, "05/11/2026 20:10", "2026-11-05 20:48:10")
    out1 = _item(200, "15/10/2026 17:59", "2026-10-15 18:46:06")
    out2 = _item(201, "03/10/2026 22:29", "2026-10-03 23:06:13", a="8", b="13")
    set1 = _item(100, "22/09/2026 20:32", "2026-09-22 21:07:38")
    jul = _item(50, "01/07/2026 10:00", "2026-07-01 10:40:00")
    return Pagina({
        PRIMEIRO: _resp([nov], {"2026-11": "1", "2026-10": "2", "2026-09": "1", "2026-07": "1"}),
        f"{BASE}/2026-10": _resp([out1, out2]),
        f"{BASE}/2026-09": _resp([set1]),
        f"{BASE}/2026-07": _resp([jul]),
    })


# ------------------------------------------------------------------ ler_partidas
def test_pede_so_os_meses_da_janela_e_so_por_get():
    pg = _pagina_tres_meses()
    partidas.ler_partidas(pg, GC, meses=3, hoje=HOJE)
    assert pg.requisicoes.pedidos == [PRIMEIRO, f"{BASE}/2026-10", f"{BASE}/2026-09"]   # julho ficou de fora; o mês atual vai uma vez só
    assert BASE not in pg.requisicoes.pedidos                                           # nunca a rota sem mês (404)


def test_devolve_so_o_necessario_e_nada_de_terceiros():
    lista = partidas.ler_partidas(_pagina_tres_meses(), GC, meses=3, hoje=HOJE)
    assert [p["id"] for p in lista] == ["100", "201", "200", "300"]            # do início mais antigo ao mais novo, sem repetir
    for p in lista:
        assert set(p) == {"id", "inicio", "fim", "mapa", "placar", "status"}
    texto = json.dumps(lista)
    for terceiro in ("NICK-TERCEIRO", "1358", "999001", "exemplo.invalid"):
        assert terceiro not in texto
    assert lista[2] == {"id": "200", "inicio": "2026-10-15T17:59:00", "fim": "2026-10-15T18:46:06",
                        "mapa": "de_exemplo", "placar": "13x7", "status": "Finalizada"}


def test_janela_atravessa_a_virada_do_ano():
    pg = Pagina({f"{BASE}/2026-01": _resp([], ["2026-01", "2025-12", "2025-11", "2025-10"]),
                 f"{BASE}/2025-12": _resp([]), f"{BASE}/2025-11": _resp([])})
    partidas.ler_partidas(pg, GC, meses=3, hoje=datetime(2026, 1, 15))
    assert pg.requisicoes.pedidos == [f"{BASE}/2026-01", f"{BASE}/2025-12", f"{BASE}/2025-11"]


def test_um_mes_so_nao_pede_os_anteriores():
    pg = _pagina_tres_meses()
    partidas.ler_partidas(pg, GC, meses=1, hoje=HOJE)
    assert pg.requisicoes.pedidos == [PRIMEIRO]


def test_fim_ausente_ou_invalido_vira_none():
    itens = [_item(1, "01/11/2026 10:00", None), _item(2, "01/11/2026 11:00", ""), _item(3, "01/11/2026 12:00", "ontem"),
             _item(4, "01/11/2026 13:00", "2026-11-01 12:30:00")]       # fim antes do início não existe
    lista = partidas.ler_partidas(Pagina({PRIMEIRO: _resp(itens)}), GC, hoje=HOJE)
    assert [p["fim"] for p in lista] == [None, None, None, None]


def test_placar_estranho_fica_vazio():
    lista = partidas.ler_partidas(Pagina({PRIMEIRO: _resp([_item(1, "01/11/2026 10:00", "2026-11-01 10:40:00", a="x", b=None)])}), GC, hoje=HOJE)
    assert lista[0]["placar"] == ""


@pytest.mark.parametrize("gc", ["", "12a", "1/../2", "111111?x=1", None])
def test_gc_so_digitos_e_nada_e_pedido(gc):
    pg = _pagina_tres_meses()
    with pytest.raises(ValueError):
        partidas.ler_partidas(pg, gc, hoje=HOJE)
    assert pg.requisicoes.pedidos == []


@pytest.mark.parametrize("meses", [0, 25, "3", None, 2.5])
def test_meses_fora_do_limite(meses):
    with pytest.raises(ValueError):
        partidas.ler_partidas(_pagina_tres_meses(), GC, meses=meses, hoje=HOJE)


@pytest.mark.parametrize("rota,esperado", [
    (Resposta({}, status=403, url=PRIMEIRO), "login"),
    (Resposta({}, status=500, url=PRIMEIRO), "http_500"),
    (Resposta(ValueError("html"), url=PRIMEIRO), "resposta_invalida"),
    (Resposta({"success": False, "lista": [], "filters": []}, url=PRIMEIRO), "resposta_invalida"),
    (Resposta([1, 2], url=PRIMEIRO), "resposta_invalida"),
    (Resposta({"success": True, "lista": [], "filters": "x"}, url=PRIMEIRO), "formato"),
    (Resposta({"success": True, "lista": "x", "filters": []}, url=PRIMEIRO), "formato"),
    (Resposta({"success": True, "lista": [{"created_at": "01/11/2026 10:00"}], "filters": []}, url=PRIMEIRO), "formato"),
    (Resposta({"success": True, "lista": [_item("1x", "01/11/2026 10:00", None)], "filters": []}, url=PRIMEIRO), "formato"),
    (Resposta({"success": True, "lista": [_item(1, "ontem", None)], "filters": []}, url=PRIMEIRO), "formato"),
    (Resposta({"success": True, "lista": ["texto"], "filters": []}, url=PRIMEIRO), "formato"),
    (Resposta(_resp([]), url="https://gamersclub.com.br/login"), "redirecionado"),
    (Resposta(_resp([]), url=f"{core.GC_LINK_PUBLICO}/admins/players/lobby-results/1111119"), "redirecionado"),   # outro jogador
])
def test_resposta_fora_do_formato_vira_erro_curto(rota, esperado):
    with pytest.raises(partidas.Falha) as e:
        partidas.ler_partidas(Pagina({PRIMEIRO: rota}), GC, hoje=HOJE)
    assert str(e.value) == esperado


def test_mes_estranho_no_filters_e_recusado_sem_pedir_nada_alem():
    pg = Pagina({PRIMEIRO: _resp([], ["../admin", "2026-10"])})
    with pytest.raises(partidas.Falha, match="formato"):
        partidas.ler_partidas(pg, GC, hoje=HOJE)
    assert pg.requisicoes.pedidos == [PRIMEIRO]


def test_falha_em_um_mes_nao_devolve_lista_parcial():
    pg = _pagina_tres_meses()
    pg.requisicoes.rotas[f"{BASE}/2026-10"] = Resposta({}, status=500, url=f"{BASE}/2026-10")
    with pytest.raises(partidas.Falha, match="http_500"):
        partidas.ler_partidas(pg, GC, hoje=HOJE)


def test_navegador_fechado_sobe_e_outro_erro_de_rede_vira_falha():
    with pytest.raises(core.NavegadorFechado):
        partidas.ler_partidas(Pagina({PRIMEIRO: RuntimeError("Target page, context or browser has been closed")}), GC, hoje=HOJE)
    with pytest.raises(partidas.Falha, match="sem_resposta"):
        partidas.ler_partidas(Pagina({PRIMEIRO: TimeoutError("lento")}), GC, hoje=HOJE)


# ------------------------------------------------------------------ lista cortada: o 'qtd' do filters confere
def _pagina_com_qtd(qtd_atual, qtd_out, lista_out=2):
    nov = _item(300, "05/11/2026 20:10", "2026-11-05 20:48:10")
    itens = [_item(200 + i, f"{10 + i}/10/2026 17:59", f"2026-10-{10 + i} 18:46:06") for i in range(lista_out)]
    return Pagina({PRIMEIRO: _resp([nov], {"2026-11": qtd_atual, "2026-10": qtd_out}),
                   f"{BASE}/2026-10": _resp(itens)})


def test_qtd_igual_a_lista_e_ok():
    assert len(partidas.ler_partidas(_pagina_com_qtd("1", "2"), GC, hoje=HOJE)) == 3


def test_qtd_do_mes_maior_que_a_lista_e_lista_incompleta():
    with pytest.raises(partidas.Falha) as e:
        partidas.ler_partidas(_pagina_com_qtd("1", "3"), GC, hoje=HOJE)          # a GC diz 3, vieram 2
    assert str(e.value) == "lista_incompleta"


def test_mes_atual_cortado_tambem_e_lista_incompleta():
    with pytest.raises(partidas.Falha, match="lista_incompleta"):
        partidas.ler_partidas(_pagina_com_qtd("5", "2"), GC, hoje=HOJE)


def test_qtd_ausente_nao_confere():
    pg = Pagina({PRIMEIRO: _resp([], ["2026-11", "2026-10"]), f"{BASE}/2026-10": _resp([_item(200, "10/10/2026 17:59", None)])})
    assert [p["id"] for p in partidas.ler_partidas(pg, GC, hoje=HOJE)] == ["200"]


@pytest.mark.parametrize("qtd,vira_erro", [("2", False), (2, False), (" 2 ", False), ("3", True), (3, True),
                                           ("abc", False), (None, False), ("", False), ("-1", False), (2.5, False)])
def test_qtd_aceita_inteiro_ou_texto_de_digitos_e_ilegivel_nao_confere(qtd, vira_erro):
    pg = _pagina_com_qtd("1", qtd)
    if vira_erro:
        with pytest.raises(partidas.Falha, match="lista_incompleta"):
            partidas.ler_partidas(pg, GC, hoje=HOJE)
    else:
        assert len(partidas.ler_partidas(pg, GC, hoje=HOJE)) == 3


def test_lista_maior_que_o_qtd_nao_e_erro():
    assert len(partidas.ler_partidas(_pagina_com_qtd("1", "1", lista_out=2), GC, hoje=HOJE)) == 3


def test_so_os_meses_da_janela_sao_conferidos():
    pg = _pagina_tres_meses()
    pg.requisicoes.rotas[PRIMEIRO] = _resp([_item(300, "05/11/2026 20:10", "2026-11-05 20:48:10")],
                                           {"2026-11": "1", "2026-10": "2", "2026-09": "1", "2026-07": "99"})
    assert len(partidas.ler_partidas(pg, GC, hoje=HOJE)) == 4        # julho (qtd 99) está fora da janela: nem pedido nem conferido


# ------------------------------------------------------------------ em_partida
AO_VIVO = f"{core.GC_LINK_PUBLICO}/admins/players/lobby-live-match/{GC}"


@pytest.mark.parametrize("corpo,esperado", [
    ({"success": True, "message": None, "data": []}, False),
    ({"success": True, "data": [{"qualquer": "coisa"}]}, True),
    ({"success": False, "data": []}, None),
    ({"success": True}, None),
    ({"success": True, "data": {"a": 1}}, None),
    ({"success": True, "data": None}, None),
    ({"success": "true", "data": []}, None),
    ([], None),
])
def test_em_partida_so_afirma_com_prova(corpo, esperado):
    assert partidas.em_partida(Pagina({AO_VIVO: Resposta(corpo, url=AO_VIVO)}), GC) is esperado


@pytest.mark.parametrize("rota", [Resposta({"success": True, "data": []}, status=500, url=AO_VIVO),
                                  Resposta({"success": True, "data": []}, url="https://gamersclub.com.br/login"),
                                  Resposta(ValueError("html"), url=AO_VIVO), TimeoutError("lento")])
def test_em_partida_com_erro_e_none(rota):
    assert partidas.em_partida(Pagina({AO_VIVO: rota}), GC) is None


def test_em_partida_gc_invalido_nao_pede_nada():
    pg = Pagina({})
    assert partidas.em_partida(pg, "1/../2") is None and pg.requisicoes.pedidos == []


def test_em_partida_navegador_fechado_sobe():
    with pytest.raises(core.NavegadorFechado):
        partidas.em_partida(Pagina({AO_VIVO: RuntimeError("browser has been closed")}), GC)


# ------------------------------------------------------------------ cruzar
def _p(pid, inicio, fim):
    """Partida já no formato de ler_partidas (só o que o cruzamento usa)."""
    return {"id": str(pid), "inicio": f"2026-10-15T{inicio}:00", "fim": f"2026-10-15T{fim}:00" if fim else None}


def test_sobreposicao_simples_com_minutos_juntos():
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "10:30", "11:10")])
    assert r["sobrepostas"] == [{"a": "1", "b": "2", "minutos_juntos": 10.0}]
    assert r["sequencias"] == [] and r["mesma_partida"] == [] and r["sem_fim"] == []
    assert (r["total_a"], r["total_b"]) == (1, 1)


def test_encostadas_nao_se_sobrepoem_e_viram_sequencia_de_intervalo_zero():
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "10:40", "11:20")])
    assert r["sobrepostas"] == []
    assert r["sequencias"] == [{"de": "A", "fim": "2026-10-15T10:40:00", "inicio_seguinte": "2026-10-15T10:40:00",
                                "intervalo_min": 0.0, "a": "1", "b": "2"}]


def test_margem_de_um_minuto_nao_conta_como_sobreposicao():
    # B começa 1 min antes de A acabar: dentro da margem do minuto do início, não prova que jogaram juntos
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "10:39", "11:20")])
    assert r["sobrepostas"] == []
    assert r["sequencias"][0]["intervalo_min"] == 0.0           # o intervalo negativo da margem é 0
    # passando da margem (2 min juntos) já é sobreposição
    assert len(partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "10:38", "11:20")])["sobrepostas"]) == 1


def test_margem_e_configuravel():
    a, b = [_p(1, "10:00", "10:40")], [_p(2, "10:35", "11:20")]
    assert len(partidas.cruzar(a, b, margem_min=1)["sobrepostas"]) == 1      # 5 min juntos
    assert partidas.cruzar(a, b, margem_min=5)["sobrepostas"] == []          # exatamente 5 não passa
    assert partidas.cruzar(a, b, margem_min=4)["sobrepostas"] != []


def test_sequencia_de_a_para_b_e_de_b_para_a():
    r = partidas.cruzar([_p(1, "10:00", "10:40"), _p(3, "13:00", "13:30")],
                        [_p(2, "10:45", "11:25"), _p(4, "12:00", "12:55")])
    assert [(s["de"], s["a"], s["b"], s["intervalo_min"]) for s in r["sequencias"]] == [
        ("A", "1", "2", 5.0), ("B", "3", "4", 5.0)]   # a = partida da conta A, b = da conta B


def test_janela_da_sequencia_inclui_o_limite_e_exclui_o_resto():
    a = [_p(1, "10:00", "10:40")]
    assert len(partidas.cruzar(a, [_p(2, "10:50", "11:30")])["sequencias"]) == 1          # 10 min: no limite
    assert partidas.cruzar(a, [_p(2, "10:51", "11:30")])["sequencias"] == []              # 11 min: fora
    assert len(partidas.cruzar(a, [_p(2, "10:51", "11:30")], janela_seq_min=15)["sequencias"]) == 1


def test_sequencia_pega_so_a_proxima_partida_da_outra_conta():
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "10:45", "11:00"), _p(3, "11:02", "11:30")])
    assert [(s["de"], s["a"], s["b"]) for s in r["sequencias"]] == [("A", "1", "2")]      # a 3 não é "a seguinte" da 1


def test_mesma_partida_nas_duas_contas_fica_a_parte():
    r = partidas.cruzar([_p(7, "10:00", "10:40"), _p(1, "12:00", "12:40")], [_p(7, "10:00", "10:40"), _p(2, "12:20", "13:00")])
    assert r["mesma_partida"] == ["7"]
    assert [(s["a"], s["b"]) for s in r["sobrepostas"]] == [("1", "2")]        # a 7 não vira "sobreposta" de si mesma
    assert all("7" not in (s["a"], s["b"]) for s in r["sobrepostas"] + r["sequencias"])


def test_partida_sem_fim_nao_entra_na_conta_e_vai_para_sem_fim():
    r = partidas.cruzar([_p(1, "10:00", None)], [_p(2, "10:10", "10:50"), _p(3, "11:00", "11:30")])
    assert r["sobrepostas"] == [] and r["sequencias"] == []
    assert r["sem_fim"] == [{"conta": "A", "id": "1", "inicio": "2026-10-15T10:00:00"}]
    assert (r["total_a"], r["total_b"]) == (1, 2)


def test_contas_sem_partidas_ou_uma_delas_vazia():
    r = partidas.cruzar([], [])
    assert r == {"sobrepostas": [], "sequencias": [], "mesma_partida": [], "sem_fim": [], "total_a": 0, "total_b": 0,
                 "periodo": {"de": None, "ate": None}}
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [])
    assert r["total_a"] == 1 and r["total_b"] == 0 and r["sobrepostas"] == []


def test_periodo_vai_do_primeiro_inicio_ao_ultimo_fim():
    r = partidas.cruzar([_p(1, "10:00", "10:40")], [_p(2, "09:15", "09:50"), _p(3, "14:00", None)])
    assert r["periodo"] == {"de": "2026-10-15T09:15:00", "ate": "2026-10-15T14:00:00"}


def test_cruzar_nao_altera_as_listas_de_entrada():
    a, b = [_p(1, "10:00", "10:40")], [_p(2, "10:30", "11:10")]
    antes = json.dumps([a, b])
    partidas.cruzar(a, b)
    assert json.dumps([a, b]) == antes


@pytest.mark.parametrize("ruim", [{"id": "1"}, {"id": "1", "inicio": "ontem", "fim": None},
                                  {"id": "1", "inicio": "2026-10-15T10:00:00", "fim": "x"}, "texto", None])
def test_partida_mal_formada_e_recusada(ruim):
    with pytest.raises(ValueError):
        partidas.cruzar([ruim], [])


def test_do_json_cru_ao_cruzamento():
    """A saída de ler_partidas entra direto em cruzar: A joga 20:00-20:40 e B começa 5 min depois."""
    a = partidas.ler_partidas(Pagina({PRIMEIRO: _resp([_item(1, "05/11/2026 20:00", "2026-11-05 20:40:30")])}), GC, hoje=HOJE)
    base_b = f"{core.GC_LINK_PUBLICO}/admins/players/lobby-results/222222/2026-11"
    b = partidas.ler_partidas(Pagina({base_b: _resp([_item(2, "05/11/2026 20:46", "2026-11-05 21:20:00")])}), "222222", hoje=HOJE)
    r = partidas.cruzar(a, b)
    assert r["sobrepostas"] == [] and [(s["de"], s["intervalo_min"]) for s in r["sequencias"]] == [("A", 5.5)]


def test_regras_do_texto_do_painel_batem_com_as_do_servidor():
    """O painel explica "até 10 min" e "1 min" no sinal 'Jogam juntos?': esses números vêm de cruzamento.js e têm de ser
    os mesmos da regra que o servidor aplica (partidas.cruzar)."""
    import inspect
    import re
    from pathlib import Path
    from modulos.garga.painel_smurf import partidas
    padrao = inspect.signature(partidas.cruzar).parameters
    fonte = Path("web/painel-smurf/src/cruzamento.js").read_text(encoding="utf-8")
    achado = re.search(r"REGRA_CRUZAMENTO\s*=\s*\{\s*janelaTrocaMin:\s*(\d+),\s*margemMin:\s*(\d+)\s*\}", fonte)
    assert achado, "REGRA_CRUZAMENTO sumiu de cruzamento.js"
    assert int(achado[1]) == padrao["janela_seq_min"].default
    assert int(achado[2]) == padrao["margem_min"].default
