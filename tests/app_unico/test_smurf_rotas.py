"""Rotas do Smurf no contrato do Atlas: funções puras com ErroDeRota e, na outra metade, o servidor de verdade (token `ler`,
POST /api/smurf/<rota>, ação real 501). Coletor, leitor e cruzamento são falsos: nenhum navegador, rede ou login."""
import inspect
import json
import logging
import os
import re

import pytest

from app_unico.contrato import ErroDeRota, NOME_VALIDO, Registro
from app_unico.secoes.smurf import api, sinais_conta, sinais_jogo
from modulos.garga.painel_smurf import leitor_par
from smurf_comum import HOJE, REAL, STEAM_A, STEAM_B, STEAM_C, copia, ficha, na_janela, partidas_reais


class _Falso:
    iniciados = []

    def __init__(self, *args, **kw):
        self.args, self.kw = args, kw

    def start(self):
        _Falso.iniciados.append(self)


class _Quebra:
    def __init__(self, *a, **k):
        raise RuntimeError(f"pagina com {STEAM_A} e jogador@exemplo.test")


@pytest.fixture
def motor():
    _Falso.iniciados = []
    leitor_par.limpar_cache()
    m = api.criar_motor(criar_coletor=_Falso, criar_leitor=_Falso)
    m.criar_cruzamento = _Falso
    api.definir_motor(m)
    yield m
    api.definir_motor(None)
    leitor_par.limpar_cache()


def _erro(funcao, params):
    with pytest.raises(ErroDeRota) as e:
        funcao(params)
    return e.value.status, e.value.codigo


def test_o_motor_nao_abre_porta_nem_punicao_nem_marcacao(motor):
    assert motor.porta is None and motor.punicao.ponte is None
    with pytest.raises(RuntimeError):
        motor.marcar(STEAM_A, STEAM_B, "sim")


def test_buscar_pares_comeca_e_nao_comeca_duas_vezes(motor):
    corpo = {"desde": "2026-11-20T00:00", "ate": "2026-11-22T00:00"}
    assert api.rota_pares_buscar(corpo) == {"iniciado": True} and len(_Falso.iniciados) == 1
    assert api.rota_pares_estado({})["estado"] == "buscando"
    assert _erro(api.rota_pares_buscar, corpo) == (409, "ja_tem_uma_busca_em_andamento")
    assert len(_Falso.iniciados) == 1


@pytest.mark.parametrize("params,codigo", [
    ({}, "data_invalida"), ({"desde": "x", "ate": "y"}, "data_invalida"),
    ({"desde": "2026-11-22T00:00", "ate": "2026-11-20T00:00"}, "o_fim_do_intervalo_vem_antes_do_comeco"),
    ({"desde": "2026-01-01T00:00", "ate": "2026-11-20T00:00"}, "intervalo_maior_que_31_dias_divida_em_partes")])
def test_buscar_com_pedido_invalido_nao_comeca(motor, params, codigo):
    assert _erro(api.rota_pares_buscar, params) == (400, codigo) and _Falso.iniciados == []


def test_abrir_par_da_lista_e_comparar_contas_usam_o_mesmo_leitor(motor):
    assert api.rota_par_abrir({"id": 7, "steam_a": STEAM_A, "steam_b": STEAM_B}) == {"iniciado": True}
    assert _Falso.iniciados[-1].args[:3] == (7, [STEAM_A, STEAM_B], motor.estado_par)
    motor.estado_par.atualizar(estado="pronto")
    assert api.rota_comparar_contas_abrir({"entradas": [STEAM_A, STEAM_C, "https://gamersclub.com.br/player/9000001"]}) == {"iniciado": True}
    assert _Falso.iniciados[-1].args[1] == [STEAM_A, STEAM_C, "gc:9000001"]            # sem id de par
    assert api.rota_par_estado({})["estado"] == "buscando"


@pytest.mark.parametrize("params", [{"steam_a": STEAM_A, "steam_b": STEAM_A}, {"steam_a": "1", "steam_b": "2"}, {"entradas": ["x"]},
                                    {"entradas": [STEAM_A, STEAM_A]}, {"entradas": ["lixo sem id", STEAM_B]}])
def test_abrir_par_invalido_nao_abre_nada(motor, params):
    assert _erro(api.rota_par_abrir, params)[0] == 400 and _Falso.iniciados == []


def test_jogo_ler_exige_as_contas_abertas_e_usa_4_meses(motor):
    assert _erro(api.rota_jogo_ler, {"steams": [STEAM_A, STEAM_B]})[0] == 400          # sem ficha: não sabe o ID da GC
    for steam, gc in ((STEAM_A, "9000001"), (STEAM_B, "9000002")):
        leitor_par._guardar(steam, {"emac": {"gc_id": gc}})
    assert api.rota_jogo_ler({"steams": [STEAM_A, STEAM_B]}) == {"iniciado": True}
    args = _Falso.iniciados[-1].args
    assert args[0] == [STEAM_A, STEAM_B] and args[1] == ["9000001", "9000002"] and args[2] == 4
    assert _erro(api.rota_jogo_ler, {"steams": [STEAM_A, STEAM_B], "meses": 9})[0] == 400


def test_jogo_faixa_antes_da_leitura_diz_nao_consegui_ler(motor):
    r = api.rota_jogo_faixa({})
    assert r["estado"] == "nao_consegui_ler" and r["pares"] == [] and r["porque"]
    assert _erro(api.rota_jogo_faixa, {"meses": 0}) == (400, "meses_de_1_a_6")


@pytest.mark.skipif(not os.path.isdir(REAL), reason="amostras reais anonimizadas ausentes")
def test_jogo_faixa_com_a_leitura_pronta(motor):
    a = na_janela(partidas_reais())
    motor.estado_cruzamento.atualizar(estado="pronto", resultado={"contas": ["A", "B"], "partidas": {"A": a, "B": copia(a)}})
    r = api.rota_jogo_faixa({}, hoje=HOJE)
    par = r["pares"][0]
    assert r["estado"] == "pronto" and par["forca"] == "forte" and (par["a"], par["b"]) == ("A", "B")
    assert next(s for s in par["sinais"] if s["id"] == "mesmo_horario_partidas_diferentes")["estado"] == "sim"


def test_conta_faixa_com_as_contas_lidas_e_antes_da_leitura(motor):
    assert api.rota_conta_faixa({})["estado"] == "nao_consegui_ler"
    motor.estado_par.atualizar(estado="pronto", contas={"A": ficha(STEAM_A), "B": ficha(STEAM_B)})
    r = api.rota_conta_faixa({}, hoje=HOJE)
    assert r["estado"] == "pronto" and r["pares"][0]["forca"] == "forte" and r["pares"][0]["faixa"] == "conta"


def _voz(monkeypatch, retorno):
    from app_unico.secoes.smurf_voz import api as voz

    def estado(params):
        assert params == {"da_ficha": True}                 # só as comparações das contas da ficha aberta
        if isinstance(retorno, Exception):
            raise retorno
        return retorno
    monkeypatch.setattr(voz, "rota_estado", estado)


def test_voz_faixa_nunca_mais_diz_que_chega_no_passo_2(monkeypatch):
    for retorno in ({"ok": True, "comparacoes": []}, RuntimeError("replay"), {"ok": True, "comparacoes": [{"id": "x"}]}):
        _voz(monkeypatch, retorno)
        assert "passo 2" not in json.dumps(api.rota_voz_faixa({}))


def test_voz_faixa_sem_comparacao_ou_sem_replay_nao_consegue_ler(monkeypatch):
    _voz(monkeypatch, {"ok": True, "comparacoes": []})
    r = api.rota_voz_faixa({})
    assert r["estado"] == "nao_consegui_ler" and r["pares"] == [] and "Prepare" in r["porque"]
    _voz(monkeypatch, RuntimeError("segredo 76561198000000001"))
    r = api.rota_voz_faixa({})
    assert r["estado"] == "nao_consegui_ler" and "76561198" not in json.dumps(r)


def test_voz_faixa_com_comparacao_pronta_nao_inventa_forca(monkeypatch):
    _voz(monkeypatch, {"ok": True, "comparacoes": [{"id": "a"}, {"id": "b"}]})
    r = api.rota_voz_faixa({})
    assert r["estado"] == "pronto" and r["comparacoes"] == 2 and r["pares"] == [] and "forca" not in r
    assert "ouça" in r["porque"]


def test_cancelar_para_as_tres_leituras(motor):
    assert api.rota_cancelar({}) == {}
    assert motor.estado.cancelar.is_set() and motor.estado_par.cancelar.is_set() and motor.estado_cruzamento.cancelar.is_set()


# ------------------------------------------------------------------ nada de ação real, nada de dado no log
@pytest.mark.parametrize("nome", sorted(api.ROTAS_AGIR))
def test_punir_e_marcar_ficam_em_rotas_agir_e_a_funcao_recusa(nome, motor):
    assert nome not in api.ROTAS_LER
    assert _erro(api.ROTAS_AGIR[nome], {"steams": [STEAM_A, STEAM_B], "confirmado": True}) == (501, "acao_real_desligada")
    assert _Falso.iniciados == []


def test_nenhuma_rota_de_leitura_chega_em_punir_nem_marcar():
    corpo = "\n".join(inspect.getsource(f) for f in api.ROTAS_LER.values())
    for proibido in ("punir_preparar", "punir_confirmar", "_decidir", "punicao."):
        assert proibido not in corpo, proibido
    assert not re.search(r"\.marcar\b(?!_)", corpo)                    # `marcar_visto` (lista) pode; `marcar` (EMAC) não


def test_todas_as_rotas_tem_o_formato_do_contrato():
    for nome, f in {**api.ROTAS_LER, **api.ROTAS_AGIR}.items():
        assert NOME_VALIDO.match(nome) and callable(f) and list(inspect.signature(f).parameters)[0] == "params", nome
    assert {"conta_faixa", "voz_faixa", "jogo_faixa", "pares_estado", "par_estado"} <= set(api.ROTAS_LER)


def test_o_modulo_nao_importa_nada_de_acao_real_nem_de_outro_motor():
    fonte = "\n".join(inspect.getsource(m) for m in (api, sinais_jogo, sinais_conta)).lower()
    for proibido in ("playwright", "selenium", "cx.gamersclub", "obsidian", "senhas.md", "import categorizar"):
        assert proibido not in fonte, proibido


# ------------------------------------------------------------------ pelo servidor do Atlas (conftest: app, pedir, sessao)
@pytest.fixture
def registro(motor):
    reg = Registro()
    reg.adicionar("smurf", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    return reg


def test_secao_carrega_pelo_mecanismo_documentado():
    from app_unico.contrato import carregar_secoes
    reg = carregar_secoes()
    assert "smurf" not in reg.falhas
    for nome in ("pares_buscar", "par_abrir", "jogo_faixa", "conta_faixa", "voz_faixa"):
        assert reg.buscar("smurf", nome)[0] == "ler"
    for nome in ("punir_preparar", "punir_confirmar", "marcar_sim", "marcar_nao"):
        assert reg.buscar("smurf", nome)[0] == "agir"


def test_pelo_servidor_leitura_com_token_ler_responde_json(pedir, sessao, motor):
    r = pedir("POST", "/api/smurf/pares_estado", {}, token=sessao)
    assert r.status == 200 and r.json()["estado"] == "parado"
    r = pedir("POST", "/api/smurf/pares_buscar", {"desde": "2026-11-20T00:00", "ate": "2026-11-21T00:00"}, token=sessao)
    assert r.status == 200 and r.json() == {"iniciado": True}
    r = pedir("POST", "/api/smurf/pares_buscar", {"desde": "2026-11-20T00:00", "ate": "2026-11-21T00:00"}, token=sessao)
    assert r.status == 409 and r.json() == {"erro": "ja_tem_uma_busca_em_andamento"}
    r = pedir("POST", "/api/smurf/conta_faixa", {}, token=sessao)
    assert r.status == 200 and r.json()["estado"] == "nao_consegui_ler"
    r = pedir("POST", "/api/smurf/voz_faixa", {}, token=sessao)
    assert r.status == 200 and "passo 2" not in r.json()["porque"] and r.json()["estado"] in ("nao_consegui_ler", "pronto")


def test_pelo_servidor_sem_token_nao_le(pedir, motor):
    assert pedir("POST", "/api/smurf/pares_estado", {}).status == 401


@pytest.mark.parametrize("nome", sorted(api.ROTAS_AGIR))
def test_pelo_servidor_punir_e_marcar_nao_valem_com_token_ler_e_dao_501_com_acao(pedir, sessao, tokens, motor, nome):
    corpo = {"steams": [STEAM_A, STEAM_B]}
    assert pedir("POST", f"/api/smurf/{nome}", corpo, token=sessao).status == 403          # `ler` nunca age
    assert pedir("POST", f"/api/smurf/{nome}", corpo).status == 401
    tok_acao, _ = tokens.emitir_acao("pedido-1")
    r = pedir("POST", f"/api/smurf/{nome}", corpo, token=tok_acao)
    assert r.status == 501 and r.json() == {"erro": "acao_real_desligada"} and _Falso.iniciados == []


def test_pelo_servidor_erro_inesperado_vira_500_sem_dado_no_log(pedir, sessao, caplog):
    api.definir_motor(api.criar_motor(criar_coletor=_Quebra))
    with caplog.at_level(logging.DEBUG):
        r = pedir("POST", "/api/smurf/pares_buscar", {"desde": "2026-11-20T00:00", "ate": "2026-11-21T00:00"}, token=sessao)
    api.definir_motor(None)
    assert r.status == 500 and r.json()["erro"] == "erro_interno" and set(r.json()) == {"erro", "falha", "tecnico"}
    assert STEAM_A not in caplog.text and "exemplo.test" not in caplog.text and STEAM_A not in json.dumps(r.json())
