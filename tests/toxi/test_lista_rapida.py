"""Lista de reports rápida: selecionar um card não reconstrói a lista nem atualiza a página inteira, o painel fica em
cache e o poller processa os eventos em lote (antes: 0,1 s de espera e um page.update() por evento)."""
import time

import pytest

from modulos.toxi import visoes
from tests.toxi.test_analisar_ui import DADOS, _esperar
from tests.toxi.test_nome_obrigatorio import PaginaFalsa, WorkerFalso


class PaginaContadora(PaginaFalsa):
    def __init__(self):
        super().__init__()
        self.atualizacoes = 0

    def update(self, *a, **k):
        self.atualizacoes += 1


N = 150


def _enfileirar_em_bloco(fila, itens):
    """Põe todos os eventos de uma vez, com o poller impedido de ler no meio. Sem isso o resultado depende de quem a CPU
    atende primeiro: com o poller rápido ele esvazia a fila a cada evento (um update por evento) e com o poller lento
    junta tudo: o teste media a velocidade da máquina, não o lote. Usa o mutex da própria queue.Queue."""
    with fila.mutex:
        for item in itens:
            fila._put(item)
            fila.unfinished_tasks += 1
        fila.not_empty.notify()


@pytest.fixture
def lista(monkeypatch):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    # leitura do nick sempre bem-sucedida: este teste mede page.update() da lista, não o log de falha de leitura
    monkeypatch.setattr(visoes.leitor_membro, "buscar", lambda jid: {"nick": f"N{jid}", "punicoes": [], "observacoes": []})
    # nick e antecedentes chegam de threads de leitura, cada um com seu próprio page.update(): quantos caem dentro da janela
    # medida depende da velocidade da máquina (151, 155, 157...). Aqui eles ficam parados: o teste mede só o lote da lista.
    monkeypatch.setattr(visoes.leitor_nick.servico, "pedir", lambda *a, **k: None)
    monkeypatch.setattr(visoes.leitor_nick.servico, "pedir_antecedentes", lambda *a, **k: None)
    pagina = PaginaContadora()
    t = visoes.construir(pagina)
    t.val_nome.value = "Celso"
    t.iniciar_triagem(None)
    pagina.atualizacoes = 0
    t0 = time.perf_counter()
    eventos = []
    for rid in range(1, N + 1):
        eventos.append(("dados_report", rid, dict(DADOS)))
        eventos.append(("resultado", rid, "Para analisar", "link", "", "55", "x", None))
    _enfileirar_em_bloco(t.fila_eventos, eventos)
    assert _esperar(lambda: len(t.resultados_globais) == N, tentativas=300)
    t.tempo_lote = time.perf_counter() - t0
    t.updates_lote = pagina.atualizacoes
    t.renderizar_lista()
    return pagina, t


def test_poller_processa_o_lote_sem_esperar_100_ms_por_evento_nem_um_update_por_evento(lista):
    pagina, t = lista
    # antes: 0,1 s depois de CADA evento (2 eventos por report) = ~30 s para 150 reports e um page.update() por evento
    # o comportamento antigo levava >= 30 s (0,1 s por evento); o limite fica na metade disso, longe do ruído da máquina
    assert t.tempo_lote < 15.0
    assert t.updates_lote < N                                          # bem menos de um update por report


def test_selecionar_card_nao_reconstroi_a_lista_nem_atualiza_a_pagina(lista):
    pagina, t = lista
    antes = list(t.lista_resultados.controls)
    assert len(antes) == N
    pagina.atualizacoes = 0
    t0 = time.thread_time()                      # tempo de CPU desta thread: não conta quando a máquina está ocupada com outra coisa
    t.selecionar_report(5)
    t.selecionar_report(7)
    t.selecionar_report(5)
    gasto = (time.thread_time() - t0) / 3
    assert len(t.lista_resultados.controls) == N and all(a is b for a, b in zip(antes, t.lista_resultados.controls))
    assert pagina.atualizacoes == 0                                    # nenhum page.update() ao trocar de card
    assert gasto < 0.1                                                 # meta: < 100 ms por troca (medido com 300 reports)


def test_so_os_dois_cartoes_afetados_mudam_de_aparencia(lista):
    from modulos.toxi.toxi_flet import BG_CARD, COR_HOVER
    pagina, t = lista
    t.selecionar_report(5)
    c5 = t.cards[5]["conteudo"]
    assert c5.bgcolor == COR_HOVER and c5.border is not None
    t.selecionar_report(7)
    assert t.cards[5]["conteudo"].bgcolor == BG_CARD and t.cards[5]["conteudo"].border is None
    assert t.cards[7]["conteudo"].bgcolor == COR_HOVER
    assert t.cards[100]["conteudo"].bgcolor == BG_CARD                  # os outros não foram tocados


def test_clique_repetido_na_mesma_selecao_e_ignorado(lista):
    pagina, t = lista
    t.selecionar_report(9)
    desenhos = []
    t.topo_slot.update = lambda: desenhos.append(1)
    t.selecionar_report(9)                                             # segundo toque do duplo clique
    t.selecionar_report(9)
    assert desenhos == []


def test_painel_fica_em_cache_ao_voltar_para_um_report(lista):
    pagina, t = lista
    t.selecionar_report(3)
    primeiro = t.paineis[3]
    t.selecionar_report(4)
    t.selecionar_report(3)
    assert t.paineis[3] is primeiro                                    # reaproveita o painel já montado


def test_cartao_so_e_refeito_quando_o_conteudo_muda(lista):
    pagina, t = lista
    c1 = t.cards[1]["gesture"]
    t.renderizar_lista()
    assert t.cards[1]["gesture"] is c1                                 # reaproveitado
    t.analisados.add(1)
    t.renderizar_lista()
    assert t.cards[1]["gesture"] is not c1                             # mudou ("analisado"): refeito


def test_nova_rodada_descarta_os_cartoes_antigos(lista):
    pagina, t = lista
    t.resultados_globais.clear()
    t.renderizar_lista()
    assert t.cards == {}
