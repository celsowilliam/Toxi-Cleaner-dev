"""O Replay sobe e desce com o app, oculto; nada abre console; nenhuma tela manda abrir atalho."""
import os
import subprocess
from types import SimpleNamespace

import pytest

from app_unico import replay_servidor as rs
from app_unico import sem_console
from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import motor

INICIAR = rs.iniciar            # guardados antes de a fixture do conftest trocar
APLICAR = sem_console.aplicar
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Processo:
    def __init__(self, args, **kw):
        self.args, self.kw, self.pid, self.vivo = args, kw, 4242, True

    def poll(self):
        return None if self.vivo else 0

    def wait(self, prazo=None):
        if self.vivo:
            raise subprocess.TimeoutExpired("x", prazo)
        return 0


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    (tmp_path / "replay_app.py").write_text("", encoding="utf-8")
    m = SimpleNamespace(criados=[], mortos=[], saiu=[], ocupada=False, estado={"atual": None, "fila": []})

    def popen(args, **kw):
        m.criados.append(Processo(args, **kw))
        return m.criados[-1]

    def sair():
        m.saiu.append(True)
        for p in m.criados:
            p.vivo = False

    monkeypatch.setattr(rs.subprocess, "Popen", popen)
    monkeypatch.setattr(rs.subprocess, "run", lambda args, **kw: m.mortos.append((args, kw)))
    monkeypatch.setattr(rs, "_porta_ocupada", lambda: m.ocupada)
    monkeypatch.setattr(rs, "python_do_replay", lambda pasta: "pythonw.exe")
    monkeypatch.setattr(rs.replay_exe, "pasta_replay", lambda: str(tmp_path))
    monkeypatch.setattr(rs.threading, "Thread", lambda target, **kw: SimpleNamespace(start=target))
    monkeypatch.setattr(motor, "sair", sair)
    monkeypatch.setattr(motor, "estado", lambda: m.estado)
    monkeypatch.setattr(motor, "ao_nao_conectar", None)
    for nome, valor in (("_processo", None), ("_ligado", False), ("_ultima", float("-inf"))):
        monkeypatch.setattr(rs, nome, valor)
    return m


def test_sobe_oculto_sem_navegador_e_fecha_junto(mundo, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "x")
    INICIAR()
    [p] = mundo.criados
    assert p.args[0] == "pythonw.exe" and p.args[1].endswith("replay_app.py") and p.args[2] == "--sem-tela"
    assert p.kw["creationflags"] == rs.SEM_JANELA and p.kw["stdout"] == subprocess.DEVNULL
    assert "PYTHONPATH" not in p.kw["env"]
    rs.encerrar()
    assert mundo.saiu == [True] and mundo.mortos == []


def test_replay_ja_aberto_e_usado_e_nunca_fechado(mundo):
    mundo.ocupada = True
    INICIAR()
    rs.encerrar()
    assert mundo.criados == [] and mundo.saiu == [] and mundo.mortos == []


@pytest.mark.parametrize("onde", ["atual", "fila"])
def test_semana_em_andamento_nao_e_morta(mundo, onde):
    INICIAR()
    item = {"id": "Semana 2_11"}
    mundo.estado = {"atual": item, "fila": []} if onde == "atual" else {"atual": None, "fila": [item]}
    rs.encerrar()
    assert mundo.saiu == [] and mundo.mortos == [] and mundo.criados[0].vivo


def test_se_nao_sair_sozinho_e_encerrado_sem_janela(mundo, monkeypatch):
    INICIAR()

    def falha():
        raise ErroDeRota(502, "motor_sem_resposta")

    monkeypatch.setattr(motor, "sair", falha)
    rs.encerrar()
    [(args, kw)] = mundo.mortos
    assert args[:3] == ["taskkill", "/PID", "4242"] and kw["creationflags"] == rs.SEM_JANELA


def test_tela_sem_conexao_religa_so_com_o_app_aberto_e_com_intervalo(mundo, monkeypatch):
    rs.religar()
    assert mundo.criados == []
    relogio = [100.0]
    monkeypatch.setattr(rs.time, "monotonic", lambda: relogio[0])
    INICIAR()
    mundo.criados[0].vivo = False
    assert motor._fechado().codigo == "replay_fechado" and len(mundo.criados) == 1      # cedo demais
    relogio[0] += rs.ESPERA_ENTRE_TENTATIVAS_S + 1
    motor._fechado()
    assert len(mundo.criados) == 2
    rs.encerrar()
    motor._fechado()
    assert len(mundo.criados) == 2


def test_no_executavel_ou_sem_python_nao_inicia(mundo, monkeypatch):
    monkeypatch.setattr(rs, "python_do_replay", lambda pasta: None)
    INICIAR()
    assert mundo.criados == []


@pytest.mark.skipif(os.name != "nt", reason="Windows")
def test_todo_filho_nasce_sem_janela_e_aplicar_duas_vezes_nao_empilha(monkeypatch):
    vistos = []
    monkeypatch.setattr(subprocess.Popen, "__init__", lambda self, *a, **k: vistos.append(k.get("creationflags")))
    monkeypatch.setattr(subprocess.Popen, "_sem_janela", False, raising=False)
    assert APLICAR() is True and APLICAR() is False
    subprocess.Popen(["x"])
    subprocess.Popen(["x"], creationflags=0x200)
    assert vistos == [sem_console.CREATE_NO_WINDOW, 0x200 | sem_console.CREATE_NO_WINDOW]


def test_nenhuma_tela_manda_abrir_pelo_atalho():
    achados = []
    for base, _, nomes in os.walk(os.path.join(RAIZ, "web", "app-unico", "src")):
        for nome in nomes:
            with open(os.path.join(base, nome), encoding="utf-8") as f:
                if "pelo atalho" in f.read():
                    achados.append(nome)
    assert achados == []


def test_pelo_codigo_os_dados_sao_os_do_toxibot_ao_lado(monkeypatch, tmp_path):
    from app_unico import __main__ as principal
    from modulos.toxi import caminhos
    monkeypatch.setattr(caminhos, "_pasta_fixa", None)
    monkeypatch.setattr(principal, "PASTA_DO_CLASSICO", str(tmp_path))
    assert principal.apontar_dados_do_codigo() == "nao_se_aplica" and caminhos.raiz_dados() == caminhos.RAIZ_PROJETO
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert principal.apontar_dados_do_codigo() == "ok"
    assert os.path.samefile(caminhos.raiz_dados(), tmp_path) and principal.pode_agir("ok")


def test_a_janela_usa_o_icone_do_app(monkeypatch, tmp_path):
    import sys

    from app_unico import casca, config
    usado = {}
    falso = SimpleNamespace(create_window=lambda *a, **k: None, start=lambda **k: usado.update(k))
    monkeypatch.setitem(sys.modules, "webview", falso)
    monkeypatch.setattr(config, "pasta_dados", lambda: str(tmp_path))
    monkeypatch.setattr(casca, "identificar_na_barra", lambda: usado.update(barra=True))
    casca.Casca().abrir("http://x")
    assert usado["icon"] == config.ICONE and os.path.isfile(config.ICONE) and usado["barra"] is True

