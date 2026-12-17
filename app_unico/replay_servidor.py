"""O servidor do Replay sobe e desce junto com o app: um software só (ordem do Celso, 30/11/2026).

- `iniciar()`: se alguém já escuta a porta do Replay, usa esse e não mexe nele. Senão sobe `replay_app.py --sem-tela` como
  filho OCULTO (pythonw, sem console e sem abrir o navegador).
- `religar()`: chamado quando uma tela não consegue conectar; sobe de novo se o nosso caiu ou se o de fora foi fechado.
- `encerrar()`: só fecha o que NÓS subimos. Com semana sendo extraída ou gravada na planilha, deixa terminar (oculto):
  matar no meio deixaria a planilha pela metade. Aberto o app de novo, ele reusa esse processo.

Fora do `__main__` nada aqui roda: sem `iniciar()`, `religar()` não faz nada. No executável o Replay não vai como servidor.
Log: só o fato e o tipo de erro.
"""
from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

from app_unico import replay_exe
from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import motor

log = logging.getLogger("app_unico.replay_servidor")

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ESPERA_ENTRE_TENTATIVAS_S = 20.0
PRAZO_PARA_SAIR_S = 8.0
_VARIAVEIS_DO_APP = ("PYTHONHOME", "PYTHONPATH", "__PYVENV_LAUNCHER__")      # confundiriam o Python do Replay

_trava = threading.Lock()
_processo = None
_ligado = False
_ultima = float("-inf")


def _porta_ocupada() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((motor.HOST, motor.porta())) == 0


def python_do_replay(pasta: str):
    """O mesmo Python que os atalhos do Replay usam: o `.venv` dele, o 3.11 do usuário, ou o `pythonw` do PATH."""
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    for caminho in (os.path.join(pasta, ".venv", "Scripts", "pythonw.exe"),
                    os.path.join(local, "Programs", "Python", "Python311", "pythonw.exe")):
        if os.path.isfile(caminho):
            return caminho
    return shutil.which("pythonw")


def _modo_fantasma() -> bool:
    """Modo Fantasma ligado nas Configurações (ligado se não der para ler: é o padrão do app)."""
    try:
        from app_unico.secoes.config_garga import api as config_garga
        return bool(config_garga._visao(config_garga._prefs())["invisivel"])
    except Exception:
        return True


def _subir() -> bool:
    global _processo, _ultima
    with _trava:
        if (_processo is not None and _processo.poll() is None) or _porta_ocupada():
            return True
        if time.monotonic() - _ultima < ESPERA_ENTRE_TENTATIVAS_S:
            return False
        _ultima = time.monotonic()
        if replay_exe.congelado():
            # Caminho FIXO dentro do pacote (nunca de variável de ambiente nem de argumento): <pasta do app>\replay_exe\ReplayGC.exe
            pasta = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "replay_exe")
            programa = os.path.join(pasta, "ReplayGC.exe")
            comando = [programa, "--sem-tela"]
            if not os.path.isfile(programa):
                log.warning("Replay não vem neste pacote (replay_exe ausente)")
                return False
        else:
            pasta = replay_exe.pasta_replay()
            programa = os.path.join(pasta, "replay_app.py")
            python = python_do_replay(pasta)
            if not python or not os.path.isfile(programa):
                log.warning("Replay não pôde ser iniciado (programa ou Python ausente)")
                return False
            comando = [python, programa, "--sem-tela"]
        ambiente = {k: v for k, v in os.environ.items() if k not in _VARIAVEIS_DO_APP and not k.startswith(("_PYI", "_MEI"))}
        ambiente["TOXI_FANTASMA"] = "1" if _modo_fantasma() else "0"      # a janela do Chrome do Replay abre fora da tela, salvo para entrar
        try:
            _processo = subprocess.Popen(
                comando, cwd=pasta, env=ambiente, creationflags=SEM_JANELA,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        except OSError as e:
            log.warning("Replay não iniciou (%s)", type(e).__name__)
            return False
        log.info("Replay iniciado pelo app")
        return True


def iniciar() -> None:
    """Na abertura, em segundo plano: a janela não espera o Replay carregar."""
    global _ligado
    _ligado = True
    motor.ao_nao_conectar = religar
    threading.Thread(target=_subir, daemon=True, name="replay-servidor").start()


def religar() -> None:
    if _ligado:
        _subir()


def _no_meio_de_uma_semana() -> bool:
    estado = motor.estado()
    itens = [estado.get("atual"), *estado.get("fila", [])]
    return any(isinstance(i, dict) and str(i.get("id", "")).startswith("Semana") for i in itens)


def encerrar() -> None:
    global _processo, _ligado
    _ligado = False
    motor.ao_nao_conectar = None
    with _trava:
        p, _processo = _processo, None
    if p is None or p.poll() is not None:
        return
    try:
        if _no_meio_de_uma_semana():
            log.info("Replay segue aberto, oculto: há uma semana em andamento")
            return
        motor.sair()                          # o próprio Replay encerra os filhos dele antes de sair
        p.wait(PRAZO_PARA_SAIR_S)
        return
    except (ErroDeRota, subprocess.TimeoutExpired, OSError) as e:
        log.warning("Replay não saiu sozinho (%s)", type(e).__name__)
    try:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=SEM_JANELA,
                       timeout=PRAZO_PARA_SAIR_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("não consegui encerrar o Replay (%s)", type(e).__name__)
