"""Modo de voz do executável (`app_unico.voz_exe`): lista fechada. Só pastas e arquivos falsos; nada é executado."""
import json
import os
import sys
import threading

import pytest

from app_unico import __main__ as principal
from app_unico import replay_exe, voz_exe
from app_unico.secoes.smurf_voz import adaptador
from app_unico.secoes.smurf_voz import api as voz_api

REPLAY = replay_exe.pasta_replay_padrao()


@pytest.fixture
def exe(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "pacote"), raising=False)
    return tmp_path / "pacote"


def _montar_pacote(pacote, monkeypatch):
    os.makedirs(pacote / "ffmpeg")
    os.makedirs(pacote / "replay")
    (pacote / "ffmpeg" / "ffmpeg.exe").write_bytes(b"x")
    for m in replay_exe.MODULOS_VOZ:
        (pacote / "replay" / f"{m}.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(voz_exe.importlib.util, "find_spec", lambda m: object())


def _pedido(tmp_path):
    raiz = tmp_path / "trabalho_app"
    demo = tmp_path / "x.dem"
    demo.write_bytes(b"x")
    os.makedirs(raiz)
    return str(raiz), ["voz", str(demo), "7656119", str(raiz / "c" / "t"), str(raiz / "c" / "1.mp3"), "nick"]


def test_disponivel_so_com_tudo_embutido(exe, monkeypatch):
    assert not voz_exe.disponivel()
    _montar_pacote(exe, monkeypatch)
    assert voz_exe.disponivel()
    os.remove(exe / "replay" / "fala.py")
    assert not voz_exe.disponivel()


def test_fora_do_exe_nunca_esta_disponivel_nem_roda_o_modo(monkeypatch):
    monkeypatch.setattr(voz_exe, "filho", lambda a: pytest.fail("rodou o modo fora do exe"))
    assert not voz_exe.disponivel()
    assert principal.main([voz_exe.OPCAO, "voz"]) == 2


def test_no_exe_o_modo_sai_antes_de_abrir_o_app(exe, monkeypatch):
    recebido = []
    monkeypatch.setattr(voz_exe, "filho", lambda a: recebido.append(a) or 0)
    monkeypatch.setattr(principal, "InstanciaUnica", lambda: pytest.fail("abriu o app"))
    assert principal.main([voz_exe.OPCAO, "voz", "a"]) == 0 and recebido == [["voz", "a"]]


@pytest.mark.parametrize("programa", ["python", "cmd", "C:\\x\\ffmpeg.exe", ".\\ffmpeg", "ffprobe", "powershell"])
def test_so_os_programas_da_lista(exe, monkeypatch, programa):
    monkeypatch.setattr(voz_exe.subprocess, "run", lambda *a, **k: pytest.fail("executou"))
    with pytest.raises(PermissionError):
        voz_exe.SubprocessFechado().run([programa, "-version"])


@pytest.mark.parametrize("opcao", [{"shell": True}, {"executable": "x.exe"}, {"env": {}}, {"cwd": "x"}])
def test_opcoes_que_trocariam_o_programa_sao_recusadas(exe, monkeypatch, opcao):
    monkeypatch.setattr(voz_exe.subprocess, "run", lambda *a, **k: pytest.fail("executou"))
    with pytest.raises(PermissionError):
        voz_exe.SubprocessFechado().run(["ffmpeg"], **opcao)


def test_comando_em_texto_e_popen_nao_existem(exe):
    fechado = voz_exe.SubprocessFechado()
    with pytest.raises(PermissionError):
        fechado.run("ffmpeg -version")
    assert not hasattr(fechado, "Popen") and not hasattr(fechado, "call")


def test_ffmpeg_e_taskkill_vao_por_caminho_absoluto_sem_olhar_o_ambiente(exe, monkeypatch):
    monkeypatch.setenv("PATH", str(exe / "hostil"))
    monkeypatch.setenv("SystemRoot", str(exe / "hostil"))
    chamadas = []
    monkeypatch.setattr(voz_exe.subprocess, "run", lambda a, **k: chamadas.append(a))
    fechado = voz_exe.SubprocessFechado()
    fechado.run(["ffmpeg", "-y"])
    assert chamadas[0] == [os.path.join(str(exe), "ffmpeg", "ffmpeg.exe"), "-y"]
    if os.name == "nt":
        fechado.run(["taskkill", "/PID", "1"])
        assert os.path.isabs(chamadas[1][0]) and "hostil" not in chamadas[1][0] and os.path.isfile(chamadas[1][0])


def test_pedido_valido_passa(tmp_path):
    raiz, args = _pedido(tmp_path)
    assert voz_exe.validar(args, raiz)[1] == "7656119"


@pytest.mark.parametrize("posicao,valor", [
    (0, "outro"), (1, "relativa.dem"), (1, "\\\\servidor\\p\\x.dem"), (2, "76a"), (2, "../1"),
    (3, "{fora}"), (3, "{raiz}\\..\\fora"), (4, "{fora}.mp3"), (4, "{raiz}\\c\\x.py"),
])
def test_pedido_fora_da_lista_e_recusado(tmp_path, posicao, valor):
    raiz, args = _pedido(tmp_path)
    args[posicao] = valor.replace("{raiz}", raiz).replace("{fora}", str(tmp_path / "fora"))
    with pytest.raises(ValueError):
        voz_exe.validar(args, raiz)


def test_demo_tem_de_ser_dem_existente(tmp_path):
    raiz, args = _pedido(tmp_path)
    codigo = tmp_path / "x.py"
    codigo.write_text("", encoding="utf-8")
    for demo in (str(codigo), str(tmp_path / "nao_existe.dem")):
        with pytest.raises(ValueError):
            voz_exe.validar(args[:1] + [demo] + args[2:], raiz)


def test_o_pai_abre_so_o_proprio_exe_no_modo_dedicado(exe, monkeypatch, tmp_path):
    raiz, args = _pedido(tmp_path)
    abertos = []

    class Falso:
        returncode = 0

        def __init__(self, comando, **kw):
            abertos.append((comando, kw))

        def wait(self):
            with open(os.path.join(args[3], voz_exe.RESULTADO), "w", encoding="utf-8") as f:
                f.write('{"segundos": 2}')

    modulo = type("M", (), {"PASTA": raiz, "trava": threading.RLock(), "atual": {}, "parar": set()})()
    monkeypatch.setattr(voz_exe.subprocess, "Popen", Falso)
    assert voz_exe.rodar(modulo, args, "c") == {"segundos": 2}
    assert abertos[0][0] == [sys.executable, voz_exe.OPCAO, *args] and "shell" not in abertos[0][1]
    abertos.clear()
    assert "erro" in voz_exe.rodar(modulo, args[:3] + [str(tmp_path / "fora")] + args[4:], "c") and not abertos


def test_com_a_voz_embutida_o_adaptador_usa_o_modo_e_fecha_o_subprocess(exe, monkeypatch):
    _montar_pacote(exe, monkeypatch)
    modulo = type("M", (), {})()
    monkeypatch.setattr(voz_exe, "rodar", lambda m, a, c: {"ok": (m is modulo, a, c)})
    adaptador.travar_no_exe(modulo)
    assert modulo._rodar_python(["voz"], "c") == {"ok": (True, ["voz"], "c")}
    assert isinstance(modulo.subprocess, voz_exe.SubprocessFechado)


# ---------------------------------------------------------------- build
def test_sem_a_variavel_o_build_fica_como_antes():
    assert replay_exe.voz(REPLAY, None) == ([], [], [], [])


def test_build_recusa_ffmpeg_errado_ou_dependencia_faltando(tmp_path, monkeypatch):
    outro = tmp_path / "python.exe"
    outro.write_bytes(b"x")
    for caminho in (str(outro), str(tmp_path / "ffmpeg.exe")):
        with pytest.raises(FileNotFoundError):
            replay_exe.voz(REPLAY, caminho)
    certo = tmp_path / "ffmpeg.exe"
    certo.write_bytes(b"x")
    monkeypatch.setattr(replay_exe.importlib.util, "find_spec", lambda m: None if m == "numpy" else object())
    with pytest.raises(ModuleNotFoundError):
        replay_exe.voz(REPLAY, str(certo))


@pytest.mark.skipif(not os.path.isfile(os.path.join(REPLAY, "smurf.py")), reason="Replay GC não está ao lado do worktree")
def test_build_com_voz_leva_a_lista_fechada(tmp_path, monkeypatch):
    certo = tmp_path / "ffmpeg.exe"
    certo.write_bytes(b"x")
    monkeypatch.setattr(replay_exe.importlib.util, "find_spec", lambda m: object())
    dados, bins, imports, pacotes = replay_exe.voz(REPLAY, str(certo))
    assert sorted(os.path.basename(o) for o, _ in dados) == ["conferencia.py", "fala.py", "replay.py"]
    assert bins == [(os.path.realpath(str(certo)), "ffmpeg")] and {"statistics", "bisect"} <= set(imports)
    assert "faster_whisper" not in pacotes


def test_sem_o_ffmpeg_embutido_a_voz_fica_desligada(exe, monkeypatch):
    _montar_pacote(exe, monkeypatch)
    os.remove(exe / "ffmpeg" / "ffmpeg.exe")
    assert not voz_exe.disponivel()


class _Panico(BaseException):
    """Como a `pyo3_runtime.PanicException` do demoparser2: não herda de `Exception`."""


def _preparar_filho(exe, monkeypatch, tmp_path, carregar):
    _montar_pacote(exe, monkeypatch)
    raiz, args = _pedido(tmp_path)
    monkeypatch.setattr(adaptador, "pasta_trabalho", lambda: raiz)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(voz_exe, "_carregar", carregar)
    return args


def _estoura(*_a, **_k):
    raise _Panico("range end index 16 out of range for slice of length 14")


@pytest.mark.parametrize("onde", ["ao_ler_a_demo", "ao_carregar"])
def test_panico_do_demoparser_vira_voz_indisponivel(exe, monkeypatch, tmp_path, onde):
    def carregar(nome):
        if onde == "ao_carregar":
            _estoura()
        return type("M", (), {"_voz": staticmethod(_estoura)})()

    args = _preparar_filho(exe, monkeypatch, tmp_path, carregar)
    assert voz_exe.filho(args) == 0
    with open(os.path.join(args[3], voz_exe.RESULTADO), encoding="utf-8") as f:
        assert json.load(f) == {"erro": replay_exe.AVISO_DEMO}


def test_nada_sobe_do_filho_nem_ao_gravar_o_resultado(exe, monkeypatch, tmp_path):
    args = _preparar_filho(exe, monkeypatch, tmp_path, lambda n: type("M", (), {"_voz": staticmethod(_estoura)})())
    monkeypatch.setattr(voz_exe.json, "dump", _estoura)
    assert voz_exe.filho(args) == 1


def test_filho_que_morre_sem_resultado_e_o_aviso_chega_a_tela(exe, monkeypatch, tmp_path):
    raiz, args = _pedido(tmp_path)

    class Morto:
        returncode = 3221226505

        def __init__(self, *a, **k):
            pass

        def wait(self):
            pass

    modulo = type("M", (), {"PASTA": raiz, "trava": threading.RLock(), "atual": {}, "parar": set()})()
    monkeypatch.setattr(voz_exe.subprocess, "Popen", Morto)
    resultado = voz_exe.rodar(modulo, args, "c")
    assert resultado == {"erro": replay_exe.AVISO_DEMO}
    saida = voz_api._visao_partida(None, {"lobby": "1", "estado": "erro", "msg": resultado["erro"]}, 0)
    assert (saida["codigo"], saida["msg"]) == ("voz_indisponivel", replay_exe.AVISO_DEMO)
