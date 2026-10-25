"""Harness de latência dos cliques na lista da Análise (tela Analisar).

Reproduz uma leitura real a partir de um log de execução (mesmos tipos de evento, mesmo ritmo) e, ao mesmo tempo,
clica nos reports já contabilizados da esquerda. Mede, por clique: quanto tempo até o painel trocar e se algum
clique se perdeu.

Limites (importante para ler os números):
- NÃO é o Flet real: a página é falsa e o custo de cada atualização da árvore é MODELADO (IPC_MS por controle e
  PAGINA_MS por page.update). Os números servem para comparar antes/depois, não como latência absoluta na tela.
- A leitura não é do site: os eventos vêm do log. Nada toca o navegador do robô, o perfil, a conta ou o Gamers Club.
- Usa o poller real de visoes.construir (a thread que consome a fila), o mesmo código de clique e os mesmos cartões.

Uso (rodar à parte, o app do Celso não é afetado):
    python -m pytest tests/toxi/test_latencia_clique.py -s -q
Variáveis: LATENCIA_LOG (caminho do log), LATENCIA_ESCALA (1.0 = tempo real; padrão 0.02), LATENCIA_IPC_MS, LATENCIA_PAGINA_MS.
"""
import os
import random
import re
import statistics
import threading
import time
from datetime import datetime
from types import SimpleNamespace

import flet as ft

from modulos.toxi import visoes

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG_PADRAO = os.path.join(RAIZ, "logs", "execucao_2026-10-25_03-41-48.log")
DADOS = {"perfil_reportante": "1412514", "email_reportante": "a@b.c", "tipo_report": "ANTIJOGO", "modo_jogo": "LOBBY",
         "id_partida": "28066362", "provas": "gamersclub.com.br/highlight/1", "descricao": "xingou todos",
         "jogadores": [{"id": "24467", "nick": "A"}, {"id": "235312", "nick": "B"}]}
_LINHA = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \| (.*)$")


def eventos_do_log(caminho):
    """Converte o log da execução em (segundos desde o início, evento) no formato da fila do poller."""
    saida, rid_atual, t0 = [], None, None
    with open(caminho, encoding="utf-8", errors="replace") as f:
        for linha in f:
            m = _LINHA.match(linha.rstrip("\n"))
            if not m:
                continue
            quando = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            t0 = t0 or quando
            seg = (quando - t0).total_seconds()
            partes = [p.strip() for p in m.group(2).split("|")]
            tipo = partes[0]
            if tipo == "log" and len(partes) > 1:
                msg = partes[1]
                r = re.search(r"Abrindo report #(\d+)", msg)
                if r:
                    rid_atual = int(r.group(1))
                saida.append((seg, ("log", msg)))
            elif tipo == "processando" and rid_atual is not None:
                saida.append((seg, ("processando", rid_atual)))
            elif tipo == "dados_report" and rid_atual is not None:
                saida.append((seg, ("dados_report", rid_atual, dict(DADOS))))
            elif tipo == "resultado":
                rid = int(re.search(r"#(\d+)", partes[1]).group(1))
                status = partes[2].split("=", 1)[1]
                saida.append((seg, ("resultado", rid, status, "gamersclub.com.br/highlight/1", "", "28066362", "x", None)))
            elif tipo == "contador":
                saida.append((seg, ("contador", int(partes[1]))))
            elif tipo == "total_encontrado":
                saida.append((seg, ("total_encontrado", int(partes[1]), int(partes[2]))))
    return saida


class PaginaMedida:
    """Página falsa: cada page.update custa PAGINA_MS (modelado), e cada update de controle custa IPC_MS."""

    def __init__(self, pagina_ms):
        self.window = SimpleNamespace()
        self.overlay = []
        self.snack_bar = None
        self.abertos = []
        self.pagina_ms = pagina_ms
        self.updates = 0

    def update(self, *a, **k):
        self.updates += 1
        time.sleep(self.pagina_ms / 1000)

    def add(self, *a):
        pass


def medir(toxi, pagina, monkeypatch, escala, ipc_ms, log=LOG_PADRAO, cliques_pos_leitura=40, intervalo_s=0.15):
    """Roda a leitura do log (escalada), clica durante e depois, e devolve as métricas."""
    contagem = {"ctrl": 0}
    original_update = ft.Control.update

    def update_medido(self):
        contagem["ctrl"] += 1
        time.sleep(ipc_ms / 1000)
        try:
            original_update(self)
        except AssertionError:
            pass   # controle fora da página falsa: o custo já foi contado acima
    monkeypatch.setattr(ft.Control, "update", update_medido)
    monkeypatch.setattr(visoes.leitor_nick.servico, "pedir", lambda *a, **k: None)

    eventos = eventos_do_log(log)
    fim_leitura = {"t": None}
    inicio = time.perf_counter()

    def alimentar():
        for seg, ev in eventos:
            alvo = inicio + seg * escala
            espera = alvo - time.perf_counter()
            if espera > 0:
                time.sleep(espera)
            toxi.fila_eventos.put(ev)
        fim_leitura["t"] = time.perf_counter()

    tempos, perdidos = [], []

    def clicar(rid):
        g = next((c for c in toxi.lista_resultados.controls
                  if isinstance(c, ft.GestureDetector) and c.key == f"card-{rid}"), None)
        if g is None:
            return "sem_cartao"
        t0 = time.perf_counter()
        threading.Thread(target=g.on_tap, args=(None,), daemon=True).start()   # o Flet também chama em outra thread
        while time.perf_counter() - t0 < 2.0:
            if toxi.selecao["id"] == rid and _painel_mostrado(toxi) == rid:
                tempos.append((time.perf_counter() - t0) * 1000)
                return "ok"
            time.sleep(0.0005)
        perdidos.append(rid)
        return "perdido"

    def clicar_em_sequencia(qtd, durante):
        rng = random.Random(7)
        feitos = 0
        while feitos < qtd:
            if durante and fim_leitura["t"] is not None:
                break
            ids = [r[0] for r in list(toxi.resultados_globais)]
            if ids:
                clicar(rng.choice(ids))
                feitos += 1
            time.sleep(intervalo_s if durante else 0.0)

    leitor = threading.Thread(target=alimentar)
    leitor.start()
    durante_qtd = 0
    while leitor.is_alive():
        ids = [r[0] for r in list(toxi.resultados_globais)]
        if ids:
            clicar(random.choice(ids))
            durante_qtd += 1
        time.sleep(intervalo_s)
    leitor.join()
    # depois da leitura: cliques em sequência rápida, sem pausa
    clicar_em_sequencia(cliques_pos_leitura, durante=False)
    duracao = (time.perf_counter() - inicio)
    monkeypatch.undo()
    return {
        "cliques": len(tempos) + len(perdidos),
        "durante_leitura": durante_qtd,
        "p50_ms": statistics.median(tempos) if tempos else None,
        "p95_ms": (sorted(tempos)[int(len(tempos) * 0.95) - 1] if len(tempos) >= 20 else max(tempos or [0])),
        "max_ms": max(tempos or [0]),
        "perdidos": perdidos,
        "page_updates": pagina.updates,
        "controle_updates": contagem["ctrl"],
        "duracao_s": round(duracao, 1),
        "eventos": len(eventos),
    }


def _painel_mostrado(toxi):
    for t in _textos(toxi.topo_slot):
        v = str(t.value or "")
        if v.startswith("#") and v[1:].isdigit():
            return int(v[1:])
    return None


def _textos(controle):
    from tests.toxi.test_analisar_ui import _achar
    return _achar(controle, ft.Text)
