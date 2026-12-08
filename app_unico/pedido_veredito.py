"""O "Gerar prova e abrir veredito" do replay (aberto no navegador) chega aqui: o app vem para a frente e a tela abre.

Uma linha de execução pergunta ao Replay deste PC a cada segundo (no Python, porque o navegador embutido atrasa
temporizadores de janela minimizada). Perguntar é o que diz ao Replay que o app está aberto. Só lê e mostra: nada é salvo.
"""
from __future__ import annotations

import ctypes
import http.client
import json
import re
import sys
import threading

from app_unico import config
from app_unico.secoes.replay import motor

ESPERA_S = 1.0
_ALVO = re.compile(r"[0-9]{5,12}:[0-9]{1,12}")
_trava = threading.Lock()
_pedido = None
_numero = 0


def perguntar():
    """O pedido novo do Replay, ou None (fechado, versão antiga, resposta estranha)."""
    con = http.client.HTTPConnection(motor.HOST, motor.porta(), timeout=3)
    try:
        con.request("GET", "/api/app/pedido", headers={"X-App-Unico": "1"})
        r = con.getresponse()
        if r.status != 200:
            return None
        p = json.loads(r.read(4096)).get("pedido")
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        return None
    finally:
        con.close()
    if isinstance(p, dict) and p.get("acao") in ("abrir", "ver") and _ALVO.fullmatch(str(p.get("alvo", ""))):
        return {"acao": p["acao"], "alvo": p["alvo"]}
    return None


def guardar(p) -> None:
    global _pedido, _numero
    with _trava:
        _numero += 1
        _pedido = {**p, "n": _numero}


def tirar():
    """Entregue à tela uma vez só."""
    global _pedido
    with _trava:
        p, _pedido = _pedido, None
    return p


def trazer_para_frente(titulo: str = config.TITULO_JANELA) -> None:
    if sys.platform != "win32":
        return
    u = ctypes.windll.user32
    janela = u.FindWindowW(None, titulo)
    if not janela:
        return
    if u.IsIconic(janela):
        u.ShowWindow(janela, 9)                       # restaurar só se minimizada: maximizada continua maximizada
    for ordem in (-1, -2):                            # topo e solta: o Windows nem sempre deixa só pedir o foco
        u.SetWindowPos(janela, ctypes.c_void_p(ordem), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
    u.SetForegroundWindow(janela)


def uma_volta() -> bool:
    p = perguntar()
    if p:
        guardar(p)
        trazer_para_frente()
    return bool(p)


def iniciar() -> threading.Event:
    parar = threading.Event()

    def laco():
        while not parar.wait(ESPERA_S):
            try:
                uma_volta()
            except Exception:                         # a linha não pode morrer por causa da janela
                pass

    threading.Thread(target=laco, name="pedido-veredito", daemon=True).start()
    return parar
