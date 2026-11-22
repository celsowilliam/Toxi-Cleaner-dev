"""Risco apontado pelo Cyber: o `pastas.py` do Replay troca `subprocess.Popen.__init__` no processo INTEIRO.
Prova de que o adaptador da seção smurf_voz isola isso: Playwright/Edge, asyncio e qualquer outro subprocesso do app seguem iguais.
Sem navegador logado: o Edge do teste é headless, com perfil temporário e só abre about:blank."""
import asyncio
import os
import subprocess
import sys
import textwrap

import pytest

from app_unico import config
from app_unico.secoes.smurf_voz import adaptador

REPLAY = adaptador.pasta_replay()
REPLAY_EXISTE = os.path.isfile(os.path.join(REPLAY, "smurf.py"))
RAIZ_WORKTREE = config.RAIZ_REPOSITORIO
NT = os.name == "nt"
pytestmark = pytest.mark.skipif(not REPLAY_EXISTE, reason="Replay GC não está ao lado do worktree")


def _purgar_modulos_do_replay():
    raiz = os.path.normcase(REPLAY) + os.sep
    for nome, mod in list(sys.modules.items()):
        arquivo = getattr(mod, "__file__", None) or ""
        if arquivo and os.path.normcase(os.path.abspath(arquivo)).startswith(raiz):
            sys.modules.pop(nome, None)


@pytest.fixture
def carregado(tmp_path, monkeypatch):
    """Carrega o smurf.py de verdade do zero (como na primeira rota do app) e guarda o estado do subprocess de antes."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    adaptador.definir_replay(None)
    _purgar_modulos_do_replay()
    antes = {"init": subprocess.Popen.__init__, "classe": subprocess.Popen, "run": subprocess.run,
             "marca": "_sem_janela" in vars(subprocess.Popen), "path": list(sys.path)}
    modulo = adaptador.replay()
    yield modulo, antes
    modulo.fila.clear()
    adaptador.definir_replay(None)
    _purgar_modulos_do_replay()
    sys.path[:] = antes["path"]


def _filho(codigo, tmp_path, extra_env=None):
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path / "Local"), "PYTHONIOENCODING": "utf-8", **(extra_env or {})}
    r = subprocess.run([sys.executable, "-c", textwrap.dedent(codigo)], cwd=RAIZ_WORKTREE, env=env, capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-500:]
    return r.stdout.strip()


# ---------------------------------------------------------------- o risco é real; o adaptador o neutraliza
def test_sem_isolamento_o_pastas_troca_o_popen_do_processo_inteiro(tmp_path):
    """Documenta o risco: importar o `pastas.py` direto muda o Popen de todo mundo (num processo à parte, sem contaminar este)."""
    saida = _filho(f"""
        import subprocess, sys
        orig = subprocess.Popen.__init__
        sys.path.insert(0, {REPLAY!r})
        import pastas
        print(subprocess.Popen.__init__ is not orig)
    """, tmp_path)
    assert saida == "True"


def test_com_o_adaptador_o_popen_do_processo_fica_intacto_em_processo_limpo(tmp_path):
    saida = _filho("""
        import subprocess
        from app_unico.secoes.smurf_voz import adaptador
        orig, classe, run = subprocess.Popen.__init__, subprocess.Popen, subprocess.run
        m = adaptador.replay()
        import sys
        print(subprocess.Popen.__init__ is orig, subprocess.Popen is classe, subprocess.run is run,
              "_sem_janela" in vars(subprocess.Popen), "pastas" in sys.modules, m.subprocess is not subprocess)
    """, tmp_path)
    assert saida == "True True True False True True"          # nada trocado, marca retirada, pastas importado, shim só no Replay


def test_popen_intacto_neste_processo_e_sem_marca(carregado):
    modulo, antes = carregado
    assert subprocess.Popen.__init__ is antes["init"] and subprocess.Popen is antes["classe"] and subprocess.run is antes["run"]
    assert ("_sem_janela" in vars(subprocess.Popen)) == antes["marca"]
    assert "pastas" in sys.modules                               # o Replay carregou de verdade
    assert not getattr(sys.modules["pastas"].subprocess.Popen, "_sem_janela", False) or not antes["marca"]


def test_carregar_duas_vezes_continua_intacto(carregado):
    _, antes = carregado
    adaptador.definir_replay(None)
    _purgar_modulos_do_replay()
    adaptador.replay()
    assert subprocess.Popen.__init__ is antes["init"] and "_sem_janela" not in vars(subprocess.Popen)


def test_erro_ao_importar_ainda_retira_a_marca(tmp_path, monkeypatch):
    """Se o import do Replay quebrar no meio, a marca e o Popen ficam como antes (o `finally` do isolamento)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    falso = tmp_path / "ReplayFalso"
    falso.mkdir()
    (falso / "smurf.py").write_text("import subprocess\nraise RuntimeError('quebrou')\n", encoding="utf-8")
    monkeypatch.setenv("APP_UNICO_REPLAY_DIR", str(falso))
    adaptador.definir_replay(None)
    orig = subprocess.Popen.__init__
    with pytest.raises(RuntimeError):
        adaptador._importar_replay()
    assert "_sem_janela" not in vars(subprocess.Popen) and subprocess.Popen.__init__ is orig
    sys.path[:] = [p for p in sys.path if p != str(falso.resolve())]


# ---------------------------------------------------------------- a janela escondida vale só para o Replay
def test_modulos_do_replay_usam_o_subprocess_sem_janela_e_o_resto_nao(carregado):
    modulo, _ = carregado
    assert modulo.subprocess is not subprocess and sys.modules["subprocess"] is subprocess
    assert modulo.subprocess.PIPE is subprocess.PIPE and modulo.subprocess.CalledProcessError is subprocess.CalledProcessError
    assert sys.modules["pastas"].subprocess is modulo.subprocess or sys.modules["pastas"].subprocess is subprocess
    import json, os as _os                                        # módulos comuns do app seguem com o de verdade
    assert getattr(json, "subprocess", None) is None and _os is os


@pytest.mark.skipif(not NT, reason="creationflags só existe no Windows")
def test_flag_de_sem_janela_so_nas_chamadas_do_replay(carregado, monkeypatch):
    modulo, _ = carregado
    vistos = []
    monkeypatch.setattr(subprocess.Popen, "__init__", lambda self, *a, **k: vistos.append(dict(k)))
    modulo.subprocess.Popen(["x"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    modulo.subprocess.Popen(["x"])
    subprocess.Popen(["x"])                                       # o resto do app
    subprocess.Popen(["x"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    assert vistos[0]["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    assert vistos[1]["creationflags"] == subprocess.CREATE_NO_WINDOW
    assert "creationflags" not in vistos[2] and vistos[3]["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP


@pytest.mark.skipif(not NT, reason="creationflags só existe no Windows")
def test_run_do_replay_ganha_a_flag_e_o_run_do_app_nao(carregado, monkeypatch):
    modulo, _ = carregado
    vistos = []
    real_run = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: vistos.append(dict(k)))
    modulo.subprocess.run(["x"], capture_output=True)
    subprocess.run(["x"], capture_output=True)
    monkeypatch.setattr(subprocess, "run", real_run)
    assert vistos[0]["creationflags"] == subprocess.CREATE_NO_WINDOW and "creationflags" not in vistos[1]


# ---------------------------------------------------------------- outros subprocessos do app seguem funcionando
def test_subprocessos_comuns_do_app_funcionam_depois_de_carregar_o_replay(carregado):
    r = subprocess.run([sys.executable, "-c", "print('ok')"], capture_output=True, text=True)
    assert r.stdout.strip() == "ok" and r.returncode == 0
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    p = subprocess.Popen([sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, creationflags=flags)
    assert p.communicate("abc")[0].strip() == "ABC"


def test_o_proprio_subprocess_do_replay_roda_o_extrator_e_devolve_a_saida(carregado):
    modulo, _ = carregado
    r = modulo.subprocess.run([sys.executable, "-c", "print('voz')"], capture_output=True, text=True)
    assert r.stdout.strip() == "voz"
    p = modulo.subprocess.Popen([sys.executable, "-c", "print('RESULTADO {}')"], stdout=subprocess.PIPE, text=True)
    assert p.stdout.read().startswith("RESULTADO") and p.wait() == 0


def test_asyncio_subprocess_como_o_playwright_inicia_o_driver(carregado):
    async def rodar():
        p = await asyncio.create_subprocess_exec(sys.executable, "-c", "print(2)", stdout=asyncio.subprocess.PIPE)
        saida, _ = await p.communicate()
        return saida.decode().strip(), p.returncode
    assert asyncio.run(rodar()) == ("2", 0)


def test_playwright_abre_o_edge_headless_depois_de_carregar_o_replay(carregado, tmp_path):
    """Abre o Edge sem login (perfil novo, headless, about:blank) pelo mesmo caminho do Garga (`channel="msedge"`)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        pw = sync_api.sync_playwright().start()
    except Exception as e:
        pytest.skip(f"Playwright não iniciou neste PC ({type(e).__name__})")
    try:
        try:
            contexto = pw.chromium.launch_persistent_context(str(tmp_path / "perfil_teste"), channel="msedge", headless=True, timeout=30000)
        except Exception as e:
            pytest.skip(f"Edge não abriu aqui ({type(e).__name__})")
        try:
            pagina = contexto.new_page()
            pagina.goto("about:blank")
            assert pagina.evaluate("1 + 1") == 2
        finally:
            contexto.close()
    finally:
        pw.stop()
