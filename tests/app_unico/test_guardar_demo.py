"""A demo do ban sai da pasta do Replay sem poder se perder."""
import os
from types import SimpleNamespace

import pytest

from app_unico import guardar_demo as g

NOME = "2026-12-05__0446__1__28419698__de_inferno__a__vs__b.dem"


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    origem, destino = tmp_path / "Demos_GC" / "Replay", tmp_path / "planilha"
    origem.mkdir(parents=True)
    destino.mkdir()
    (origem / NOME).write_bytes(b"demo" * 1000)
    csv_path = tmp_path / "p.csv"
    csv_path.write_text("idPartida;urlDemo\n9435228;https://demos.gamersclub.com.br/" + NOME + "\n", encoding="utf-8")
    dados = SimpleNamespace(CSV_PATH=str(csv_path), demos_no_pc=lambda: {n: str(origem / n) for n in os.listdir(origem)})
    monkeypatch.setattr(g, "_replay", lambda: SimpleNamespace(report_dados=dados))
    monkeypatch.setattr(g, "_em_uso", lambda ids: False)
    monkeypatch.setattr(g, "_baixar", lambda *a: pytest.fail("não era para baixar"))
    g._andamento.clear()
    return SimpleNamespace(origem=origem / NOME, destino=destino, final=destino / NOME)


def estado(p="9435228"):
    return g._andamento[p]["estado"]


@pytest.mark.parametrize("partida", ["9435228", "28419698"])          # pelo ID da partida ou pelo do lobby
def test_move(mundo, partida):
    g.guardar(partida, str(mundo.destino))
    assert estado(partida) == "salva" and mundo.final.read_bytes() == b"demo" * 1000 and not mundo.origem.exists()
    assert os.listdir(mundo.destino) == [NOME]


def test_copia_que_nao_confere_deixa_a_original(mundo, monkeypatch):
    monkeypatch.setattr(g.shutil, "copyfile", lambda a, b: open(b, "wb").write(b"cortado"))
    g.guardar("9435228", str(mundo.destino))
    assert estado() == "falhou" and mundo.origem.exists() and os.listdir(mundo.destino) == []


def test_segundo_ban_nao_sobrescreve(mundo):
    mundo.final.write_bytes(b"antiga")
    g.guardar("9435228", str(mundo.destino))
    assert estado() == "ja_salva" and mundo.final.read_bytes() == b"antiga" and mundo.origem.exists()


def test_fila_usando_adia_e_desiste_sem_mexer(mundo, monkeypatch):
    monkeypatch.setattr(g, "_em_uso", lambda ids: "9435228" in ids)
    monkeypatch.setattr(g, "ESPERA_FILA_S", 0)
    g.guardar("28419698", str(mundo.destino))                     # a fila usa o idPartida mesmo pedindo pelo lobby
    assert estado("28419698") == "falhou" and mundo.origem.exists() and not mundo.final.exists()


def test_gc_apagou(mundo, monkeypatch):
    mundo.origem.unlink()

    def sumiu(*a):
        raise g.urllib.error.HTTPError("u", 404, "x", {}, None)
    monkeypatch.setattr(g, "_baixar", sumiu)
    g.guardar("9435228", str(mundo.destino))
    assert g._andamento["9435228"]["motivo"] == "a GC já apagou a demo" and os.listdir(mundo.destino) == []


def test_sem_configuracao_nada_acontece(monkeypatch):
    g._andamento.clear()
    monkeypatch.setattr(g, "destino", lambda: "")
    monkeypatch.setattr(g.threading, "Thread", lambda **k: pytest.fail("não pode rodar"))
    g.pedir("9435228")
    assert g.andamento() == []


@pytest.mark.parametrize("status,tipo,pede", [("Banida", "Toxicidade", True), ("Punida", "Toxicidade", False),
                                              ("Banida", "Smurf", False)])
def test_so_ban_por_toxicidade_pede(monkeypatch, status, tipo, pede):
    from app_unico import caminho_garga
    from modulos.garga import core
    pedidas = []
    monkeypatch.setattr(g, "pedir", pedidas.append)
    monkeypatch.setattr(core, "load_history", lambda: [])
    monkeypatch.setattr(core, "save_history", lambda d: None)
    caminho_garga._salvar_registro("1", tipo, status, {"partida": "9435228"})
    assert pedidas == (["9435228"] if pede else [])


def test_ban_do_responder_report_leva_a_partida_da_pagina_guardada(monkeypatch):
    from app_unico import caminho_garga, caminho_novo, guardados
    levou = []
    monkeypatch.setattr(guardados, "ler", lambda n: ({"id_partida": "9435228"}, 0))
    monkeypatch.setattr(caminho_garga, "_salvar_registro", lambda *a: levou.append(a))
    pedido = SimpleNamespace(report="1", contas={"A": "100"}, resumo={"letras": [{"letra": "A", "pagina": {"nick": "Falso"}}]})
    caminho_novo._anotar(pedido, {"motivo_ban": "x"}, {}, ("registro_salvo", "100", "Toxicidade", "Banida", {"nivel": "ban"}))
    assert levou[0][3]["partida"] == "9435228" and levou[0][3]["nick"] == "Falso"
