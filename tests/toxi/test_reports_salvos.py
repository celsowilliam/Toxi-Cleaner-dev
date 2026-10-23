"""Reports salvos: o arquivo permanente de cada report limpo e a lista do Histórico (clicar abre o detalhe)."""
import json
import queue
from unittest.mock import MagicMock
from datetime import date, datetime

import flet as ft
import pytest

from modulos.toxi import reports_salvos as rs
from modulos.toxi.bot import arquivo_reports as ar, estatisticas
from modulos.toxi.toxi_flet import BotWorker
from tests.toxi.test_analise_report import PAGINA
from tests.toxi.test_nome_obrigatorio import PaginaFalsa


@pytest.fixture
def cfg(tmp_path):
    return {"arquivo_log_csv": str(tmp_path / "logs" / "processed_reports.csv")}


DADOS = {"texto_provas": "gamersclub.com.br/highlight/54289559", "resumo_desc": "Troll", "id_partida": "28066362",
         "nick_reportado": "nickA", "id_original": None, "descricao_completa": "ele ficou xingando todo mundo",
         "id_reportante": "1412514"}


def _registro(rid="185589", resultado="válido ✅", **k):
    r = ar.montar_registro(rid, resultado, k.pop("categoria", ""), "Troll", ["gamersclub.com.br/highlight/54289559"],
                           "22/10/2026", "Celso", DADOS, PAGINA)
    r.update(k)
    return r


# ---------------------------------------------------------------- arquivo
def test_registro_guarda_os_dados_do_report_e_o_texto_da_pagina_sem_email():
    r = _registro()
    assert (r["id"], r["grupo"], r["staff"], r["data_report"]) == ("185589", "aprovados", "Celso", "22/10/2026")
    assert (r["tipo_report"], r["modo_jogo"], r["reportante"], r["partida"]) == ("ANTIJOGO", "LOBBY", "1412514", "28066362")
    assert r["jogadores"] == [{"id": "24467", "nick": "nickA"}, {"id": "235312", "nick": "nickB"}]
    assert "xingando" in r["descricao"] and "highlight/54289559" in r["provas"] and r["links"]
    assert "ANALISANDO REPORT ID 185589" in r["corpo"]
    assert "fulano@email.com" not in json.dumps(r) and "***@***" in r["corpo"]      # e-mail nunca vai para o arquivo


def test_grupo_vem_do_resultado_como_nas_estatisticas():
    assert _registro(resultado="Inválido - Hack ❌")["grupo"] == "hack"
    assert _registro(resultado="Smurf")["grupo"] == "smurf"
    assert _registro(resultado="Duplicado")["grupo"] == "duplicado"


def test_salvar_e_carregar_a_mais_recente_vale_e_linha_quebrada_e_ignorada(cfg):
    assert ar.carregar(cfg) == {}                                           # sem arquivo = vazio
    assert ar.salvar(cfg, _registro("1001", "válido ✅")) and ar.salvar(cfg, _registro("1002", "Smurf"))
    ar.salvar(cfg, _registro("1001", "Inválido - Hack ❌"))                  # mesmo report tratado de novo
    with open(ar.caminho(cfg), "a", encoding="utf-8") as f:
        f.write("{linha quebrada\n\n")
    todos = ar.carregar(cfg)
    assert sorted(todos) == ["1001", "1002"] and todos["1001"]["grupo"] == "hack"
    assert open(ar.caminho(cfg), encoding="utf-8").read().count("\n") == 5      # nada foi reescrito, só acrescentado
    assert not ar.salvar(cfg, {"id": ""})


def test_corpo_e_descricao_tem_limite(cfg):
    r = ar.montar_registro("1", "válido", "", "", [], "01/01/2026", "x", {"descricao_completa": "d" * 50000}, "c" * 90000)
    assert len(r["corpo"]) == ar.LIMITE_CORPO and len(r["descricao"]) == ar.LIMITE_DESCRICAO


# ---------------------------------------------------------------- combinar com o CSV
def _unicos(linhas):
    regs = [{"timestamp": ts, "report_numero": rid, "data_report": dr, "staff": "x", "resultado": res, "motivo": "",
             "links_encontrados": ""} for ts, rid, dr, res in linhas]
    return estatisticas.unificar(regs).unicos


def test_combinar_junta_csv_antigo_so_resumo_com_o_arquivo_completo_mais_novo_primeiro(cfg):
    unicos = _unicos([("2026-10-20 10:00:00", "500001", "20/10/2026", "válido ✅"),
                      ("2026-10-22 09:00:00", "500002", "22/10/2026", "Inválido - Smurf ❌")])
    ar.salvar(cfg, _registro("500002", "Inválido - Smurf ❌"))
    ar.salvar(cfg, _registro("500003", "Revisão Manual ⚠️"))                   # só existe no arquivo (CSV ainda não leu)
    itens = ar.combinar(unicos, ar.carregar(cfg))
    assert [i["id"] for i in itens] == ["500003", "500002", "500001"]
    por_id = {i["id"]: i for i in itens}
    assert por_id["500001"]["detalhes"] is False and por_id["500001"]["registro"] is None         # limpo antes do arquivo
    assert por_id["500002"]["detalhes"] is True and por_id["500002"]["grupo"] == "smurf" and por_id["500002"]["staff"] == "Celso"
    assert por_id["500003"]["grupo"] == "revisao"


# ---------------------------------------------------------------- filtros
def _itens(cfg):
    unicos = _unicos([("2026-10-01 10:00:00", "500001", "01/10/2026", "válido ✅")])
    ar.salvar(cfg, _registro("500002", "Inválido - Smurf ❌"))
    ar.salvar(cfg, _registro("500003", "Inválido - Hack ❌", partida="999111"))
    return ar.combinar(unicos, ar.carregar(cfg))


def test_filtra_por_tipo_busca_e_periodo(cfg):
    itens = _itens(cfg)
    assert {i["id"] for i in rs.filtrar(itens, grupo="smurf")} == {"500002"}
    assert {i["id"] for i in rs.filtrar(itens, grupo="aprovados")} == {"500001"}
    for termo in ("nickA", "1412514", "28066362", "highlight/54289559", "500003", "xingando"):
        assert len(rs.filtrar(itens, busca=termo)) >= 1, termo
    assert {i["id"] for i in rs.filtrar(itens, busca="999111")} == {"500003"}
    assert rs.filtrar(itens, busca="nada disso") == []
    hoje = date(2026, 10, 22)
    assert {i["id"] for i in rs.filtrar(itens, periodo="hoje", hoje=hoje)} == {"500002", "500003"}
    assert {i["id"] for i in rs.filtrar(itens, periodo="30", hoje=hoje)} == {"500001", "500002", "500003"}
    assert {i["id"] for i in rs.filtrar(itens, periodo="7", hoje=hoje)} == {"500002", "500003"}
    assert rs.contagem_por_grupo(itens)["hack"] == 1


def test_detalhe_mostra_so_o_que_existe(cfg):
    itens = {i["id"]: i for i in _itens(cfg)}
    completo = dict(rs.campos_do_detalhe(itens["500002"]))
    assert completo["Reportante"] == "1412514" and completo["Reportado(s)"] == "nickA (24467), nickB (235312)"
    assert completo["Tipo de report"] == "ANTIJOGO" and completo["Partida"] == "28066362"
    resumo = dict(rs.campos_do_detalhe(itens["500001"]))
    assert "Reportante" not in resumo and resumo["Data do report"] == "01/10/2026"


# ---------------------------------------------------------------- tela
def _textos(c, acc=None):
    acc = [] if acc is None else acc
    for attr in ("value", "text"):
        v = getattr(c, attr, None)
        if isinstance(v, str):
            acc.append(v)
    for attr in ("content", "controls", "actions", "title"):
        f = getattr(c, attr, None)
        for x in (f if isinstance(f, list) else ([f] if f is not None else [])):
            _textos(x, acc)
    return acc


def _tela(cfg, pagina=None, **k):
    pagina = pagina or PaginaFalsa()
    pagina.launch_url = getattr(pagina, "launch_url", lambda u: None)
    t = rs.construir(pagina, cfg, {"smurf": "#b8a7d1", "hack": "#d9b08c", "aprovados": "#9fd3b0"},
                     carregar_dados=lambda: _itens(cfg), **k)
    t.pagina = pagina
    t.atualizar()
    return t


def test_lista_mostra_todos_os_reports_e_filtra_pelos_chips_e_busca(cfg):
    t = _tela(cfg)
    assert len(t.lista.controls) == 3 and "3 de 3 reports" in t.resumo.value
    assert {c[3] for c in t.chips.values()} >= {"Todos", "Smurf", "Hack", "Aprovados"}
    t.estado["grupo"] = "hack"
    t.renderizar()
    assert len(t.lista.controls) == 1 and "#500003" in " ".join(_textos(t.lista))
    t.estado["grupo"] = "todos"
    t.busca.value = "500001"
    t.renderizar()
    texto = " ".join(_textos(t.lista))
    assert "#500001" in texto and "resumo antigo" in texto    # o antigo avisa que só tem o resumo


def test_clicar_num_report_abre_o_detalhe_com_provas_e_botoes(cfg):
    abertos, copiados = [], []
    t = _tela(cfg, abrir_report=abertos.append, copiar_url=copiados.append)
    item = next(i for i in t.estado["itens"] if i["id"] == "500002")
    dlg = t.abrir_detalhe(item)
    assert t.pagina.abertos[-1] is dlg
    texto = " | ".join(_textos(dlg))
    for esperado in ("#500002", "Smurf", "xingando todo mundo", "nickA (24467)", "1412514", "28066362", "highlight/54289559",
                     "Texto completo da página do report", "ANALISANDO REPORT ID 185589"):
        assert esperado in texto, esperado
    assert "só há o resumo" not in texto
    botoes = {b.text: b for b in dlg.actions}
    botoes["Abrir na GC"].on_click(None)
    botoes["Copiar link"].on_click(None)
    assert abertos == ["500002"] and copiados == ["500002"]


def test_detalhe_de_report_antigo_avisa_que_so_ha_o_resumo(cfg):
    t = _tela(cfg)
    dlg = t.abrir_detalhe(next(i for i in t.estado["itens"] if i["id"] == "500001"))
    assert "só há o resumo" in " | ".join(_textos(dlg))


def test_mostrar_mais_pagina_a_lista(cfg, monkeypatch):
    monkeypatch.setattr(rs, "PASSO", 2)
    unicos = _unicos([(f"2026-10-0{i} 10:00:00", f"50000{i}", f"0{i}/10/2026", "válido ✅") for i in range(1, 6)])
    t = rs.construir(PaginaFalsa(), cfg, {}, carregar_dados=lambda: ar.combinar(unicos, {}))
    t.estado["mostrar"] = 2
    t.atualizar()
    assert len(t.lista.controls) == 2 and t.mais.visible and "mostrando 2" in t.resumo.value
    t.mais.on_click(None)
    assert len(t.lista.controls) == 4 and t.mais.visible
    t.mais.on_click(None)
    assert len(t.lista.controls) == 5 and not t.mais.visible


def test_sem_nenhum_report_explica_que_eles_aparecem_conforme_o_robo_limpa(cfg):
    t = rs.construir(PaginaFalsa(), cfg, {}, carregar_dados=lambda: [])
    t.atualizar()
    assert "conforme o robô limpa" in " ".join(_textos(t.lista))


# ---------------------------------------------------------------- o robô salva
def _worker(cfg, **k):
    return BotWorker(cfg, "Celso Ferreira", "Celso", "22/10/2026", "edge", True, 0, queue.Queue(), **k)


def test_robo_salva_o_report_no_arquivo_ao_tratar(cfg):
    w = _worker(cfg)
    w._ctx_arquivo[185589] = (DADOS, PAGINA)
    w.emitir_resultado(185589, "válido ✅", DADOS["texto_provas"], "Troll", "28066362", "nickA", None, categoria="Válido")
    salvo = ar.carregar(cfg)["185589"]
    assert salvo["grupo"] == "aprovados" and salvo["staff"] == "Celso" and salvo["reportante"] == "1412514"
    assert salvo["jogadores"][0]["nick"] == "nickA" and "ANALISANDO REPORT" in salvo["corpo"]
    assert 185589 not in w._ctx_arquivo                                      # não acumula memória


def test_robo_salva_tambem_os_inalidos_com_motivo_e_o_erro_de_leitura(cfg):
    w = _worker(cfg)
    w._ctx_arquivo[1002] = (DADOS, PAGINA)
    w.emitir_resultado(1002, "Inválido - Hack ❌", "x", "Troll", "", "", None, categoria="Hack")
    w.emitir_resultado(1003, "Erro de leitura ❌", "", "Erro ao ler: X", "", "", None, categoria="Erro de leitura")   # sem dados lidos
    todos = ar.carregar(cfg)
    assert todos["1002"]["grupo"] == "hack" and todos["1003"]["motivo"] == "Erro ao ler: X"


def test_zona_de_teste_nao_salva_nada(cfg):
    w = _worker(cfg, zona_teste=True)
    w._ctx_arquivo[7] = (DADOS, PAGINA)
    w.emitir_resultado(7, "válido ✅ (Simulado)", "x", "Troll", "", "", None)
    assert ar.carregar(cfg) == {} and 7 not in w._ctx_arquivo


# ---------------------------------------------------------------- card clicável e seletor "Ver reports"
def _botoes(c, acc=None):
    acc = [] if acc is None else acc
    if isinstance(c, ft.IconButton):
        acc.append(c)
    for attr in ("content", "controls"):
        f = getattr(c, attr, None)
        for x in (f if isinstance(f, list) else ([f] if f is not None else [])):
            _botoes(x, acc)
    return acc


def test_clicar_no_card_abre_o_report_na_gc_e_o_icone_i_abre_o_que_foi_salvo(cfg):
    abertos = []
    t = _tela(cfg, abrir_report=abertos.append)
    card = next(c for c in t.lista.controls if "#500002" in " ".join(_textos(c)))
    card.on_click(None)
    assert abertos == ["500002"]                                           # o card abre o report no navegador (GC)
    antes = len(t.pagina.abertos)
    next(b for b in _botoes(card) if b.tooltip and "salvo" in b.tooltip).on_click(None)
    assert len(t.pagina.abertos) == antes + 1 and "#500002" in " | ".join(_textos(t.pagina.abertos[-1]))
    assert abertos == ["500002"]                                           # o (i) não abre a GC


def test_definir_grupo_mostra_so_aquele_tipo_e_conta_cada_tipo(cfg):
    t = _tela(cfg)
    t.definir_grupo("hack")
    assert t.estado["grupo"] == "hack" and len(t.lista.controls) == 1 and "#500003" in " ".join(_textos(t.lista))
    t.definir_grupo("aprovados")
    assert "#500001" in " ".join(_textos(t.lista)) and len(t.lista.controls) == 1
    t.definir_grupo("qualquer coisa")                                      # tipo desconhecido volta para Todos
    assert t.estado["grupo"] == "todos" and len(t.lista.controls) == 3
    assert t.contagem()["smurf"] == 1 and t.contagem()["hack"] == 1


def test_cards_antigos_mostram_quem_tratou_motivo_e_links_do_csv(cfg):
    regs = [{"timestamp": "2026-10-15 04:34:17", "report_numero": "600001", "data_report": "15/10/2026", "staff": "Ana",
             "resultado": "Inválido - Hack ❌", "motivo": "Usou wallhack", "links_encontrados": "https://a.com/x | https://b.com/y"}]
    unicos = estatisticas.unificar(regs).unicos
    item = ar.combinar(unicos, {})[0]
    assert (item["staff"], item["motivo"], item["links"]) == ("Ana", "Usou wallhack", ["https://a.com/x", "https://b.com/y"])
    t = rs.construir(PaginaFalsa(), cfg, {}, carregar_dados=lambda: [item])
    t.atualizar()
    texto = " ".join(_textos(t.lista))
    assert "Usou wallhack" in texto and "Ana" in texto and "2 link(s)" in texto
    dlg = t.abrir_detalhe(item)
    texto = " | ".join(_textos(dlg))
    assert "https://a.com/x" in texto and "https://b.com/y" in texto and "Ana" in texto


def test_menu_ver_reports_no_topo_do_historico_lista_os_tipos_com_contagem_e_filtra(tmp_path):
    from modulos.toxi import historico_visoes as hv
    csv_path = tmp_path / "logs" / "processed_reports.csv"
    csv_path.parent.mkdir(parents=True)
    linhas = [("500001", "válido ✅"), ("500002", "Inválido - Hack ❌"), ("500003", "Inválido - Hack ❌"), ("500004", "Smurf")]
    cabecalho = "timestamp,report_numero,data_report,staff,resultado,motivo,links_encontrados"
    corpo = [f"2026-10-22 10:00:0{i},{rid},22/10/2026,Ana,{res},m,l" for i, (rid, res) in enumerate(linhas)]
    csv_path.write_text(chr(10).join([cabecalho] + corpo), encoding="utf-8")
    abertos = []
    h = hv.construir_historico(MagicMock(), {"arquivo_log_csv": str(csv_path)}, animador=hv.AnimadorInstantaneo(),
                               agendar=lambda atraso, f: f(), abrir_report=abertos.append)
    h.atualizar()
    cabeca = h.pagina.controls[0].controls[1]
    menu = next(c for c in cabeca.controls if isinstance(c, ft.PopupMenuButton))
    textos = [i.text.strip().lstrip("✓").strip() for i in menu.items]
    assert textos[0] == "Todos (4)" and "Hack (2)" in textos and "Smurf (1)" in textos and "Aprovados (1)" in textos
    hack = next(i for i in menu.items if "Hack" in i.text)
    hack.on_click(None)                                                    # escolhe "Hack" no menu
    assert h.reports.estado["grupo"] == "hack" and len(h.reports.lista.controls) == 2
    assert next(i for i in menu.items if "Hack" in i.text).text.startswith("✓")   # marca o tipo em uso
    card = h.reports.lista.controls[0]
    card.on_click(None)
    assert abertos and abertos[0] in ("500002", "500003")                  # clicar no card abre o report na GC
