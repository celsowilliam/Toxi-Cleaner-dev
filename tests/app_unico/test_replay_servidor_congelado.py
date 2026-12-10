"""No executável o Replay sobe só de <pasta do app>\\replay_exe\\ReplayGC.exe, caminho fixo; sem ele, não sobe (sem erro)."""
import sys

from app_unico import replay_servidor as rs


def _preparar(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ToxiUnico.exe"))
    monkeypatch.setattr(rs, "_porta_ocupada", lambda: False)
    monkeypatch.setattr(rs, "_processo", None)
    monkeypatch.setattr(rs, "_ultima", float("-inf"))
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "x")
    monkeypatch.setenv("APP_UNICO_REPLAY_DIR", str(tmp_path / "outro"))


def test_sem_replay_exe_no_pacote_nao_sobe(monkeypatch, tmp_path):
    _preparar(monkeypatch, tmp_path)
    chamadas = []
    monkeypatch.setattr(rs.subprocess, "Popen", lambda *a, **k: chamadas.append(a))
    assert rs._subir() is False
    assert chamadas == []


def test_sobe_o_exe_fixo_sem_ambiente_do_pyinstaller(monkeypatch, tmp_path):
    _preparar(monkeypatch, tmp_path)
    pasta = tmp_path / "replay_exe"
    pasta.mkdir()
    (pasta / "ReplayGC.exe").write_bytes(b"x")
    chamadas = []

    class P:
        def poll(self):
            return None

    monkeypatch.setattr(rs.subprocess, "Popen", lambda cmd, **k: chamadas.append((cmd, k)) or P())
    assert rs._subir() is True
    cmd, k = chamadas[0]
    assert cmd == [str(pasta / "ReplayGC.exe"), "--sem-tela"]
    assert k["cwd"] == str(pasta)
    assert not any(n.startswith("_PYI") for n in k["env"])
