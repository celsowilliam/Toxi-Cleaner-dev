"""Log persistido da execução do robô (logs/execucao_AAAA-MM-DD_HH-MM-SS.log): uma linha por evento.

Só entra o que o CSV (processed_reports.csv) já guarda ou o que é operacional: número do report,
status/categoria, contadores e mensagens do robô curtas. Ficam de fora provas, descrição, nick,
e-mail e IDs de jogador/partida. Falha ao gravar NUNCA derruba o robô.
"""
import os
import re
import threading
from datetime import datetime

from toxigarga_core.seguranca import mascarar

_LIMITE_MSG = 240
_LIMITE_TRACEBACK = 8000   # só o erro crítico grava o traceback inteiro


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


def texto_erro_critico(msg):
    """Traceback completo (várias linhas, indentação preservada) de um ERRO CRÍTICO; None se a mensagem for outra."""
    texto = str(msg)
    if "ERRO CRÍTICO" not in texto or "Traceback" not in texto:
        return None
    linhas = [l.rstrip() for l in texto.splitlines() if l.strip()]
    return "\n".join(linhas)[:_LIMITE_TRACEBACK]


def linha_do_evento(item) -> str:
    """Tupla da fila do robô -> texto do log, sem dados pessoais."""
    nome = item[0]
    args = item[1:]
    if nome == "log":
        completo = texto_erro_critico(args[0]) if args else None
        return f"log | {completo if completo else limpar_mensagem(args[0]) if args else ''}"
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
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {mascarar(texto)}\n")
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


def ultima_limpeza_completa(pasta, data_str):
    """Lê os logs de execução e devolve (staff, 'dd/mm/aaaa hh:mm') da última limpeza COMPLETA do dia, ou None.

    Completa = rodada de limpeza (não de análise, nem de teste) do dia, que terminou sem motivo de parada
    (`fim` sem 'parada pelo usuário'/'quantidade máxima'/'erro') e chegou a "Processo concluído" ou
    "Nenhum report pendente". Somente leitura; qualquer falha de leitura conta como "não limpo".
    """
    melhor = None
    try:
        nomes = sorted(n for n in os.listdir(pasta) if n.startswith("execucao_") and n.endswith(".log"))
    except OSError:
        return None
    alvo = f"| inicio | data={str(data_str).strip()} |"
    for nome in nomes:
        try:
            with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                linhas = f.read().splitlines()
        except OSError:
            continue
        inicio = next((l for l in linhas if "| inicio |" in l), "")
        if alvo not in inicio or "acao=analisar" in inicio or "teste=1" in inicio:
            continue
        concluiu = any("Processo concluído" in l or "Nenhum report pendente" in l for l in linhas)
        fim = next((l for l in reversed(linhas) if "| fim |" in l), None)
        if not concluiu or fim is None:
            continue
        partes = [p.strip() for p in fim.split("|")]  # [ts, 'fim', processados, encontrados, (motivo)]
        if len(partes) > 4 and partes[4]:
            continue
        m = re.search(r"staff=([^|]*?)\s*(?:\||$)", inicio)
        try:
            quando = datetime.strptime(partes[0], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
        except ValueError:
            quando = ""
        melhor = ((m.group(1).strip() if m else ""), quando)  # os nomes ordenam por data: o último vence
    return melhor
