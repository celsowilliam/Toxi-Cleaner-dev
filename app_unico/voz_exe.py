"""Voz do Smurf dentro do executável: o próprio `.exe`, num modo dedicado (`--voz-smurf`), tira a voz da demo.

Lista fechada:
- o modo não recebe script, módulo nem programa: só roda o `smurf._voz` EMBUTIDO em `_MEIPASS\\replay`;
- `trabalho` e o MP3 de saída têm de ficar dentro da pasta de trabalho do app; a demo tem de ser um `.dem` local;
- dos módulos do Replay só saem dois programas, por caminho absoluto: o ffmpeg embutido e o `taskkill` do Windows.
  Nada é procurado no PATH, na pasta atual ou em variável de ambiente.
Só vale se o build embutiu tudo (`disponivel()`); sem isso a voz continua desligada, com o aviso de sempre. Nada é baixado
nem instalado em tempo de execução. A transcrição (whisper) não faz parte disto.
"""
from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import os
import re
import subprocess
import sys
import types

from app_unico import replay_exe

OPCAO = "--voz-smurf"
PASTA_FFMPEG = "ffmpeg"
RESULTADO = "resultado.json"
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffmpeg_embutido() -> str:
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base, PASTA_FFMPEG, "ffmpeg.exe") if base else ""


def disponivel() -> bool:
    """No executável: o build trouxe o ffmpeg, o código de voz e as dependências? Só olha, não importa nem executa."""
    if not replay_exe.congelado() or not os.path.isfile(ffmpeg_embutido()):
        return False
    pasta = replay_exe.pasta_replay()
    if not all(os.path.isfile(os.path.join(pasta, f"{m}.py")) for m in replay_exe.MODULOS_VOZ):
        return False
    return all(importlib.util.find_spec(m) is not None for m in replay_exe.PACOTES_VOZ)


def _taskkill() -> str:
    import ctypes
    pasta = ctypes.create_unicode_buffer(260)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(pasta, len(pasta)):      # não confia em %SystemRoot%
        raise OSError("sem a pasta do sistema")
    return os.path.join(pasta.value, "taskkill.exe")


def _comando(args):
    if not isinstance(args, (list, tuple)) or not args:
        raise PermissionError("comando recusado")
    if args[0] == "ffmpeg":
        return [ffmpeg_embutido(), *args[1:]]
    if args[0] == "taskkill":
        return [_taskkill(), *args[1:]]
    raise PermissionError("programa fora da lista")


class SubprocessFechado(types.ModuleType):
    """O `subprocess` que os módulos do Replay enxergam no executável: só `run`, e só os programas da lista."""

    PIPE, STDOUT, DEVNULL = subprocess.PIPE, subprocess.STDOUT, subprocess.DEVNULL
    CREATE_NO_WINDOW = _SEM_JANELA
    CalledProcessError = subprocess.CalledProcessError

    def __init__(self):
        super().__init__("subprocess_fechado")

    def run(self, args, **kw):
        if set(kw) - {"input", "capture_output", "check", "timeout", "stdout", "stderr"}:     # nada de shell/executable/env
            raise PermissionError("opção recusada")
        if "input" not in kw:
            kw["stdin"] = subprocess.DEVNULL
        return subprocess.run(_comando(args), creationflags=_SEM_JANELA, **kw)


def _dentro(caminho: str, raiz: str) -> bool:
    real, raiz = os.path.normcase(os.path.realpath(caminho)), os.path.normcase(os.path.realpath(raiz))
    return real.startswith(raiz + os.sep)


def validar(args, raiz: str):
    """(demo, sid, trabalho, saida, nick) ou ValueError. `raiz` é a pasta de trabalho do app, calculada aqui e no filho."""
    if len(args) != 6 or args[0] != "voz":
        raise ValueError("argumentos")
    demo, sid, trabalho, saida, nick = args[1:]
    if not re.fullmatch(r"[0-9]{1,20}", sid):
        raise ValueError("sid")
    rede = demo.replace("/", "\\").startswith("\\\\")
    if rede or not os.path.isabs(demo) or not demo.lower().endswith(".dem") or not os.path.isfile(demo):
        raise ValueError("demo")
    if not (_dentro(trabalho, raiz) and _dentro(saida, raiz) and saida.lower().endswith(".mp3")):
        raise ValueError("fora_da_pasta")
    return demo, sid, trabalho, saida, nick


# ---------------------------------------------------------------- processo pai (o app)
def rodar(modulo, argumentos, cmp):
    """Substitui o `smurf._rodar_python`: abre o próprio exe no modo dedicado e lê o resultado do arquivo."""
    try:
        trabalho = validar(list(argumentos), modulo.PASTA)[2]
    except ValueError:
        return {"erro": "Falha ao tirar a voz: pedido recusado."}
    arquivo = os.path.join(trabalho, RESULTADO)
    os.makedirs(trabalho, exist_ok=True)
    if os.path.exists(arquivo):
        os.remove(arquivo)
    p = subprocess.Popen([sys.executable, OPCAO, *argumentos], cwd=os.path.dirname(sys.executable),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=_SEM_JANELA)
    with modulo.trava:
        modulo.atual["processo"] = p
    p.wait()
    with modulo.trava:
        modulo.atual["processo"] = None
    if cmp in modulo.parar:
        raise InterruptedError
    try:
        with open(arquivo, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"erro": replay_exe.AVISO_DEMO}


# ---------------------------------------------------------------- processo filho
def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(replay_exe.pasta_replay(), f"{nome}.py"))
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def filho(args) -> int:
    """`--voz-smurf voz <demo> <sid> <trabalho> <saida> <nick>`. Sem servidor, janela, mutex, log ou rede.

    Nada sobe daqui: no exe sem console, uma exceção solta abre uma janela de erro. O demoparser2 levanta `PanicException`
    (herda de `BaseException`, não de `Exception`) com demo truncada ou estranha, por isso o `except BaseException`."""
    try:
        return _filho(args)
    except BaseException:
        return 1


def _filho(args) -> int:
    if not disponivel():
        return 3
    from app_unico.secoes.smurf_voz import adaptador
    try:
        demo, sid, trabalho, saida, nick = validar(list(args), adaptador.pasta_trabalho())
    except ValueError:
        return 2
    try:
        pasta = replay_exe.pasta_replay()
        if pasta not in sys.path:
            sys.path.append(pasta)
        with adaptador.sem_trocar_o_popen():
            modulos = {n: _carregar(n) for n in replay_exe.MODULOS_VOZ_CARGA}
        fechado = SubprocessFechado()
        for nome in ("replay", "fala"):
            modulos[nome].subprocess = fechado
        # Um jogador só: threads bastam, e processos novos carregariam o Replay sem estas travas.
        modulos["replay"].concurrent = types.SimpleNamespace(
            futures=types.SimpleNamespace(ProcessPoolExecutor=concurrent.futures.ThreadPoolExecutor))
        resultado = modulos["smurf"]._voz(demo, sid, trabalho, saida, nick)
        if str(resultado.get("erro", "")).startswith("Falha ao ler a demo"):
            resultado = {"erro": replay_exe.AVISO_DEMO}
    except BaseException:
        resultado = {"erro": replay_exe.AVISO_DEMO}
    os.makedirs(trabalho, exist_ok=True)
    with open(os.path.join(trabalho, RESULTADO), "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False)
    return 0
