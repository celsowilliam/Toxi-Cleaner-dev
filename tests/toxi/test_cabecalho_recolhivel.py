"""Cabeçalho do Limpar Toxi recolhível: barra fina com o essencial, aviso do dia como selo, estado lembrado."""

import pytest

from modulos.toxi import visoes
from tests.toxi.test_nome_obrigatorio import PaginaFalsa, WorkerFalso


class PaginaComArmazenamento(PaginaFalsa):
    def __init__(self, guardado=None):
        super().__init__()
        self.dados = dict(guardado or {})
        self.client_storage = type("S", (), {
            "get": lambda _s, k: self.dados.get(k), "set": lambda _s, k, v: self.dados.__setitem__(k, v)})()


def _montar(monkeypatch, pagina=None, limpeza=None):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso Ferreira", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: limpeza)
    return visoes.construir(pagina or PaginaComArmazenamento())


@pytest.fixture
def toxi(monkeypatch):
    return _montar(monkeypatch)


def test_completo_por_padrao_e_botao_de_recolher_sempre_presente(toxi):
    assert not toxi.estado_cab["recolhido"] and toxi.val_nome.visible is not False and not toxi.resumo_fino.visible
    assert toxi.btn_cabecalho.tooltip == "Recolher o cabeçalho"


def test_recolhido_vira_resumo_de_uma_linha_e_botoes_compactos_continuam(toxi):
    toxi.recolher_cabecalho(True)
    assert toxi.val_nome.visible is False and toxi.val_modo.visible is False and toxi.val_data.visible is False
    assert toxi.resumo_fino.visible and "Celso Ferreira" in toxi.resumo_fino.value and toxi.val_data.value in toxi.resumo_fino.value
    assert toxi.btn_init.visible is not False and toxi.btn_analisar.visible is not False     # Limpar/Analisar à mão
    assert toxi.btn_init.height < 48 and toxi.btn_analisar.width < 168                       # formato compacto
    assert toxi.lbl_resumo.visible is False                                                  # progresso em uma linha
    assert toxi.btn_cabecalho.tooltip == "Expandir o cabeçalho"          # o botão não some recolhido
    toxi.recolher_cabecalho(False)
    assert toxi.val_nome.visible and not toxi.resumo_fino.visible and toxi.btn_init.height == 48 and toxi.lbl_resumo.visible


def test_aviso_do_dia_continua_visivel_como_selo_quando_recolhido(monkeypatch):
    t = _montar(monkeypatch, limpeza=("Ana", "17/10/2026 20:00"))      # dia já limpo: sem decisão a tomar
    t.val_data.value = "17/10/2026"
    t.val_nome.value = "Celso"
    t.iniciar_analise(None)
    assert t.aviso_dia_box.visible
    t.recolher_cabecalho(True)
    assert not t.aviso_dia_box.visible and t.selo_dia.visible and "Ana" in t.selo_dia.tooltip
    t.recolher_cabecalho(False)
    assert t.aviso_dia_box.visible and not t.selo_dia.visible


def test_decisao_pendente_do_dia_nao_some_ao_recolher(monkeypatch):
    t = _montar(monkeypatch, limpeza=None)                             # dia NÃO limpo: pergunta Limpar agora / Analisar assim
    t.val_nome.value = "Celso"
    t.iniciar_analise(None)
    assert t.btn_limpar_agora.visible
    t.recolher_cabecalho(True)
    assert t.aviso_dia_box.visible and t.btn_limpar_agora.visible and not t.selo_dia.visible


def test_estado_do_cabecalho_e_lembrado_entre_aberturas(monkeypatch):
    pagina = PaginaComArmazenamento()
    t = _montar(monkeypatch, pagina)
    t.recolher_cabecalho(True)
    assert pagina.dados["toxi.cabecalho"] == "recolhido"
    t2 = _montar(monkeypatch, pagina)                                   # "reabre" o app
    assert t2.estado_cab["recolhido"] and t2.resumo_fino.visible
    t2.recolher_cabecalho(False)
    assert pagina.dados["toxi.cabecalho"] == "completo"
    assert not _montar(monkeypatch, pagina).estado_cab["recolhido"]


def test_cabecalho_desliza_com_animacao_de_tamanho(toxi):
    assert toxi.cabecalho_wrap.animate_size is not None
    assert toxi.pagina_triagem.controls[0] is toxi.cabecalho_wrap


@pytest.mark.parametrize("data", ["", "abc", "32/13/2026", "2026-10-13", "13/10/26", "  "])
def test_data_invalida_nao_inicia_nem_limpar_nem_analisar(toxi, data):
    toxi.val_data.value = data
    toxi.iniciar_triagem(None)
    toxi.iniciar_analise(None)
    assert WorkerFalso.criados == [] and toxi.val_data.error_text == "Use dd/mm/aaaa"
    toxi.val_data.value = "13/10/2026"
    toxi.iniciar_triagem(None)
    assert len(WorkerFalso.criados) == 1 and not toxi.val_data.error_text


# ---- o cartão de progresso também recolhe ----
def _iniciar_execucao(t, encontrados=33, feitos=0):
    t.fila_eventos.put(("total_encontrado", encontrados, encontrados))
    if feitos:
        t.fila_eventos.put(("contador", feitos))


def test_cartao_de_progresso_vira_uma_linha_com_estado_e_progresso(toxi):
    from tests.toxi.test_analisar_ui import _esperar
    toxi.val_nome.value = "Celso"
    toxi.iniciar_triagem(None)
    _iniciar_execucao(toxi, 33, 0)
    assert _esperar(lambda: toxi.estado_prog["total"] == 33)
    toxi.definir_estado("Triagem parcial", "#e0c27a", "parou")
    toxi.recolher_cabecalho(True)
    assert toxi.lbl_fino.visible and toxi.lbl_fino.value == "Triagem parcial 0/33"
    assert toxi.coluna_estado.visible is False and toxi.progresso.visible is False and toxi.lbl_resumo.visible is False
    assert toxi.placar_validos.visible is False and toxi.placar_invalidos.visible is False   # contadores saem da linha
    assert toxi.faixa_estado.padding.top < 12                                                # recuou de verdade
    toxi.recolher_cabecalho(False)
    assert not toxi.lbl_fino.visible and toxi.coluna_estado.visible and toxi.progresso.visible and toxi.placar_validos.visible


def test_linha_compacta_acompanha_o_progresso_enquanto_recolhido(toxi):
    from tests.toxi.test_analisar_ui import _esperar
    toxi.val_nome.value = "Celso"
    toxi.iniciar_triagem(None)
    toxi.recolher_cabecalho(True)
    _iniciar_execucao(toxi, 10, 4)
    assert _esperar(lambda: toxi.lbl_fino.value.endswith("4/10"))
    assert toxi.placar_validos.visible is False     # os eventos de resultado não trazem os placares de volta
    toxi.fila_eventos.put(("fim", 10, 10, ""))
    assert _esperar(lambda: toxi.lbl_fino.value == "Triagem concluída 10/10")
