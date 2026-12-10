"""Faixas Jogo (força e porquê) e Conta do Smurf único. Funções puras: nenhuma leitura real."""
import json
import os
import re

import pytest

from app_unico.secoes.smurf import sinais_conta, sinais_jogo
from smurf_comum import UUID_REAL, HOJE, REAL, STEAM_A, STEAM_B, copia, ficha, na_janela, partidas_reais

pytestmark = pytest.mark.skipif(not os.path.isdir(REAL), reason="amostras reais anonimizadas ausentes")


@pytest.fixture(scope="module")
def a():
    return na_janela(partidas_reais())


def _sinal(faixa, sid):
    return next(s for s in faixa["sinais"] if s["id"] == sid)


# ------------------------------------------------------------------ Jogo: força e porquê
def test_cada_sinal_de_jogo_tem_forca_e_porque_sem_dado_de_jogador(a):
    for b in (copia(a), copia(a, deslocar_min=600), None):
        for s in sinais_jogo.faixa_jogo(a, b, HOJE)["sinais"]:
            assert s["forca"] in sinais_jogo.FORCAS and isinstance(s["porque"], str) and 5 < len(s["porque"]) < 140
            assert not re.search(r"\d{6,}", s["porque"]) and "7656" not in s["porque"]


def test_forca_do_jogo_e_o_resumo_do_par(a):
    f = sinais_jogo.faixa_jogo(a, copia(a), HOJE)
    assert _sinal(f, "mesmo_horario_partidas_diferentes")["forca"] == "forte"
    assert _sinal(f, "jogaram_juntos")["forca"] == "medio"                 # nunca jogaram juntos
    assert f["forca"] == "forte" and f["porque"] == _sinal(f, "mesmo_horario_partidas_diferentes")["porque"]
    f2 = sinais_jogo.faixa_jogo(a, list(a), HOJE)                          # jogaram todas juntas: afasta smurf
    assert _sinal(f2, "jogaram_juntos")["forca"] == "nenhum"


def test_resumo_sem_nenhuma_leitura_e_nenhum():
    f = sinais_jogo.faixa_jogo(None, None, HOJE)
    assert f["forca"] == "nenhum" and "ler" in f["porque"]
    assert all(s["estado"] == "nao_consegui_ler" for s in f["sinais"])


# ------------------------------------------------------------------ Conta
def _s(faixa, sid):
    return next(s for s in faixa["sinais"] if s["id"] == sid)


def test_hwid_so_conta_o_que_nao_e_generico():
    generico = {"Placa-mae": [{"valor": "Default string", "generico": True}]}
    r = sinais_conta.hwid(ficha(STEAM_A, uuid="X1", hw=generico), ficha(STEAM_B, uuid="X2", hw=generico))
    assert r["estado"] == "nao" and r["forca"] == "nenhum"


def test_hwid_com_uuid_de_sistema_igual_e_forte():
    s = sinais_conta.hwid(ficha(STEAM_A), ficha(STEAM_B))
    assert s["estado"] == "sim" and s["forca"] == "forte" and "SYSTEM UUID" in s["tipos_em_comum"]
    assert UUID_REAL not in json.dumps(s)                              # o valor do hardware não sai


def test_hwid_com_um_componente_igual_e_medio_e_com_tres_e_forte():
    um = sinais_conta.hwid(ficha(STEAM_A, uuid="3F2504E0-4F89-11D3-9A0C-0305E82C3302"), ficha(STEAM_B, uuid="3F2504E0-4F89-11D3-9A0C-0305E82C3303"))
    assert um["estado"] == "sim" and um["forca"] == "medio"                # só a GPU em comum
    hw = {"GPU": [{"valor": "G", "generico": False}], "Disco": [{"valor": "D", "generico": False}],
          "Placa-mae": [{"valor": "P", "generico": False}]}
    assert sinais_conta.hwid(ficha(STEAM_A, uuid="3F2504E0-4F89-11D3-9A0C-0305E82C3302", hw=hw), ficha(STEAM_B, uuid="3F2504E0-4F89-11D3-9A0C-0305E82C3303", hw=hw))["forca"] == "forte"


def test_hwid_sem_emac_ou_sem_hardware_e_nao_consegui_ler():
    assert sinais_conta.hwid(ficha(STEAM_A, emac=False), ficha(STEAM_B))["estado"] == "nao_consegui_ler"
    assert sinais_conta.hwid(ficha(STEAM_A), ficha(STEAM_B, uuid="", hw={}))["estado"] == "nao_consegui_ler"


def test_email_igual_diferente_e_sem_leitura_sem_mostrar_o_endereco():
    def com(steam, email):
        f = ficha(steam)
        f["emac"]["email"] = email
        return f
    igual = sinais_conta.email(com(STEAM_A, "a@x.com"), com(STEAM_B, "A@X.com"))
    assert igual["estado"] == "sim" and igual["forca"] == "forte" and "x.com" not in str(igual)
    assert sinais_conta.email(com(STEAM_A, "a@x.com"), com(STEAM_B, "b@x.com"))["estado"] == "nao"
    sem = sinais_conta.email(com(STEAM_A, "a@x.com"), com(STEAM_B, ""))
    assert sem["estado"] == "nao_consegui_ler" and sem["forca"] == "nenhum"


def test_nome_da_conta_igual_parecido_e_diferente():
    igual = sinais_conta.nome_da_conta(ficha(STEAM_A, nome="Joao_01"), ficha(STEAM_B, nome="joao01", nome_steam="Outro"))
    assert igual["estado"] == "sim" and igual["forca"] == "medio" and igual["conta"] == "igual"
    parecido = sinais_conta.nome_da_conta(ficha(STEAM_A, nome="joaozinho", nome_steam="x1"),
                                          ficha(STEAM_B, nome="joaozinho99", nome_steam="y2"))
    assert parecido["forca"] == "fraco"
    nenhum = sinais_conta.nome_da_conta(ficha(STEAM_A, nome="abcdef", nome_steam="Fulano"),
                                        ficha(STEAM_B, nome="ghijkl", nome_steam="Beltrano"))
    assert nenhum["estado"] == "nao" and nenhum["forca"] == "nenhum"
    assert "joao" not in json.dumps(igual).lower()                         # o nome em si não sai


def test_conta_nova_com_wr_alto():
    nova = ficha(STEAM_B, desde="2026-10-20 10:00:00", v=18, d=4)            # 37 dias, 82% em 22 partidas
    s = sinais_conta.conta_nova_wr_alto({"A": ficha(STEAM_A), "B": nova}, HOJE)
    assert s["estado"] == "sim" and s["forca"] == "forte" and s["contas"] == ["B"]
    media = ficha(STEAM_B, desde="2026-07-01 10:00:00", v=7, d=4)            # 148 dias, 64% em 11 partidas
    assert sinais_conta.conta_nova_wr_alto({"A": ficha(STEAM_A), "B": media}, HOJE)["forca"] == "medio"
    velha = ficha(STEAM_B, desde="2020-01-01 00:00:00", v=18, d=4)
    assert sinais_conta.conta_nova_wr_alto({"A": ficha(STEAM_A), "B": velha}, HOJE)["forca"] == "nenhum"
    sem = {"A": {"admin": None, "perfil_publico": None}, "B": {"admin": {}, "perfil_publico": {}}}
    assert sinais_conta.conta_nova_wr_alto(sem, HOJE)["estado"] == "nao_consegui_ler"
    br = ficha(STEAM_B, desde="20/10/2026", v=18, d=4)                       # data em outro formato
    assert sinais_conta.conta_nova_wr_alto({"B": br}, HOJE)["estado"] == "sim"


def test_faixa_conta_do_estado_e_o_resumo_do_par():
    foto = {"estado": "pronto", "contas": {"A": ficha(STEAM_A), "B": ficha(STEAM_B)}}
    f = sinais_conta.faixa_conta_do_estado(foto, HOJE)
    par = f["pares"][0]
    assert (par["a"], par["b"], par["faixa"]) == ("A", "B", "conta") and par["forca"] == "forte"
    assert [s["id"] for s in par["sinais"]] == ["hwid", "email", "nome_da_conta", "conta_nova_wr_alto"]
    assert all(s["forca"] in sinais_jogo.FORCAS and s["porque"] for s in par["sinais"])
    for ruim in (None, {}, {"estado": "buscando", "contas": foto["contas"]}, {"estado": "pronto", "contas": {"A": foto["contas"]["A"]}}):
        assert sinais_conta.faixa_conta_do_estado(ruim, HOJE)["estado"] == "nao_consegui_ler"


def test_faixa_voz_sem_comparacao_diz_o_porque():
    assert sinais_conta.faixa_voz("sem comparação") == {"estado": "nao_consegui_ler", "porque": "sem comparação", "pares": []}
