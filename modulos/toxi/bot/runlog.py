"""Log persistido da execução do robô (logs/execucao_AAAA-MM-DD_HH-MM-SS.log): uma linha por evento.

Só entra o que o CSV (processed_reports.csv) já guarda ou o que é operacional: número do report,
status/categoria, contadores e mensagens do robô curtas. Ficam de fora provas, descrição, nick,
e-mail e IDs de jogador/partida. Falha ao gravar NUNCA derruba o robô.
"""
import os
import re
import threading
from datetime import datetime

_LIMITE_MSG = 240


def limpar_mensagem(msg) -> str:
    """Mensagem de log em uma linha só, curta, sem o texto livre que a IA/traceback possam trazer."""
    linhas = [l.strip() for l in str(msg).splitlines() if l.strip()]
    if not linhas:
        return ""
    texto = linhas[0]
    if len(linhas) > 1 and ("Traceback" in str(msg) or "ERRO CRÍTICO" in texto):
        texto = f"{texto} … {linhas[-1]}"  # primeira linha + exceção final
    # o motivo da IA pode citar a fala do jogador
    texto = re.sub(r"(Revisão Manual\.).*$", r"\1", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto[:_LIMITE_MSG]


def linha_do_evento(item) -> str:
    """Tupla da fila do robô -> texto do log, sem dados pessoais."""
    nome = item[0]
    args = item[1:]
    if nome == "log":
        return f"log | {limpar_mensagem(args[0]) if args else ''}"
    if nome == "resultado":
        numero = args[0] if args else ""
        status = args[1] if len(args) > 1 else ""
        original = args[6] if len(args) > 6 and args[6] else ""
        extra = f" | original=#{original}" if original else ""
        return f"resultado | report=#{numero} | status={status}{extra}"
    if nome == "notificar":
        titulo = args[0] if args else ""
        mensagem = limpar_mensagem(args[1]) if len(args) > 1 else ""
        return f"notificar | {titulo} | {mensagem}"
    if nome == "pedir_ok_manual":
        return f"pedir_ok_manual | report=#{args[0] if args else ''}"
    if nome in ("total_encontrado", "contador", "fim"):
        return f"{nome} | " + " | ".join(str(a) for a in args)
    return str(nome)


class LogExecucao:
    def __init__(self, pasta) -> None:
        self._pasta = pasta
        self._arquivo = None
        self._lock = threading.Lock()

    @property
    def caminho(self):
        return self._arquivo

    def abrir(self) -> None:
        try:
            os.makedirs(self._pasta, exist_ok=True)
            nome = f"execucao_{datetime.now():%Y-%m-%d_%H-%M-%S}.log"
            self._arquivo = os.path.join(self._pasta, nome)
        except Exception:
            self._arquivo = None

    def escrever(self, texto: str) -> None:
        if not self._arquivo:
            return
        try:
            with self._lock, open(self._arquivo, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {texto}\n")
        except Exception:
            pass  # o log nunca pode derrubar o robô

    def evento(self, item) -> None:
        try:
            self.escrever(linha_do_evento(item))
        except Exception:
            pass


class FilaComRegistro:
    """Fila de eventos do robô que também grava cada evento no log da execução."""

    def __init__(self, fila, runlog: LogExecucao) -> None:
        self._fila = fila
        self._runlog = runlog

    def put(self, item, *a, **k):
        self._runlog.evento(item)
        return self._fila.put(item, *a, **k)

    def __getattr__(self, nome):
        return getattr(self._fila, nome)
