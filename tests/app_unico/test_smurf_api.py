"""Sinais da faixa 'Jogo' do Smurf único (funções puras, partidas reais anonimizadas). As rotas ficam em test_smurf_rotas.py.

As partidas vêm das amostras reais anonimizadas (`tests/fixtures/gc_real/admin_lobby_results_*.json`), lidas pelo
`partidas.ler_partidas` de verdade. Nenhum navegador, rede ou login: coletor, leitor e cruzamento são trocados por falsos.
"""
import json
import os
import re
from datetime import datetime, timedelta

import pytest

from app_unico.secoes.smurf import sinais_jogo
from modulos.garga.painel_smurf import leitor_par, partidas

REAL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures", "gc_real"))
pytestmark = pytest.mark.skipif(not os.path.isdir(REAL), reason="amostras reais anonimizadas ausentes")
GC = "9000000"
HOJE = datetime(2026, 11, 26)          # dia da captura das amostras (datas já deslocadas)
STEAM_A, STEAM_B, STEAM_C = "76561198000000001", "76561198000000002", "76561198000000003"


# ------------------------------------------------------------------ partidas reais
class _Resposta:
    def __init__(self, url, corpo, status=200):
        self.url, self.status, self._corpo = url, status, corpo

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        return self._corpo


class _PaginaLobby:
    def __init__(self, por_mes):
        self.por_mes, self.context, self.request = por_mes, self, self

    def get(self, url, timeout=None):
        m = re.search(r"/lobby-results/(\d+)(?:/(\d{4}-\d{2}))?$", url)
        if not m or m.group(2) is None:
            return _Resposta(url, None, 404)
        return _Resposta(url, self.por_mes.get(m.group(2)) or {"success": True, "message": None, "filters": [], "lista": []})


def _json(nome):
    with open(os.path.join(REAL, nome), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def reais():
    por_mes = dict(_json("admin_lobby_results_3_meses.json"))
    por_mes["2026-11"] = _json("admin_lobby_results_mes_vazio.json")
    lista = partidas.ler_partidas(_PaginaLobby(por_mes), GC, meses=14, hoje=HOJE)
    assert len(lista) >= 21
    return lista


def _copia(lista, id_prefixo="9", deslocar_min=0):
    """Outra conta: mesmos horários (ou deslocados), IDs de partida diferentes."""
    saida = []
    for p in lista:
        ini = datetime.fromisoformat(p["inicio"]) + timedelta(minutes=deslocar_min)
        fim = datetime.fromisoformat(p["fim"]) + timedelta(minutes=deslocar_min) if p["fim"] else None
        saida.append({**p, "id": id_prefixo + p["id"], "inicio": ini.strftime("%Y-%m-%dT%H:%M:%S"),
                      "fim": fim.strftime("%Y-%m-%dT%H:%M:%S") if fim else None})
    return saida


def _na_janela(lista, meses=4):
    corte = sinais_jogo._menos_meses(HOJE, meses)
    return [p for p in lista if datetime.fromisoformat(p["inicio"]) >= corte]


def _sinal(faixa, sid):
    return next(s for s in faixa["sinais"] if s["id"] == sid)


# ------------------------------------------------------------------ jogaram juntos nos últimos 4 meses
def test_jogaram_juntos_quando_o_mesmo_id_aparece_nas_duas_contas(reais):
    a = _na_janela(reais)
    b = [a[0], a[3]] + _copia(a[5:8], "7", 600)
    s = sinais_jogo.jogaram_juntos(a, b, HOJE)
    assert s["estado"] == "sim" and s["partidas"] == sorted({a[0]["id"], a[3]["id"]}) and s["total"] == 2 and s["meses"] == 4


def test_nunca_jogaram_juntos_com_as_duas_contas_lidas(reais):
    a = _na_janela(reais)
    b = _copia(a, "7", 600)                              # outra conta, outros IDs
    assert sinais_jogo.jogaram_juntos(a, b, HOJE)["estado"] == "nao"


def test_partida_junta_mais_velha_que_4_meses_nao_conta(reais):
    antigas = [p for p in reais if datetime.fromisoformat(p["inicio"]) < sinais_jogo._menos_meses(HOJE, 4)]
    assert antigas, "a amostra tem partidas de 2025-10 (fora da janela)"
    a = _na_janela(reais) + antigas[:1]
    b = _copia(_na_janela(reais), "7", 600) + antigas[:1]    # o único ID em comum é de 13 meses atrás
    assert sinais_jogo.jogaram_juntos(a, b, HOJE)["estado"] == "nao"
    assert sinais_jogo.jogaram_juntos(a, b, HOJE, meses=14)["estado"] == "sim"       # com a janela maior, conta


def test_janela_de_4_meses_vira_a_do_dia_certo():
    assert sinais_jogo._menos_meses(datetime(2026, 11, 26), 4) == datetime(2026, 7, 26)
    assert sinais_jogo._menos_meses(datetime(2026, 3, 31), 4) == datetime(2025, 11, 30)     # dia 31 não existe em novembro
    assert sinais_jogo._menos_meses(datetime(2026, 1, 15), 4) == datetime(2025, 9, 15)


# ------------------------------------------------------------------ mesmo horário em partidas diferentes
def test_mesmo_horario_em_partidas_diferentes_acende_o_sinal(reais):
    a = _na_janela(reais)
    s = sinais_jogo.mesmo_horario_partidas_diferentes(a, _copia(a), HOJE)
    assert s["estado"] == "sim" and s["total"] >= len(a) and s["minutos_juntos"] > 0     # cada partida cobre ao menos a sua cópia
    assert all(x["minutos_juntos"] > 1 for x in s["sobrepostas"])
    assert "mesma_partida" not in json.dumps(s)


def test_horarios_separados_nao_acendem_o_sinal(reais):
    a = _na_janela(reais)[:1]
    b = _copia(a, deslocar_min=60 * 10)                  # a mesma partida 10 h depois: nenhuma sobreposição
    s = sinais_jogo.mesmo_horario_partidas_diferentes(a, b, HOJE)
    assert s["estado"] == "nao" and s["total"] == 0


def test_a_mesma_partida_nas_duas_contas_nao_vira_compartilhamento(reais):
    """Jogar JUNTOS (mesmo ID) é outro sinal: não conta como 'mesmo horário em partidas diferentes'."""
    a = _na_janela(reais)
    s = sinais_jogo.mesmo_horario_partidas_diferentes(a, list(a), HOJE)
    assert s["estado"] == "nao" and s["total"] == 0
    assert sinais_jogo.jogaram_juntos(a, list(a), HOJE)["estado"] == "sim"


def test_partida_sem_fim_nao_vira_resposta_falsa(reais):
    a = _na_janela(reais)
    b = _copia(a)
    for p in b:
        p["fim"] = None
    s = sinais_jogo.mesmo_horario_partidas_diferentes(a, b, HOJE)
    assert s["estado"] == "nao" and s["partidas_sem_fim"] == len(b)      # o "não" avisa quantas ficaram sem fim


def test_uma_acaba_e_a_outra_comeca(reais):
    a = _na_janela(reais)[:3]
    b = []
    for i, p in enumerate(a):
        fim = datetime.fromisoformat(p["fim"])
        ini = fim + timedelta(minutes=3)
        b.append({"id": f"7{i}", "inicio": ini.strftime("%Y-%m-%dT%H:%M:00"), "fim": (ini + timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%S"),
                  "mapa": "", "placar": "", "status": ""})
    s = sinais_jogo.uma_acaba_outra_comeca(a, b, HOJE)
    assert s["estado"] == "sim" and s["total"] >= 1 and all(x["intervalo_min"] <= 10 for x in s["sequencias"])


# ------------------------------------------------------------------ sinal sem leitura: 'não consegui ler', nunca 'não'
@pytest.mark.parametrize("a,b", [
    (None, []), ([], None), ("lixo", []), ([], []),
    ([{"id": "1"}], []),                                              # partida sem início
    ([{"id": "1", "inicio": "ontem"}], []),                           # início inválido
])
def test_sem_leitura_nao_vira_nao(a, b):
    faixa = sinais_jogo.faixa_jogo(a, b, HOJE)
    assert [s["estado"] for s in faixa["sinais"]] == ["nao_consegui_ler"] * 3
    assert all(s.get("motivo") for s in faixa["sinais"])


def test_uma_conta_sem_partidas_mas_a_outra_lida_responde_nao(reais):
    a = _na_janela(reais)
    assert sinais_jogo.jogaram_juntos(a, [], HOJE)["estado"] == "nao"


def test_faixa_jogo_tem_os_tres_sinais_na_ordem(reais):
    f = sinais_jogo.faixa_jogo(_na_janela(reais), _copia(_na_janela(reais)), HOJE)
    assert f["faixa"] == "jogo" and [s["id"] for s in f["sinais"]] == [
        "jogaram_juntos", "mesmo_horario_partidas_diferentes", "uma_acaba_outra_comeca"]


def test_faixa_do_resultado_sem_leitura_pronta():
    for foto in (None, {}, {"estado": "buscando"}, {"estado": "erro", "resultado": {"contas": ["A", "B"]}}):
        r = sinais_jogo.faixa_jogo_do_resultado(foto, HOJE)
        assert r["estado"] == "nao_consegui_ler" and r["pares"] == [] and r["porque"]


def test_faixa_do_resultado_pronto_cruza_todos_os_pares(reais):
    a = _na_janela(reais)
    foto = {"estado": "pronto", "resultado": {"contas": ["A", "B", "C"], "partidas": {"A": a, "B": _copia(a), "C": None}}}
    f = sinais_jogo.faixa_jogo_do_resultado(foto, HOJE)
    assert [(p["a"], p["b"]) for p in f["pares"]] == [("A", "B"), ("A", "C"), ("B", "C")]
    assert _sinal(f["pares"][0], "mesmo_horario_partidas_diferentes")["estado"] == "sim"
    assert _sinal(f["pares"][1], "jogaram_juntos")["estado"] == "nao_consegui_ler"       # C sem leitura


