"""Limpar Toxi com dois botões (Limpar | Analisar), aviso de dia limpo e painel de análise em simulação.
Página falsa, worker falso, sem navegador e sem rede."""
import queue

import pytest

from modulos.toxi import analise_painel, visoes
from modulos.toxi.toxi_flet import BotWorker
from tests.toxi.test_nome_obrigatorio import PaginaFalsa, WorkerFalso


@pytest.fixture
def toxi(monkeypatch):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso Ferreira", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    return visoes.construir(PaginaFalsa())


def test_limpar_segue_igual_sem_modo(toxi):
    toxi.iniciar_triagem(None)
    assert len(WorkerFalso.criados) == 1 and "modo" not in WorkerFalso.criados[0].kw


def test_analisar_exige_nome(toxi):
    toxi.val_nome.value = "  "
    toxi.iniciar_analise(None)
    assert WorkerFalso.criados == [] and toxi.val_nome.error_text


def test_analisar_em_dia_nao_limpo_avisa_e_espera_a_escolha(toxi):
    toxi.iniciar_analise(None)
    assert WorkerFalso.criados == []  # nada roda até o admin escolher
    assert "AINDA NÃO" in toxi.txt_aviso_dia.value
    assert toxi.btn_limpar_agora.visible and toxi.btn_analisar_assim.visible


def test_analisar_mesmo_assim_inicia_no_modo_leitura(toxi):
    toxi.iniciar_analise(None)
    toxi.btn_analisar_assim.on_click(None)
    assert len(WorkerFalso.criados) == 1 and WorkerFalso.criados[0].kw.get("modo") == "analisar"
    assert toxi.btn_analisar.disabled and toxi.btn_init.disabled


def test_limpar_agora_inicia_a_limpeza_normal(toxi):
    toxi.iniciar_analise(None)
    toxi.btn_limpar_agora.on_click(None)
    assert len(WorkerFalso.criados) == 1 and "modo" not in WorkerFalso.criados[0].kw


def test_dia_limpo_so_informa_e_segue_direto(monkeypatch, toxi):
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: ("Ana", "02/10/2026 10:30"))
    toxi.iniciar_analise(None)
    assert "já foi limpo por Ana" in toxi.txt_aviso_dia.value
    assert not toxi.btn_limpar_agora.visible
    assert len(WorkerFalso.criados) == 1 and WorkerFalso.criados[0].kw.get("modo") == "analisar"


# ---- painel de análise ----
DADOS = {"perfil_reportante": "1412514", "email_reportante": "a@b.c", "tipo_report": "ANTIJOGO", "modo_jogo": "LOBBY",
         "id_partida": "28066362", "provas": "gamersclub.com.br/highlight/1", "descricao": "xingou todos",
         "jogadores": [{"id": "24467", "nick": "A"}, {"id": "235312", "nick": "B"}]}


def _painel(enviados, nome="Celso"):
    return analise_painel.construir_painel(
        185589, DADOS, lambda: nome, {}, enviados.append)


def test_painel_sugere_resultado_comentario_e_rep():
    env = []
    p = _painel(env)
    assert p.tf_obs.value == "gamersclub.com.br/highlight/1 - xingou todos 1412514"
    p.jogadores[0]["dd"].value = "5"
    p.jogadores[1]["dd"].value = "alerta"
    p.recalcular()
    assert p.dd_resultado.value == "Cartão 3"   # C5 fica em Cartão 3; o comentário especifica
    assert p.tf_comentario.value == "Celso - C5 no 24467, alerta no 235312"
    assert p.jogadores[0]["rep"].value == "45" and p.jogadores[0]["rep"].visible
    p.jogadores[0]["dd"].value = "ban"
    p.recalcular()
    assert p.dd_resultado.value == "Banido" and p.tf_comentario.value == "Celso - Ban no 24467, alerta no 235312"
    p.sw_compacto.value = True
    p.jogadores[1]["dd"].value = "nada"
    p.recalcular()
    assert p.tf_comentario.value == "Celso - Ban no 24467, nada no 235312"


def test_painel_adiciona_jogador_extra_sem_repetir():
    p = _painel([])
    assert p.adicionar("999") and not p.adicionar("999") and not p.adicionar("24467") and not p.adicionar(" ")
    assert [j["id"] for j in p.jogadores] == ["24467", "235312", "999"]


def test_painel_simular_valida_e_so_chama_o_callback():
    env = []
    p = _painel(env, nome="")
    p.simular(None)
    assert env == [] and "Nome do admin é obrigatório" in p.msg.value   # nada sai sem validar
    p2 = _painel(env)
    p2.jogadores[0]["dd"].value = "1"
    p2.recalcular()
    p2.simular(None)
    assert len(env) == 1 and env[0]["resultado"] == "Cartão 1"
    assert env[0]["jogadores"][0] == {"id": "24467", "acao": 1, "rep": 15}


# ---- worker: o modo Analisar só lê ----
def test_worker_analisar_emite_so_dados_lidos(monkeypatch):
    fila = queue.Queue()
    w = BotWorker.__new__(BotWorker)
    w.fila = fila
    scraper = type("S", (), {"texto_corpo": staticmethod(lambda d: "Perfil do Reportante: 7\nLink da Partida 55\nProvas\nlink\nDescrição do Report\ntexto\nJogadores reportados\nJogador: 1 - x\n")})
    w._emitir_para_analisar(10, {"texto_provas": "link", "resumo_desc": "tags", "id_partida": "55", "nick_reportado": "x"}, scraper, object())
    tipos = [fila.get_nowait() for _ in range(fila.qsize())]
    assert tipos[0][0] == "dados_report" and tipos[0][2]["perfil_reportante"] == "7"
    assert tipos[1][:3] == ("resultado", 10, "Para analisar")


def test_contador_para_analisar_substitui_o_placar(toxi):
    from modulos.toxi.resumo import categoria_do_status
    assert categoria_do_status("Para analisar") == "analisar"
    toxi.iniciar_analise(None)
    toxi.btn_analisar_assim.on_click(None)
    toxi.fila_eventos.put(("total_encontrado", 2, 2))
    for rid in (10, 11):
        toxi.fila_eventos.put(("resultado", rid, "Para analisar", "link", "", "55", "x", None))
    import time
    for _ in range(50):
        if toxi.chips["analisar"][1].value.endswith("2"):
            break
        time.sleep(0.1)
    assert toxi.chips["analisar"][1].value == "Para analisar  2"
    assert toxi.lbl_resumo.value == "Encontrados no dia 2 · Para analisar 2"
    assert toxi.lbl_passou.value == "—"
