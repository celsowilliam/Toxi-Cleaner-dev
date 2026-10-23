"""Conexão do PC com a equipe: envio do histórico pela RPC, placar e execuções com o admin GCID+nome, e reinício do envio
quando a conexão muda. Tudo com cofre e transporte falsos (sem rede)."""
import json

import pytest

from toxigarga_core.cofre import CofreSegredos
from toxigarga_core.cofre import pareamento as p
from toxigarga_core.history import conexao

URL, CHAVE, CODIGO = "https://x.supabase.co", "anon-sintetica", "tg_" + "ef" * 20


def cofre(tmp_path):
    return CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])


@pytest.fixture
def conectado(tmp_path):
    c = cofre(tmp_path)
    p.parear(p.montar_string(URL, CHAVE, CODIGO), "1234567", "Ana", c, validar=lambda *a: {})
    return c


def test_sem_conexao_nao_ha_cliente_nem_enviador(tmp_path):
    c = cofre(tmp_path)
    assert conexao.config_equipe(c) is None and conexao.cliente_equipe(c) is None
    assert conexao.criar_enviador(cofre=c) is None
    assert conexao.criar_enviador("https://a.supabase.co", "k", cofre=c) is not None        # legado pelo .env


def test_conectado_usa_rpc_com_o_admin_do_cofre(conectado):
    chamadas = []

    def t(metodo, url, cab, corpo, timeout):
        chamadas.append((url, json.loads(corpo)))
        return 200, json.dumps({"ok": True, "recebidos": 1})

    enviador = conexao.criar_enviador("https://legado.supabase.co", "chave-legada", cofre=conectado)
    enviador._transporte = t
    linha = {"id": "u1", "modulo": "garga", "tipo": "Smurf", "admin_id": "x", "alvo": "9", "payload": {},
             "criado_em": "2026-10-22T10:00:00Z", "app_versao": ""}
    assert enviador([linha]) == ["u1"]
    url, corpo = chamadas[0]
    assert url == f"{URL}/rest/v1/rpc/registrar_eventos" and "legado" not in url          # RPC da equipe, não o .env
    assert (corpo["p_codigo"], corpo["p_gcid"], corpo["p_nome"]) == (CODIGO, "1234567", "Ana")


def test_cliente_equipe_do_cofre_grava_placar_com_admin(conectado):
    cli = conexao.cliente_equipe(conectado)
    chamadas = []

    def t(m, u, c, b, timeout):
        chamadas.append(json.loads(b))
        return 200, json.dumps({"ok": True, "smurfs": 2, "principais": 1})

    cli._transporte = t
    assert cli.placar_registrar("2026-10-22", 2, 1) == {"smurfs": 2, "principais": 1}
    assert (chamadas[0]["p_gcid"], chamadas[0]["p_nome"]) == ("1234567", "Ana")


def test_ouvintes_sao_avisados_quando_a_conexao_muda():
    vistos = []

    def ouvinte():
        vistos.append(1)

    conexao.ao_mudar(ouvinte)
    conexao.ao_mudar(ouvinte)                     # não duplica
    conexao.notificar_mudanca()
    assert vistos == [1]


# ---------------------------------------------------------------- execuções de limpeza (Toxi)
def test_execucao_inicia_incompleta_e_conclui_com_o_mesmo_id():
    from modulos.toxi import execucoes_equipe as ex

    enviados = []

    class Cli:
        def registrar_execucoes(self, lote):
            enviados.append(list(lote))

    e = ex.iniciar("22/10/2026", criar_cliente=Cli, sincrono=True)
    assert e["status"] == "incompleto" and e["dia"] == "2026-10-22"
    fim = ex.concluir(e, 30, True, criar_cliente=Cli, sincrono=True)
    assert fim["status"] == "completo" and fim["id"] == e["id"] and fim["numeros"] == {"total": 30} and fim["finalizada_em"]
    parcial = ex.concluir(e, 5, False, criar_cliente=Cli, sincrono=True)
    assert parcial["status"] == "incompleto" and "finalizada_em" not in parcial
    assert [l[0]["status"] for l in enviados] == ["incompleto", "completo", "incompleto"]
    assert ex.concluir(None, 1, True) is None


def test_execucao_sem_conexao_ou_com_erro_nao_atrapalha_o_robo():
    from modulos.toxi import execucoes_equipe as ex

    ex.iniciar("22/10/2026", criar_cliente=lambda: None, sincrono=True)

    class Quebra:
        def registrar_execucoes(self, lote):
            raise RuntimeError("tg_segredo")

    e = ex.iniciar("xx", criar_cliente=Quebra, sincrono=True)       # data inválida vira hoje; erro é engolido
    assert e["status"] == "incompleto" and len(e["dia"]) == 10
