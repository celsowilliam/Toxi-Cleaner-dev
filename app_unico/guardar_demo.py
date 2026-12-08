"""Demo de quem levou BAN por toxicidade: sai da pasta do Replay GC e vai para a pasta escolhida NESTE PC.

Configuração local, fora do git: `%LOCALAPPDATA%\\ToxiGarga\\guardar_demo.json` = {"destino": "C:\\...\\planilha_toxi"}.
Sem ela, nada acontece. Roda depois do ban confirmado, em segundo plano: nada aqui muda, desfaz ou repete a punição.
Mover com segurança: copia para um arquivo parcial, confere tamanho e conteúdo, dá o nome final sem sobrescrever e só então
tira a original. Falhou em qualquer ponto, a original fica. Demo que a fila do Replay está usando espera.
Log: só o estado e o tipo do erro.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import shutil
import threading
import time
import urllib.error
import urllib.request

from app_unico import config

log = logging.getLogger("app_unico.guardar_demo")

ESPERA_FILA_S, TENTATIVAS_FILA = 60, 30
ESTADO_REPLAY = "http://127.0.0.1:8771/api/estado"
_trava = threading.Lock()
_andamento: dict = {}                       # partida -> {"partida", "estado", "motivo", "hora"}


def destino() -> str:
    """"" = este PC não guarda demos."""
    try:
        with open(os.path.join(config.pasta_dados(), "guardar_demo.json"), encoding="utf-8-sig") as f:
            pasta = json.load(f).get("destino", "")
        return pasta if isinstance(pasta, str) and os.path.isabs(pasta) else ""
    except Exception:
        return ""


def andamento() -> list:
    with _trava:
        return sorted((dict(x) for x in _andamento.values()), key=lambda x: x["hora"], reverse=True)


def _marcar(partida: str, estado: str, motivo: str = "") -> None:
    with _trava:
        _andamento[partida] = {"partida": partida, "estado": estado, "motivo": motivo, "hora": time.time()}
    log.info("demo: %s", estado)


def pedir(partida) -> None:
    """Chamado com o ban já confirmado. Nunca levanta."""
    try:
        partida, pasta = str(partida or "").strip(), destino()
        if not pasta:
            return
        if not partida.isdigit():
            _marcar("sem número", "falhou", "o ban não tinha o número da partida")
            return
        with _trava:
            if _andamento.get(partida, {}).get("estado") == "guardando":
                return                                      # outro ban da mesma partida já está guardando
        _marcar(partida, "guardando")
        threading.Thread(target=guardar, args=(partida, pasta), daemon=True).start()
    except Exception as erro:
        log.warning("demo não pedida (%s)", type(erro).__name__)


# ----------------------------------------------------------------- onde está
def _replay():
    from app_unico.secoes.ferramentas_replay import adaptador
    return adaptador.carregar()


def _achar_nome(partida: str, csv_path: str, no_pc: dict):
    """(nome do arquivo da demo, link, ids que a fila usaria para esta partida)."""
    ids = {partida}
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            for l in csv.DictReader(f, delimiter=";"):
                link = l.get("urlDemo") or ""
                if l.get("idPartida") == partida or f"__{partida}__" in link:
                    ids.add(l.get("idPartida") or partida)
                    if link.endswith(".dem"):
                        return os.path.basename(link), link, ids
    return next((n for n in no_pc if f"__{partida}__" in n), ""), "", ids


def _em_uso(ids: set) -> bool:
    try:
        with urllib.request.urlopen(ESTADO_REPLAY, timeout=5) as r:
            dados = json.load(r)
    except urllib.error.URLError as erro:
        return not isinstance(erro.reason, ConnectionRefusedError)       # Replay fechado: ninguém usando
    except Exception:
        return True                                                      # sem saber, não mexe
    jobs = [dados.get("atual"), *(dados.get("fila") or [])]
    return any(str(j.get("id") if isinstance(j, dict) else j) in ids for j in jobs if j)


# ----------------------------------------------------------------- mover
def _hash(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _baixar(link: str, parcial: str) -> None:
    url = link if link.startswith("https://") and ("." + link.split("/")[2]).endswith(".gamersclub.com.br") \
        else "https://demos.gamersclub.com.br/" + os.path.basename(link)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r, \
            open(parcial, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        shutil.copyfileobj(r, f, 1 << 20)
    if total and os.path.getsize(parcial) != total:
        raise OSError("download incompleto")


def guardar(partida: str, pasta: str) -> None:
    parcial = ""
    try:
        m = _replay()
        no_pc = m.report_dados.demos_no_pc()
        nome, link, ids = _achar_nome(partida, m.report_dados.CSV_PATH, no_pc)
        if not nome:
            return _marcar(partida, "falhou", "não achei qual é a demo desta partida")
        final = os.path.join(pasta, nome)
        if os.path.exists(final):
            return _marcar(partida, "ja_salva")
        if not os.path.isdir(pasta):
            return _marcar(partida, "falhou", "a pasta de destino não existe")
        for vez in range(TENTATIVAS_FILA):
            if not _em_uso(ids):
                break
            _marcar(partida, "guardando", "adiada: a fila do Replay está usando esta demo")
            if vez == TENTATIVAS_FILA - 1:
                return _marcar(partida, "falhou", "a fila do Replay ficou usando a demo; mova à mão depois")
            time.sleep(ESPERA_FILA_S)
        origem = m.report_dados.demos_no_pc().get(nome)
        parcial = f"{final}.{os.getpid()}.parcial"
        if origem:
            shutil.copyfile(origem, parcial)
            if os.path.getsize(parcial) != os.path.getsize(origem) or _hash(parcial) != _hash(origem):
                raise OSError("a cópia não confere com a original")
        else:
            try:
                _baixar(link or nome, parcial)
            except urllib.error.HTTPError as erro:
                os.path.exists(parcial) and os.remove(parcial)
                if erro.code in (403, 404, 410):
                    return _marcar(partida, "falhou", "a GC já apagou a demo")
                raise
        os.rename(parcial, final)                     # no Windows não sobrescreve
        parcial = ""
        if origem:
            try:
                os.remove(origem)
            except OSError:
                return _marcar(partida, "salva", "a original continua na pasta do Replay (arquivo em uso)")
        _marcar(partida, "salva")
    except Exception as erro:
        log.warning("demo não salva (%s)", type(erro).__name__)
        if parcial and os.path.exists(parcial):       # só o parcial que esta chamada criou
            try:
                os.remove(parcial)
            except OSError:
                pass
        _marcar(partida, "falhou", "erro ao copiar ou baixar")
