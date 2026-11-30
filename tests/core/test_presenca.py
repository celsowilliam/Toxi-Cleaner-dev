"""Presença por report (migration 0006). Tudo com transporte falso: sem rede."""
import json
import logging
import re
import threading
from pathlib import Path

import pytest

from toxigarga_core.history import presenca
from toxigarga_core.history.equipe import ClienteEquipe

SQL = (Path(__file__).resolve().parents[2] / "docs" / "core" / "migrations" / "0006_presenca_report.sql").read_text(
    encoding="utf-8")
CODIGO = "codigo-sintetico"


def _cliente(resposta, pedidos=None, status=200):
    def transporte(metodo, url, cab, corpo, timeout):
        if pedidos is not None:
            pedidos.append((url.rsplit("/", 1)[1], json.loads(corpo), url))
        if isinstance(resposta, Exception):
            raise resposta
        return status, json.dumps(resposta)

    return lambda: ClienteEquipe("https://x.invalid", "anon", CODIGO, "1234567", "Ana", transporte=transporte)


def test_batida_manda_so_o_minimo_sem_horario_do_pc():
    pedidos = []
    s = presenca.bater("186184", _cliente({"ok": True, "outros": []}, pedidos))
    assert s.sabe and s.outros == () and s.aviso == ""
    nome, corpo, url = pedidos[0]
    assert nome == "presenca_bater" and CODIGO not in url
    assert set(corpo) == {"p_codigo", "p_gcid", "p_nome", "p_report"} and corpo["p_report"] == "186184"


def test_outro_admin_vira_aviso():
    um = presenca.bater("1", _cliente({"ok": True, "outros": [{"nome": "Bia", "ha_segundos": 3}]}))
    assert um.aviso == "Outro admin está neste report agora: Bia."
    dois = presenca.bater("1", _cliente({"ok": True, "outros": [{"nome": "Bia"}, {"nome": "Caio"}]}))
    assert dois.aviso == "Outros admins estão neste report agora: Bia, Caio."


@pytest.mark.parametrize("cliente", [
    lambda: None,                                                        # sem equipe conectada
    _cliente(OSError("sem rede")),
    _cliente({"ok": False, "erro": "acesso_negado"}),                    # código errado ou rotacionado
    _cliente({"ok": False, "erro": "limite_excedido"}),
    _cliente({"message": "função não existe"}, status=404),              # sem a migration
    _cliente({"ok": True}),                                              # resposta sem a lista
    _cliente({"ok": True, "outros": "ninguém"}),
    _cliente({"ok": True, "outros": [{"ha_segundos": 1}]}),
    _cliente({"ok": True, "outros": [{"nome": "  "}]}),
])
def test_qualquer_falha_e_nao_sei_e_nunca_ninguem(cliente):
    s = presenca.bater("186184", cliente)
    assert not s.sabe and s.aviso == presenca.INDISPONIVEL


@pytest.mark.parametrize("numero", ["", None, "abc", "12a", "1234567890123", "-1"])
def test_numero_invalido_nao_vai_para_a_nuvem(numero):
    pedidos = []
    assert presenca.bater(numero, _cliente({"ok": True, "outros": []}, pedidos)) == presenca.NAO_SEI
    presenca.sair(numero, _cliente({"ok": True}, pedidos))
    assert pedidos == []


def test_log_sem_codigo_nome_ou_report(caplog):
    caplog.set_level(logging.DEBUG)
    presenca.bater("186184", _cliente(OSError("falha com codigo-sintetico e Ana em 186184")))
    presenca.sair("186184", _cliente({"ok": False, "erro": "acesso_negado"}))
    assert caplog.records
    for proibido in (CODIGO, "Ana", "186184"):
        assert proibido not in caplog.text


def _vigia(eventos, pedidos, resposta=None, intervalo=0.01):
    chegou = threading.Event()

    def ao_mudar(report, s):
        eventos.append((report, s))
        chegou.set()

    return presenca.Vigia(ao_mudar, _cliente(resposta or {"ok": True, "outros": []}, pedidos), intervalo), chegou


def test_vigia_bate_repete_e_sai_ao_fechar():
    eventos, pedidos = [], []
    vigia, chegou = _vigia(eventos, pedidos)
    vigia.abrir("10")
    assert chegou.wait(3)
    fim = threading.Event()
    for _ in range(300):
        if len(pedidos) >= 3:
            break
        fim.wait(0.01)
    vigia.fechar(esperar=3)
    nomes = [p[0] for p in pedidos]
    assert nomes.count("presenca_bater") >= 3 and nomes[-1] == "presenca_sair" and nomes.count("presenca_sair") == 1
    assert {r for r, _ in eventos} == {"10"}


def test_abrir_outro_report_sai_do_anterior_e_o_mesmo_nao_duplica():
    eventos, pedidos = [], []
    vigia, chegou = _vigia(eventos, pedidos, intervalo=60)
    vigia.abrir("10")
    assert chegou.wait(3)
    thread = vigia._atual[2]
    vigia.abrir("10")
    assert vigia._atual[2] is thread
    chegou.clear()
    vigia.abrir("11")
    thread.join(3)
    assert chegou.wait(3)
    vigia.fechar(esperar=3)
    por_report = {}
    for nome, corpo, _ in pedidos:
        por_report.setdefault(corpo["p_report"], []).append(nome)
    assert por_report == {"10": ["presenca_bater", "presenca_sair"], "11": ["presenca_bater", "presenca_sair"]}


def test_fechar_durante_a_batida_sai_depois_dela_e_nao_avisa_a_tela():
    dentro, soltar, pedidos, eventos = threading.Event(), threading.Event(), [], []

    class Lento:
        def presenca_bater(self, report):
            dentro.set()
            soltar.wait(3)
            pedidos.append("bateu")
            return []

        def presenca_sair(self, report):
            pedidos.append("saiu")

    vigia = presenca.Vigia(lambda r, s: eventos.append(r), Lento, intervalo=60)
    vigia.abrir("10")
    assert dentro.wait(3)
    thread = vigia._atual[2]
    vigia.fechar()                      # não espera a rede
    assert pedidos == []
    soltar.set()
    thread.join(3)
    assert pedidos == ["bateu", "saiu"] and eventos == []


def test_tela_que_falha_nao_derruba_a_vigia():
    pedidos = []

    def quebra(report, s):
        raise RuntimeError("tela fechada")

    vigia = presenca.Vigia(quebra, _cliente({"ok": True, "outros": []}, pedidos), intervalo=0.01)
    vigia.abrir("10")
    espera = threading.Event()
    for _ in range(300):
        if len(pedidos) >= 2:
            break
        espera.wait(0.01)
    vigia.fechar(esperar=3)
    assert [p[0] for p in pedidos].count("presenca_bater") >= 2


# -- conferência do texto da migration (o PostgreSQL de teste não está instalado: tests/sql não roda aqui) ---------
def test_migration_fecha_a_tabela_e_exige_o_codigo():
    sem_comentario = re.sub(r"--[^\n]*", "", SQL).lower()
    assert "enable row level security" in sem_comentario
    assert "revoke all on public.presenca_report from public, anon, authenticated" in sem_comentario
    assert "grant" not in sem_comentario.replace("grant execute on function", "")
    funcoes = sem_comentario.split("create or replace function ")[1:]
    assert len(funcoes) == 2
    for corpo in funcoes:
        assert "security definer" in corpo and corpo.index("_autenticar(p_codigo)") < corpo.index("public.presenca_report")


def test_migration_usa_a_hora_do_servidor_vence_e_nao_guarda_dado_de_jogador():
    sem_comentario = re.sub(r"--[^\n]*", "", SQL).lower()
    assert "interval '150 seconds'" in sem_comentario and presenca.INTERVALO_SEG * 3 <= 150
    assinaturas = re.findall(r"function public\.\w+\(([^)]*)\)\s*returns", sem_comentario)
    assert assinaturas and all("timestamp" not in a for a in assinaturas)
    tabela = sem_comentario.split("create table if not exists public.presenca_report (")[1].split(");")[0]
    colunas = [l.split()[0] for l in tabela.strip().splitlines() if not l.strip().startswith("primary key")]
    assert colunas == ["report_id", "gcid", "nome", "visto_em"]
    assert "drop " not in sem_comentario and "alter table public.presenca_report enable" in sem_comentario
