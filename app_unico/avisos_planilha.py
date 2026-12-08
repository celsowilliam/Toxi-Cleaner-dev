"""Aviso de fim de envio à planilha (pedido do Celso, 08/12).

É uma janela do Windows, sempre na frente: aparece em qualquer tela do app e com ele minimizado. "Enviado" só quando o
envio foi confirmado (o Replay relê a aba antes de terminar; o Garga só com `fim_planilha`). Na dúvida: "confira".

`vigiar()` olha o estado do Replay, então vale tanto para a gravação pedida pelo app quanto pela tela do Replay dentro
dele. Com o app fechado no meio da gravação não há aviso. Nada daqui vai para o log além do tipo de erro.
"""
from __future__ import annotations

import logging
import threading
import time

from app_unico.secoes.replay import escritas, motor

log = logging.getLogger("app_unico.avisos_planilha")

OK, ATENCAO, ERRO = 0x40, 0x30, 0x10                       # ícones do MessageBox
_NA_FRENTE = 0x40000 | 0x10000                             # sempre no topo e em primeiro plano
PAUSA_S = 2.0
_ESCREVENDO = ("Copiando a aba", "Preenchendo", "Ajustando", "Escrevendo")     # daqui em diante a planilha já pode ter mudado


def _janela(titulo: str, texto: str, icone: int) -> None:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, texto, titulo, icone | _NA_FRENTE)


mostrar_janela = _janela                                   # teste troca


def avisar(titulo: str, texto: str, icone: int) -> None:
    def abrir():
        try:
            mostrar_janela(titulo, texto[:900], icone)
        except Exception as erro:  # noqa: BLE001  (sem janela o envio não pode quebrar)
            log.warning("aviso da planilha nao abriu (%s)", type(erro).__name__)

    threading.Thread(target=abrir, daemon=True).start()


def _jogadores(semana: str) -> str:
    try:
        n = len(escritas.semana_do_report(semana).get("jogadores", []))
    except Exception:  # noqa: BLE001
        return ""
    return f"{n} {'jogador' if n == 1 else 'jogadores'}" if n else ""


def do_replay(job: dict, etapa_antes: str) -> tuple:
    """(título, texto, ícone) de uma gravação que terminou. `etapa_antes`: a última etapa vista antes do fim."""
    semana = str(job.get("id"))
    etapa = str(job.get("etapa") or "")
    onde = f" na etapa \"{etapa_antes}\"" if etapa_antes else ""
    metade = (f"\n\nA planilha pode ter ficado pela metade: confira a aba {semana}."
              if etapa_antes.startswith(_ESCREVENDO) else "\n\nA planilha não chegou a ser preenchida.")
    if job.get("erro"):
        return ("Planilha: FALHOU", f"{semana} não foi confirmada{onde}.\n\nPor quê: {job['erro']}{metade}", ERRO)
    if etapa.startswith("Parado"):
        return ("Planilha: parada", f"{semana}: parada por você{onde}.{metade}", ATENCAO)
    if not etapa.startswith("Concluído"):
        return ("Planilha: confira", f"{semana}: o Replay terminou sem confirmar. Confira a aba antes de repetir.", ATENCAO)
    quantos = _jogadores(semana)
    texto = f"{semana} gravada e conferida na planilha" + (f": {quantos}." if quantos else ".")
    ressalvas = [linha.split("  ", 1)[-1] for linha in job.get("log", []) if "Atenção" in linha]
    if etapa == "Concluído" and not ressalvas:
        return ("Planilha: enviado", texto, OK)
    return ("Planilha: enviado com avisos", "\n".join([texto, "", etapa, *ressalvas[:4]]), ATENCAO)


class Vigia:
    def __init__(self, ler=None):
        self._ler = ler or motor.estado
        self._rodando = None                               # (semana, última etapa) da gravação em curso
        self._vistos = None                                # o que já estava terminado quando começamos a olhar
        self._planilha = set()                             # (semana, início) das gravações vistas

    def passo(self) -> None:
        try:
            estado = self._ler()
        except Exception:  # noqa: BLE001
            if self._rodando:
                avisar("Planilha: sem confirmação",
                       f"{self._rodando[0]}: o Replay parou de responder durante a gravação. Confira a aba antes de repetir.", ATENCAO)
                self._rodando = None
            return
        chave = lambda j: (str(j.get("id")), j.get("inicio"))
        feitas = [j for j in estado.get("feitas", []) if j]
        if self._vistos is None:
            self._vistos = {chave(j) for j in feitas}
        atual = estado.get("atual")
        if atual:
            etapa = str(atual.get("etapa") or "")
            if atual.get("tipo") == "planilha" or etapa == "Abrindo a planilha":
                self._planilha.add(chave(atual))
            if chave(atual) in self._planilha and not atual.get("fim"):
                self._rodando = (str(atual.get("id")), etapa)
        for job in feitas:
            if chave(job) in self._vistos:
                continue
            self._vistos.add(chave(job))
            if job.get("tipo") == "planilha" or chave(job) in self._planilha:
                antes = self._rodando[1] if self._rodando and self._rodando[0] == str(job.get("id")) else ""
                self._rodando = None
                avisar(*do_replay(job, antes))


def vigiar() -> None:
    vigia = Vigia()

    def sempre():
        while True:
            try:
                vigia.passo()
            except Exception as erro:  # noqa: BLE001
                log.warning("vigia da planilha falhou (%s)", type(erro).__name__)
            time.sleep(PAUSA_S)

    threading.Thread(target=sempre, daemon=True).start()
