"""Testes da interface de Devolver RP (página falsa + worker falso). Nada fala com a GC nem com a rede."""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft
import pytest

from modulos.toxi import rp_visoes
from modulos.toxi.bot import rp

AQUI = os.path.join(os.path.dirname(__file__), "fixtures_rp")


def ler(n):
    with open(os.path.join(AQUI, n), encoding="utf-8") as f:
        return f.read()


class WorkerFalso:
    ultimo = None

    def __init__(self, config, eventos, **kw):
        self.comandos = []
        self.registro = rp.RegistroSessao()
        self.kw = kw
        WorkerFalso.ultimo = self

    def pedir(self, cmd):
        self.comandos.append(cmd)

    def ocupado(self):
        return False

    def navegador_aberto(self):
        return False

    def fechar_navegador(self):
        pass

    def encerrar(self, esperar=0):
        pass


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setattr(rp_visoes, "RPWorker", WorkerFalso)
    WorkerFalso.ultimo = None
    page = MagicMock()
    avisos = []
    estado = {"triagem": False, "limite": "100"}
    cfg = SimpleNamespace(config_data={}, navegador=lambda: "edge", headless=lambda: True,
                          limite=lambda: estado["limite"], triagem_ocupada=lambda: estado["triagem"],
                          admin=lambda: "T", aviso=lambda m, c=None: avisos.append(m))
    r = rp_visoes.construir_rp(page, None, cfg)
    r.page, r.avisos, r.estado = page, avisos, estado
    return r


def textos(c, acc=None):
    """Todos os textos visíveis de uma árvore de controles."""
    acc = [] if acc is None else acc
    for attr in ("value", "text", "label"):
        try:
            v = getattr(c, attr, None)
        except ValueError:      # ex.: ProgressBar com value indeterminado
            continue
        if isinstance(v, str) and v:
            acc.append(v)
    for attr in ("controls", "actions"):
        for f in getattr(c, attr, None) or []:
            textos(f, acc)
    for attr in ("content", "title"):
        f = getattr(c, attr, None)
        if f is not None and not isinstance(f, str):
            textos(f, acc)
    return acc


def carregar_partida(ui):
    ui._internos.txt_partida.value = "9100001"
    ui._internos.buscar_partida()
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))


def carregar_jogador(ui):
    ui._internos.txt_jogador.value = "2512789"
    ui._internos.buscar_jogador()
    ui.tratar(("rp_jogador", rp.parse_jogador(ler("jogador.html"))))


def dialogo(ui):
    assert ui.page.open.called, "o diálogo de confirmação deveria ter aberto"
    return ui.page.open.call_args[0][0]


# ------------------------------------------------------------------ busca
def test_busca_com_id_invalido_nao_chama_o_robo(ui):
    for ruim in ("", "abc", "0", "-3"):
        ui._internos.txt_partida.value = ruim
        ui._internos.buscar_partida()
    assert WorkerFalso.ultimo is None or WorkerFalso.ultimo.comandos == []
    assert len(ui.avisos) == 4


def test_busca_valida_enfileira_so_leitura(ui):
    ui._internos.txt_partida.value = "9100001"
    ui._internos.buscar_partida()
    assert WorkerFalso.ultimo.comandos == [{"tipo": "buscar_partida", "id": 9100001}]


def test_resultado_da_busca_monta_dez_campos(ui):
    carregar_partida(ui)
    assert len(ui._internos.campos_p) == 10
    assert ui._internos.campos_p[9000001]["pontos"] == -12


def test_partida_inexistente_nao_libera_envio(ui):
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida_inexistente.html"))))
    ui._internos.enviar_partida_click()
    assert not ui.page.open.called and any("Busque" in a for a in ui.avisos)


def test_triagem_em_andamento_bloqueia_o_rp(ui):
    ui.estado["triagem"] = True
    ui._internos.txt_partida.value = "9100001"
    ui._internos.buscar_partida()
    assert WorkerFalso.ultimo is None or WorkerFalso.ultimo.comandos == []
    assert any("triagem" in a.lower() for a in ui.avisos)


# ------------------------------------------------------------------ validação antes do diálogo
@pytest.mark.parametrize("valor", ["abc", "0", "1.5", "500", "--3"])
def test_valor_invalido_bloqueia_sem_abrir_dialogo(ui, valor):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = valor
    ui._internos.enviar_partida_click()
    assert not ui.page.open.called and ui.avisos
    assert WorkerFalso.ultimo.comandos[-1]["tipo"] == "buscar_partida"


def test_sem_nenhum_valor_nao_abre_dialogo(ui):
    carregar_partida(ui)
    ui._internos.enviar_partida_click()
    assert not ui.page.open.called and any("ao menos um" in a for a in ui.avisos)


def test_limite_configuravel_vale_na_tela(ui):
    carregar_partida(ui)
    ui.estado["limite"] = "10"
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    assert not ui.page.open.called and any("limite" in a.lower() for a in ui.avisos)


# ------------------------------------------------------------------ confirmação obrigatória
def test_envio_sai_direto_sem_tela_de_confirmacao(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.campos_p[9000005]["campo"].value = "-9"
    ui._internos.enviar_partida_click()
    assert not ui.page.open.called                       # nenhuma confirmação extra
    cmd = WorkerFalso.ultimo.comandos[-1]
    assert cmd["tipo"] == "enviar_partida" and cmd["confirmado"] is True and cmd["id"] == 9100001
    assert cmd["quantidades"] == {9000001: 12, 9000005: -9} and cmd["motivo"] == ""


def test_motivo_escolhido_vai_no_envio(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    dd = [c for c in _todos(ui.pagina_partida) if isinstance(c, ft.Dropdown)][0]
    dd.value = "toxicity"
    ui._internos.enviar_partida_click()
    assert WorkerFalso.ultimo.comandos[-1]["motivo"] == "toxicity"


def _todos(c, acc=None):
    acc = [] if acc is None else acc
    acc.append(c)
    for attr in ("controls", "actions"):
        for f in getattr(c, attr, None) or []:
            _todos(f, acc)
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        _todos(f, acc)
    return acc


# ------------------------------------------------------------------ duplicidade
def test_repeticao_na_sessao_nao_envia_de_novo(ui):
    carregar_partida(ui)
    w = WorkerFalso.ultimo
    w.registro.marcar(rp.RegistroSessao.chave_partida(9100001, {9000001: 12}, ""))
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    assert all(c["tipo"] != "enviar_partida" for c in w.comandos) and any("já foi enviada" in a for a in ui.avisos)


# ------------------------------------------------------------------ por jogador
def test_jogador_negativo_envia_direto(ui):
    carregar_jogador(ui)
    ui._internos.txt_qtd_j.value = "-10"
    ui._internos.enviar_jogador_click()
    assert not ui.page.open.called
    cmd = WorkerFalso.ultimo.comandos[-1]
    assert cmd["tipo"] == "enviar_jogador" and cmd["quantidade"] == -10 and cmd["confirmado"] is True


@pytest.mark.parametrize("valor", ["", "x", "0", "-101", "1.5"])
def test_jogador_valor_invalido_nao_abre_dialogo(ui, valor):
    carregar_jogador(ui)
    ui._internos.txt_qtd_j.value = valor
    ui._internos.enviar_jogador_click()
    assert not ui.page.open.called and ui.avisos


def test_jogador_sem_busca_previa_nao_envia(ui):
    ui._internos.txt_qtd_j.value = "5"
    ui._internos.enviar_jogador_click()
    assert not ui.page.open.called and any("Busque" in a for a in ui.avisos)


def test_desafio_altera_direto_sem_digitar(ui):
    carregar_jogador(ui)
    botoes = [c for c in _todos(ui.pagina_jogador) if isinstance(c, ft.OutlinedButton) and "Desafio" in (c.text or "")]
    botoes[0].on_click(None)
    assert not ui.page.open.called
    cmd = WorkerFalso.ultimo.comandos[-1]
    assert cmd["tipo"] == "alterar_desafio" and cmd["texto_digitado"] == "confirmar" and cmd["valor"] == 2


# ------------------------------------------------------------------ resultados
def test_resultado_por_jogador_atualiza_a_lista_e_destrava(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    ui.tratar(("rp_resultado", {"jogador": 9000001, "quantidade": 12, "estado": "confirmado", "mensagem": "ok",
                                "rating_antes": 1000, "rating_depois": 1012, "detalhe": ""}))
    ui.tratar(("rp_fim", {"sucesso": 1, "erro": 0}))
    texto = " ".join(textos(ui.pagina_partida))
    assert "Jogador 9000001" in texto and "1000 → 1012" in texto and "1 devolvido" in texto


def test_erro_do_worker_aparece_e_nao_trava(ui):
    carregar_partida(ui)
    ui.tratar(("rp_erro", "enviar_partida", "Partida não encontrada na GC."))
    assert any("Partida não encontrada" in a for a in ui.avisos)


# ------------------------------------------------------------------ partida já devolvida (atividades do perfil)
def test_pagina_com_atividade_de_partida_ja_devolvida():
    html = ("<div>Rating Points alterados na partida: 23847051 - (Anterior: 1400 - Atual: 1416 - Diferenca: 16) - Admin #263622.</div>"
            "<div>Rating Points alterados na partida: 111 - (Anterior: 1500 - Atual: 1490 - Diferenca: -10) - Admin #1.</div>")
    assert rp.partidas_devolvidas_na_pagina(html) == {23847051}        # retirada não conta como devolução
    assert rp.partidas_devolvidas_na_pagina("<p>nada</p>") == set()
    assert rp.partidas_devolvidas_na_pagina("") == set()


def test_contorno_da_linha_verde_devolvendo_vermelho_retirando_cinza_zerado(ui):
    carregar_partida(ui)
    d = ui._internos.campos_p[9000001]
    linha = d["pintar"].__closure__ and next(c.cell_contents for c in d["pintar"].__closure__
                                            if isinstance(c.cell_contents, ft.Container))
    cinza = linha.border.top.color
    d["campo"].value = "16"
    d["pintar"]()
    assert linha.border.top.color == rp_visoes.COLOR_SUCCESS and linha.border.top.width == 2
    d["campo"].value = "-5"
    d["pintar"]()
    assert linha.border.top.color == rp_visoes.COLOR_DANGER
    d["campo"].value = ""
    d["pintar"]()
    assert linha.border.top.color == cinza and linha.bgcolor is None and linha.opacity == 0.5   # zerado: apagado
    d["campo"].value = "16"
    d["pintar"]()
    assert linha.opacity == 1 and d["campo"].hint_text != "ex.: 12"          # sem exemplo que confunda
    ui._internos.campos_p[9000002]["campo"].value = ""      # quem não foi mexido continua cinza


def test_relatorio_em_popup_ao_terminar_lista_recebeu_pulado_e_erro(ui):
    carregar_partida(ui)
    ui._internos.st["nomes"][9000001] = {"nick": "Plati", "papel": ""}
    ui.tratar(("rp_resultado", {"jogador": 9000001, "estado": "confirmado", "quantidade": 40,
                                "rating_antes": 2603, "rating_depois": 2643}))
    ui.tratar(("rp_resultado", {"jogador": 9000002, "estado": "pulado", "quantidade": 12,
                                "detalhe": "já recebeu esta partida"}))
    ui.tratar(("rp_resultado", {"jogador": 9000003, "estado": "erro", "quantidade": 5, "detalhe": "GC recusou"}))
    assert not ui.page.open.called                       # só abre no fim
    ui.tratar(("rp_fim", {"sucesso": 1, "pulados": 1, "erro": 1}))
    dlg = dialogo(ui)
    txt = " ".join(textos(dlg))
    assert "Relatório da devolução de RP" in txt and "Plati" in txt and "2603 → 2643" in txt
    assert "já recebeu esta partida" in txt and "GC recusou" in txt and "Fechar" in txt
    assert "+40" in txt and "Total movimentado: +40 RP" in txt
    # o relatório não vaza para a próxima operação
    ui.page.open.reset_mock()
    ui.tratar(("rp_fim", {"sucesso": 0, "pulados": 0, "erro": 0}))
    assert "Plati" not in " ".join(textos(dialogo(ui)))
