"""Reserva de porta (A4): 8770 fixa; ocupada, 8772 fixa; nunca porta sorteada."""
from __future__ import annotations

import socket
import subprocess
from typing import Callable, Optional, Tuple

from . import config


class PortaIndisponivel(RuntimeError):
    pass


def porta_livre(porta: int, host: str = config.HOST) -> bool:
    """Tenta ocupar a porta de verdade (sem reuso), para não subir em cima de outro dono."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind((host, porta))
        return True
    except OSError:
        return False
    finally:
        s.close()


def quem_ocupa(porta: int) -> Optional[Tuple[int, str]]:
    """(pid, nome do programa) de quem escuta na porta, se der para saber. Só o nome do executável, nada mais."""
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        saida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=8,
                               creationflags=flags).stdout
        pid = None
        for linha in saida.splitlines():
            partes = linha.split()
            if len(partes) >= 5 and partes[3].upper() == "LISTENING" and partes[1].endswith(f":{porta}"):
                pid = int(partes[4])
                break
        if pid is None:
            return None
        lista = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                               timeout=8, creationflags=flags).stdout.strip()
        nome = lista.split('","')[0].strip('"') if lista.startswith('"') else "desconhecido"
        return pid, nome
    except Exception:
        return None


def escolher_porta(livre: Callable[[int], bool] = porta_livre,
                   ocupante: Callable[[int], Optional[Tuple[int, str]]] = quem_ocupa) -> Tuple[int, Optional[str]]:
    """(porta, aviso). 8770 livre: sem aviso. 8770 ocupada: 8772 com aviso de quem ocupa e de que a sessão de tela recomeça.
    As duas ocupadas: PortaIndisponivel (o app não abre em outra porta)."""
    if livre(config.PORTA_PADRAO):
        return config.PORTA_PADRAO, None
    quem = ocupante(config.PORTA_PADRAO)
    detalhe = f" por {quem[1]} (pid {quem[0]})" if quem else ""
    if livre(config.PORTA_RESERVA):
        return config.PORTA_RESERVA, (f"A porta {config.PORTA_PADRAO} está ocupada{detalhe}. Usando a reserva "
                                      f"{config.PORTA_RESERVA}: a sessão de tela recomeça (a origem mudou).")
    raise PortaIndisponivel(f"As portas {config.PORTA_PADRAO} e {config.PORTA_RESERVA} estão ocupadas{detalhe}.")
