"""A conclusão de cada report respondido pelo app: número, resultado, punição por letra, quem e quando. SEM nome nem ID
de jogador. Guardada neste PC e, com a equipe conectada, compartilhada (migration 0010). Sem a tabela, sem internet ou
sem equipe, fica só local e tenta de novo depois: nada aqui levanta erro nem segura a ação.
"""
import json
import logging
import os
import re
import threading
import time

from app_unico import config, guardados

log = logging.getLogger("app_unico.conclusoes")

DIAS = 120
INTERVALO_S = 60            # a nuvem é consultada no máximo uma vez neste tempo
_agora = time.time
_trava = threading.RLock()
_pasta = None               # teste troca; None = %LOCALAPPDATA%\ToxiGarga
_criar_cliente = None       # teste troca; None = o cliente da equipe deste PC
_ultima = 0.0
_PUNICAO = re.compile(r"(?:[A-F]: (?:C[1-5]|Ban|Alerta)(?:; )?){0,6}")


def _arquivo() -> str:
    pasta = _pasta or config.pasta_dados()
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, "conclusoes.json")


def _ler() -> dict:
    try:
        with open(_arquivo(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(d: dict) -> None:
    arq = _arquivo()
    limite = _agora() - DIAS * 86400
    with open(arq + ".tmp", "w", encoding="utf-8") as f:
        json.dump({n: v for n, v in d.items() if v.get("quando", 0) >= limite}, f, ensure_ascii=False)
    os.replace(arq + ".tmp", arq)


def _valida(numero, v) -> bool:
    return (isinstance(numero, str) and numero.isdigit() and len(numero) <= 12 and isinstance(v, dict)
            and v.get("resultado") and len(str(v["resultado"])) <= 60 and bool(_PUNICAO.fullmatch(str(v.get("punicao", "")))))


def registrar(numero: str, resultado: str, punicao: str, por: str) -> None:
    """Chamada depois de a ação gravar no site. O detalhe do report sai do cache: não há mais o que fazer nele."""
    try:
        v = {"resultado": resultado, "punicao": punicao, "por": " ".join(str(por).split())[:80],
             "quando": _agora(), "enviada": False}
        if not _valida(str(numero), v):
            return
        with _trava:
            d = _ler()
            d[str(numero)] = v
            _gravar(d)
        guardados.apagar(numero)
    except Exception as erro:
        log.warning("não registrei a conclusão (%s)", type(erro).__name__)
        return
    sincronizar_ao_fundo(forcar=True)


def sincronizar() -> None:
    """Envia o que este PC ainda não enviou e baixa o da equipe."""
    try:
        if _criar_cliente is not None:
            cliente = _criar_cliente()
        else:
            from toxigarga_core.history import conexao
            cliente = conexao.cliente_equipe()
        if cliente is None:
            return
        with _trava:
            faltam = {n: v for n, v in _ler().items() if not v.get("enviada") and not v.get("da_equipe")}
        if faltam:
            cliente.registrar_conclusoes([{"report_id": n, "resultado": v["resultado"], "punicao": v["punicao"],
                                           "concluido_em": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(v["quando"]))}
                                          for n, v in list(faltam.items())[:200]])
        linhas = cliente.ler_conclusoes(DIAS)
        with _trava:
            d = _ler()
            for n in list(faltam)[:200]:
                if n in d:
                    d[n]["enviada"] = True
            for l in linhas:
                n = str(l.get("report_id") or "")
                v = {"resultado": str(l.get("resultado") or ""), "punicao": str(l.get("punicao") or ""),
                     "por": str(l.get("por") or "")[:80], "quando": float(l.get("quando") or 0), "da_equipe": True}
                if _valida(n, v) and (n not in d or d[n].get("quando", 0) < v["quando"]):
                    d[n] = v
                    guardados.apagar(n)
            _gravar(d)
    except Exception as erro:               # sem a 0010 no servidor cai aqui: fica local
        log.info("conclusões ficaram só neste PC (%s)", type(erro).__name__)


def sincronizar_ao_fundo(forcar: bool = False) -> None:
    global _ultima
    with _trava:
        if not forcar and _agora() - _ultima < INTERVALO_S:
            return
        _ultima = _agora()
    threading.Thread(target=sincronizar, daemon=True, name="conclusoes").start()


def de(numeros) -> dict:
    """{número: {resultado, punicao, por, quando "dd/mm HH:MM"}} dos concluídos entre `numeros`."""
    sincronizar_ao_fundo()
    with _trava:
        d = _ler()
    return {str(n): {"resultado": d[str(n)]["resultado"], "punicao": d[str(n)].get("punicao", ""),
                     "por": d[str(n)].get("por", ""),
                     "quando": time.strftime("%d/%m %H:%M", time.localtime(d[str(n)]["quando"]))}
            for n in numeros if str(n) in d}
