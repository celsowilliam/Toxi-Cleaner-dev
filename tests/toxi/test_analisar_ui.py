"""Limpar Toxi com dois botões (Limpar | Analisar), aviso de dia limpo e painel de análise em simulação.
Página falsa, worker falso, sem navegador e sem rede."""
from tests.toxi.painel_util import concluir_todos
import queue
from types import SimpleNamespace

import flet as ft
import pytest

from app.tema import COLOR_ACCENT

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
    aplicacoes = []
    monkeypatch.setattr(visoes.aplicar_punicoes, "executar", lambda payload, ao_evento, **k: aplicacoes.append(ao_evento))
    pagina = PaginaFalsa()
    t = visoes.construir(pagina)
    t.pagina = pagina
    t.aplicacoes = aplicacoes
    return t


def _terminar_aplicacao(toxi, rid, jogador="24467"):
    """O motor avisa que punição e resultado do report deram certo."""
    cb = toxi.aplicacoes[-1]
    cb(("alvo", jogador, "concluido", "Feito"))
    cb(("alvo", str(rid), "concluido", "Feito"))
    cb(("fim_ban", 1, 0, "Vários", []))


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
    assert "NÃO" in toxi.txt_aviso_dia.value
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
    assert p.jogadores[0]["tf_obs"].value == "gamersclub.com.br/highlight/1 - xingou todos 1412514"
    p.definir_acao("24467", "5")
    p.definir_acao("235312", "alerta")
    assert p.dd_resultado.value == "Cartão 3"   # C5 fica em Cartão 3; o comentário especifica
    assert p.tf_comentario.value == "Celso - C5 no 24467, alerta no 235312"
    assert p.jogadores[0]["rep"].value == "45" and p.jogadores[0]["rep"].visible
    p.definir_acao("24467", "ban")
    assert p.dd_resultado.value == "Banido" and p.tf_comentario.value == "Celso - Ban no 24467, alerta no 235312"
    p.definir_modo_comentario("compacto")
    p.definir_acao("235312", "nada")
    assert p.tf_comentario.value == "Celso - Ban no 24467, nada no 235312"


def test_painel_usa_botoes_segmentados_e_um_cartao_por_jogador():
    p = _painel([])
    segs = [j["seg"] for j in p.jogadores]
    assert len(segs) == 2 and all(isinstance(s, analise_painel.Segmentos) for s in segs)
    assert [s.value for s in segs[0].segments] == ["nada", "alerta", "1", "2", "3", "4", "5", "ban"]
    assert segs[0].selected == set()      # nada vem pré-selecionado, nem "Nada"
    # o clique no botão muda a ação e recalcula o comentário (só com quem já tem decisão)
    segs[0].selected = {"2"}
    segs[0].on_change(SimpleNamespace(control=segs[0]))
    assert p.tf_comentario.value == "Celso - C2 no 24467"


def test_prova_e_observacao_so_aparecem_para_quem_tem_acao():
    p = _painel([])
    a, b = p.jogadores
    assert not a["detalhes"].visible and not b["detalhes"].visible       # todos em "Nada": nada de prova/obs
    p.definir_acao("24467", "2")
    assert a["detalhes"].visible and not b["detalhes"].visible
    p.definir_acao("24467", "nada")
    assert not a["detalhes"].visible


def test_prova_exclusiva_por_jogador_com_contorno_e_links_copiar_abrir():
    copiados, abertos = [], []
    p = analise_painel.construir_painel(1, DADOS, lambda: "Celso", {}, lambda x: None,
                                        copiar=copiados.append, abrir=abertos.append)
    a, b = p.jogadores
    assert a["prova"] == "report"
    assert a["card_report"].border.top.width == 2 and a["card_report"].border.top.color == COLOR_ACCENT
    assert a["card_nova"].border.top.width == 1
    botoes = [b for b in _achar(a["card_report"], ft.IconButton)]
    assert [x.tooltip for x in botoes] == ["Copiar o link", "Abrir no navegador padrão"]
    botoes[0].on_click(None)
    botoes[1].on_click(None)
    assert copiados == ["gamersclub.com.br/highlight/1"] and abertos == ["https://gamersclub.com.br/highlight/1"]
    # a escolha de um jogador não mexe na do outro
    a["tf_nova"].value = "youtu.be/abc"
    a["tf_nova"].on_change(None)
    p.definir_prova("24467", "nova")
    assert a["card_nova"].border.top.width == 2 and a["card_report"].border.top.width == 1
    assert a["tf_obs"].value == "youtu.be/abc - xingou todos 1412514"
    assert b["prova"] == "report" and b["tf_obs"].value.startswith("gamersclub.com.br/highlight/1")


def test_cada_jogador_tem_a_sua_observacao_e_o_botao_copia_para_os_demais():
    p = _painel([])
    a, b = p.jogadores
    p.definir_acao("24467", "1")
    p.definir_acao("235312", "alerta")
    a["tf_obs"].value = "obs só do A"
    b["tf_obs"].value = "obs só do B"
    assert a["tf_obs"].value != b["tf_obs"].value
    p.usar_nas_demais("24467")
    assert b["tf_obs"].value == "obs só do A" and b["prova"] == a["prova"]
    # quem está em "Nada" não recebe a cópia
    p.definir_acao("235312", "nada")
    a["tf_obs"].value = "outra"
    p.usar_nas_demais("24467")
    assert b["tf_obs"].value == "obs só do A"


def test_comentario_e_observacao_tem_o_mesmo_estilo():
    p = _painel([])
    for campo in (p.jogadores[0]["tf_obs"], p.tf_comentario):
        assert campo.label is None and campo.multiline is True and campo.min_lines == 3
    assert p.tf_comentario.bgcolor == p.jogadores[0]["tf_obs"].bgcolor
    p.definir_acao("24467", "1")
    assert p.tf_comentario.value.startswith("Celso - ")   # pré-preenchido e editável


def test_painel_adiciona_jogador_extra_sem_repetir():
    p = _painel([])
    assert p.adicionar("999") and not p.adicionar("999") and not p.adicionar("24467") and not p.adicionar(" ")
    assert [j["id"] for j in p.jogadores] == ["24467", "235312", "999"]


def test_painel_simular_valida_e_so_chama_o_callback():
    env = []
    p = _painel(env, nome="")
    p.definir_acao("24467", "nada")
    p.definir_acao("235312", "nada")
    p.simular(None)
    assert env == [] and "Nome do admin é obrigatório" in p.msg.value   # nada sai sem validar
    p2 = _painel(env)
    p2.definir_acao("24467", "1")
    p2.definir_acao("235312", "nada")
    p2.simular(None)
    assert len(env) == 1 and env[0]["resultado"] == "Cartão 1"
    a, b = env[0]["jogadores"]
    assert a["id"] == "24467" and a["acao"] == 1 and a["rep"] == 15 and a["prova"] == "report"
    assert a["observacao"].startswith("gamersclub.com.br/highlight/1 - ")
    assert b["acao"] == "nada" and b["observacao"] == "" and b["prova"] == ""   # "Nada" não leva prova/obs
    p3 = _painel(env)
    p3.definir_acao("24467", "1")
    p3.definir_acao("235312", "nada")
    p3.definir_prova("24467", "nova")   # nova prova sem link: não deixa simular
    p3.simular(None)
    assert len(env) == 1 and "link da nova prova do jogador 24467" in p3.msg.value
    p4 = _painel(env)
    p4.definir_acao("24467", "alerta")
    p4.definir_acao("235312", "nada")
    p4.jogadores[0]["tf_obs"].value = "  "
    p4.simular(None)
    assert len(env) == 1 and "Faltam 1 jogador" in p4.msg.value and "24467" in p4.msg.value


# ---- cartão recolhível, pendente x julgado, contador e ordem do painel ----
def test_jogador_comeca_pendente_e_nada_precisa_ser_escolhido_de_proposito():
    p = _painel([])
    a, b = p.jogadores
    assert a["acao"] is None and a["chip"].content.value == "Pendente" and a["selo"].value == "Sem decisão"
    assert p.txt_contador.value == "0 de 2 jogadores julgados"
    p.definir_acao("24467", "nada")
    assert a["chip"].content.value == "Julgado" and a["selo"].value == "Nada"
    assert p.txt_contador.value == "1 de 2 jogadores julgados"


def test_botao_final_so_libera_com_todos_julgados_e_mostra_a_razao():
    env = []
    p = _painel(env)
    assert p.btn_final.disabled and p.txt_faltam.value == "Faltam 2 jogadores: 24467, 235312"
    assert p.btn_final.tooltip == "Julgue todos os jogadores para liberar"
    p.definir_acao("24467", "2")
    assert p.btn_final.disabled and p.txt_faltam.value == "Faltam 1 jogador: 235312"
    p.simular(None)                                     # mesmo chamando direto, nada sai
    assert env == [] and "Faltam 1 jogador" in p.msg.value and "235312" in p.msg.value
    p.definir_acao("235312", "alerta")
    assert not p.btn_final.disabled and p.txt_faltam.value == "Todos os 2 jogadores julgados"
    assert p.txt_contador.value == p.txt_contador_topo.value == "2 de 2 jogadores julgados"
    p.simular(None)
    assert len(env) == 1


def test_jogador_com_acao_mas_sem_dados_continua_pendente():
    p = _painel([])
    a = p.jogadores[0]
    p.definir_acao("24467", "alerta")
    assert a["chip"].content.value == "Julgado"
    a["tf_obs"].value = ""                    # observação apagada
    p.recalcular()
    assert a["chip"].content.value == "Pendente" and p.txt_contador.value == "0 de 2 jogadores julgados"


def test_jogador_adicionado_manualmente_entra_pendente_no_contador():
    p = _painel([])
    p.definir_acao("24467", "nada")
    p.definir_acao("235312", "nada")
    assert not p.btn_final.disabled
    p.adicionar("999")
    p.recalcular()
    assert p.btn_final.disabled and p.txt_contador.value == "2 de 3 jogadores julgados"


def test_cartao_recolhe_e_reabre_e_so_conclui_quem_esta_julgado():
    p = _painel([])
    a = p.jogadores[0]
    p.concluir_jogador("24467")                      # pendente: não recolhe
    assert a["corpo"].visible and not a["recolhido"]
    p.definir_acao("24467", "1")
    assert a["btn_concluir"].visible
    p.concluir_jogador("24467", atraso=0)
    assert not a["corpo"].visible and a["recolhido"] and a["tx_nick"].visible   # sobra a linha fina
    a["btn_recolher"].on_click(None)
    assert a["corpo"].visible and not a["recolhido"]


def test_clicar_de_novo_na_acao_escolhida_nao_desfaz():
    p = _painel([])
    a = p.jogadores[0]
    p.definir_acao("24467", "3")
    a["seg"].selected = set()
    a["seg"].on_change(SimpleNamespace(control=a["seg"]))
    assert a["acao"] == "3" and a["seg"].selected == {"3"}


def test_resultado_e_comentario_ficam_logo_abaixo_do_resumo_antes_dos_jogadores():
    p = _painel([])
    titulos = [t.value for t in _achar(p.corpo, ft.Text) if t.value in ("REPORT", "RESULTADO E COMENTÁRIO DA STAFF", "JOGADORES")]
    assert titulos == ["REPORT", "RESULTADO E COMENTÁRIO DA STAFF", "JOGADORES"]
    assert not [c for c in _achar(p.controle, ft.Container) if c.width == 26 and c.height == 26]   # sem círculo numerado


def _achar(c, tipo, acc=None):
    acc = [] if acc is None else acc
    if isinstance(c, tipo):
        acc.append(c)
    for f in getattr(c, "controls", None) or []:
        _achar(f, tipo, acc)
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        _achar(f, tipo, acc)
    return acc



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
    assert toxi.placar_validos.visible is False   # sem placar vazio no modo Analisar


# ---- rodada de UX: hierarquia dos botões, lista recolhível e selo ----
def test_pausar_e_parar_so_aparecem_com_execucao(toxi):
    assert toxi.btn_pause.visible is False and toxi.btn_stop.visible is False and toxi.faixa_estado.visible is False
    toxi.iniciar_triagem(None)
    assert toxi.btn_pause.visible and toxi.btn_stop.visible and toxi.faixa_estado.visible
    assert toxi.placar_validos.visible   # no Limpar o placar aparece
    toxi.fila_eventos.put(("fim", 0, 0))
    import time
    for _ in range(50):
        if not toxi.btn_pause.visible:
            break
        time.sleep(0.1)
    assert not toxi.btn_pause.visible and not toxi.btn_stop.visible


def test_analisar_e_limpar_sao_botoes_primarios_preenchidos(toxi):
    assert toxi.btn_analisar.bgcolor == COLOR_ACCENT and toxi.btn_init.bgcolor
    assert toxi.btn_analisar.height == toxi.btn_init.height == 48


def test_lista_recolhe_para_a_esquerda_com_selo_de_numeros(toxi):
    import time
    assert toxi.lista_wrap.width == 400 and toxi.lista_wrap.animate is not None and not toxi.selo_lista.visible
    toxi.iniciar_analise(None)
    toxi.btn_analisar_assim.on_click(None)
    for rid in (10, 11, 12):
        toxi.fila_eventos.put(("resultado", rid, "Para analisar", "link", "", "55", "x", None))
    for _ in range(50):
        if toxi.lbl_selo_total.value == "3":
            break
        time.sleep(0.1)
    toxi.analisados.add(10)
    toxi.recolher_lista(True)
    assert toxi.lista_wrap.width == 0 and toxi.selo_lista.visible
    assert toxi.lbl_selo_total.value == "3"
    toxi.recolher_lista(False)
    assert toxi.lista_wrap.width == 400 and not toxi.selo_lista.visible


# ---- ajustes: ordem da lista e análise liberada durante a limpeza ----
def _esperar(cond, tentativas=50):
    """Espera a condição (um poller em outra thread processa os eventos). O prazo é de relógio e só pesa quando falha:
    passando, volta na hora. Antes eram `tentativas` voltas de 0,1 s que contavam o tempo parado do próprio sleep."""
    import time
    prazo = time.monotonic() + max(tentativas * 0.1, 15.0)
    while True:
        if cond():
            return True
        if time.monotonic() > prazo:
            return False
        time.sleep(0.1)


def _ids_da_lista(toxi):
    ids = []
    for c in toxi.lista_resultados.controls:
        textos = [t.value for t in _achar(c, ft.Text)]
        ids.append(next(t for t in textos if t.startswith("#")))
    return ids


def test_lista_ordem_de_chegada_e_o_que_esta_limpando_entra_embaixo(toxi):
    toxi.iniciar_triagem(None)
    q = toxi.fila_eventos
    q.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    q.put(("resultado", 11, "inválido ❌", "l", "", "5", "x", None))
    q.put(("processando", 12))
    assert _esperar(lambda: len(toxi.lista_resultados.controls) == 3)
    assert _ids_da_lista(toxi) == ["#10", "#11", "#12"]       # já limpos em cima, o atual embaixo
    textos = [t.value for t in _achar(toxi.lista_resultados.controls[-1], ft.Text)]
    assert "limpando…" in textos
    q.put(("resultado", 12, "válido ✅", "l", "", "5", "x", None))
    q.put(("processando", 13))
    assert _esperar(lambda: _ids_da_lista(toxi) == ["#10", "#11", "#12", "#13"])   # os de cima não se mexem


def test_report_limpo_fica_analisavel_com_o_robo_rodando(toxi):
    toxi.iniciar_triagem(None)
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "válido ✅", "gamersclub.com.br/highlight/1", "", "28066362", "x", None))
    toxi.fila_eventos.put(("processando", 11))
    assert _esperar(lambda: 10 in [r[0] for r in toxi.resultados_globais])
    assert toxi.btn_init.disabled   # o robô segue rodando nos demais
    # painel simplificado: punição por jogador + prova + descrição (sem o seletor Detalhado/Compacto)
    assert _esperar(lambda: 10 in toxi.paineis)      # o poller monta o painel DEPOIS de registrar o resultado
    assert toxi.paineis[10].simplificado
    assert _achar(toxi.detalhe_corpo, ft.TextField)
    # o que ainda está sendo processado não é clicável nem tem painel
    assert 11 not in toxi.dados_analise and 11 not in [r[0] for r in toxi.resultados_globais]


def test_report_sem_dados_lidos_nao_ganha_painel(toxi):
    toxi.iniciar_triagem(None)
    toxi.fila_eventos.put(("resultado", 10, "Erro de leitura ❌", "", "", "", "", None))
    assert _esperar(lambda: toxi.resultados_globais)
    assert not _achar(toxi.detalhe_corpo, ft.SegmentedButton)


def test_simular_durante_a_limpeza_nao_mexe_no_robo(toxi):
    toxi.iniciar_triagem(None)
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: toxi.resultados_globais)
    assert _esperar(lambda: 10 in toxi.paineis)
    p = toxi.paineis[10]
    p.definir_acao("24467", "1")
    p.definir_acao("235312", "nada")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5")
    p.recalcular()
    p.simular(None)
    assert 10 not in toxi.analisados  # só conta quando a aplicação terminar
    _terminar_aplicacao(toxi, 10)
    assert toxi.fila_eventos.empty()  # a aplicação não passa pela fila do robô da limpeza
    assert 10 in toxi.analisados


def _preparar_e_concluir(toxi, ids, concluir, ja_analisados=()):
    """Põe `ids` na lista, abre `concluir` com punição escolhida e conclui com a aplicação dando certo."""
    toxi.iniciar_triagem(None)
    for rid in ids:
        toxi.fila_eventos.put(("dados_report", rid, dict(DADOS)))
        toxi.fila_eventos.put(("resultado", rid, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: [r[0] for r in toxi.resultados_globais] == list(ids))
    toxi.analisados.update(ja_analisados)
    toxi.selecionar_report(concluir)
    assert _esperar(lambda: concluir in toxi.paineis)
    p = toxi.paineis[concluir]
    p.definir_acao("24467", "1")
    p.definir_acao("235312", "nada")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5")
    p.recalcular()
    p.simular(None)
    _terminar_aplicacao(toxi, concluir)


def test_concluir_report_passa_sozinho_para_o_de_baixo(toxi):
    _preparar_e_concluir(toxi, [10, 11, 12], 10)
    assert 10 in toxi.analisados
    assert toxi.selecao["id"] == 11


def test_concluir_pula_o_que_ja_foi_analisado(toxi):
    _preparar_e_concluir(toxi, [10, 11, 12], 10, ja_analisados=(11,))
    assert toxi.selecao["id"] == 12


def test_concluir_o_ultimo_da_lista_nao_muda_a_selecao(toxi):
    _preparar_e_concluir(toxi, [10, 11], 11)
    assert toxi.selecao["id"] == 11


def test_concluir_nao_tira_o_staff_do_report_que_ele_abriu_depois(toxi):
    toxi.iniciar_triagem(None)
    for rid in (10, 11, 12):
        toxi.fila_eventos.put(("dados_report", rid, dict(DADOS)))
        toxi.fila_eventos.put(("resultado", rid, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) == 3)
    toxi.selecionar_report(10)
    assert _esperar(lambda: 10 in toxi.paineis)
    p = toxi.paineis[10]
    p.definir_acao("24467", "1"); p.definir_acao("235312", "nada")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5"); p.simular(None)
    toxi.selecionar_report(12)       # o staff foi para outro report enquanto o robô aplicava
    _terminar_aplicacao(toxi, 10)
    assert toxi.selecao["id"] == 12


def test_concluir_leva_prova_e_descricao_de_cada_jogador_para_a_aplicacao(monkeypatch):
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    recebidos = []
    monkeypatch.setattr(visoes.aplicar_punicoes, "executar", lambda payload, ao_evento, **k: recebidos.append(payload))
    pagina = PaginaFalsa()
    h = visoes.construir(pagina)
    h.iniciar_triagem(None)
    h.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    h.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in h.paineis)
    p = h.paineis[10]
    p.definir_acao("24467", "1")
    p.definir_acao("235312", "alerta")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5", desc="xingou no chat")
    p.recalcular()
    p.simular(None)
    punido, alertado = recebidos[0]["jogadores"]
    assert "xingou no chat" in punido["observacao"] and punido["nova_prova"] == "https://youtu.be/x"
    assert alertado["acao"] == "alerta"


def test_report_novo_na_lista_nao_refaz_o_painel_que_o_staff_esta_usando(toxi):
    """O robô lendo mais reports não pode trocar o painel debaixo do clique do staff (punição que 'não pega')."""
    toxi.iniciar_triagem(None)
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) == 1)
    toxi.selecionar_report(10)
    assert _esperar(lambda: 10 in toxi.paineis)
    marca = [ft.Text("marca")]
    toxi.detalhe_corpo.controls = marca
    toxi.fila_eventos.put(("dados_report", 11, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 11, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) == 2)
    assert toxi.detalhe_corpo.controls[0] is marca[0]              # nada foi refeito no report aberto
    toxi.renderizar_detalhe()                                      # trocar de report / pedir de propósito refaz
    assert toxi.detalhe_corpo.controls[0] is not marca[0]
