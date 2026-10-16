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
def test_envio_so_acontece_depois_de_confirmar_e_o_dialogo_mostra_tudo(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.campos_p[9000005]["campo"].value = "-9"
    ui._internos.enviar_partida_click()
    d = dialogo(ui)
    t = " | ".join(textos(d))
    for esperado in ("9100001", "9000001", "+12", "devolver", "9000005", "-9", "retirar", "Motivo", "Sem notificação"):
        assert esperado in t, esperado
    assert all(c["tipo"] != "enviar_partida" for c in WorkerFalso.ultimo.comandos)   # ainda nada enviado
    d.actions[1].on_click(None)                                                      # Confirmar e enviar
    cmd = WorkerFalso.ultimo.comandos[-1]
    assert cmd["tipo"] == "enviar_partida" and cmd["confirmado"] is True and cmd["id"] == 9100001
    assert cmd["quantidades"] == {9000001: 12, 9000005: -9} and cmd["motivo"] == ""


def test_cancelar_nao_envia(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    dialogo(ui).actions[0].on_click(None)    # Cancelar
    assert all(c["tipo"] != "enviar_partida" for c in WorkerFalso.ultimo.comandos)


def test_motivo_notifica_e_aparece_no_dialogo(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    # o primeiro filho do card "Enviar" tem o dropdown; usamos o atributo direto via busca na árvore
    dd = [c for c in _todos(ui.pagina_partida) if isinstance(c, ft.Dropdown)][0]
    dd.value = "toxicity"
    ui._internos.enviar_partida_click()
    t = " | ".join(textos(dialogo(ui)))
    assert "Toxicidade" in t and "NOTIFICA" in t
    dialogo(ui).actions[1].on_click(None)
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
def test_repeticao_na_sessao_exige_marcar_a_caixa(ui):
    carregar_partida(ui)
    w = WorkerFalso.ultimo
    w.registro.marcar(rp.RegistroSessao.chave_partida(9100001, {9000001: 12}, ""))
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    d = dialogo(ui)
    assert "já foi enviada" in " ".join(textos(d))
    d.actions[1].on_click(None)              # sem marcar a caixa
    assert all(c["tipo"] != "enviar_partida" for c in w.comandos)
    caixa = [c for c in _todos(d) if isinstance(c, ft.Checkbox)][0]
    caixa.value = True
    d.actions[1].on_click(None)
    assert w.comandos[-1]["tipo"] == "enviar_partida"


# ------------------------------------------------------------------ por jogador
def test_jogador_negativo_mostra_retirar_e_envia_negativo(ui):
    carregar_jogador(ui)
    ui._internos.txt_qtd_j.value = "-10"
    ui._internos.enviar_jogador_click()
    d = dialogo(ui)
    t = " | ".join(textos(d))
    assert "2512789" in t and "-10" in t and "retirar" in t and "Rating atual: 1680" in t
    d.actions[1].on_click(None)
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


def test_desafio_exige_digitar_confirmar(ui):
    carregar_jogador(ui)
    botoes = [c for c in _todos(ui.pagina_jogador) if isinstance(c, ft.OutlinedButton) and "Desafio" in (c.text or "")]
    botoes[0].on_click(None)
    d = dialogo(ui)
    campo = [c for c in _todos(d) if isinstance(c, ft.TextField)][0]
    campo.value = "sim"
    d.actions[1].on_click(None)
    assert all(c["tipo"] != "alterar_desafio" for c in WorkerFalso.ultimo.comandos)
    campo.value = "confirmar"
    d.actions[1].on_click(None)
    cmd = WorkerFalso.ultimo.comandos[-1]
    assert cmd["tipo"] == "alterar_desafio" and cmd["texto_digitado"] == "confirmar" and cmd["valor"] == 2


# ------------------------------------------------------------------ resultados
def test_resultado_por_jogador_atualiza_a_lista_e_destrava(ui):
    carregar_partida(ui)
    ui._internos.campos_p[9000001]["campo"].value = "12"
    ui._internos.enviar_partida_click()
    dialogo(ui).actions[1].on_click(None)
    ui.tratar(("rp_resultado", {"jogador": 9000001, "quantidade": 12, "estado": "confirmado", "mensagem": "ok",
                                "rating_antes": 1000, "rating_depois": 1012, "detalhe": ""}))
    ui.tratar(("rp_fim", {"sucesso": 1, "erro": 0}))
    texto = " ".join(textos(ui.pagina_partida))
    assert "Jogador 9000001" in texto and "1000 → 1012" in texto and "1 com sucesso" in texto


def test_erro_do_worker_aparece_e_nao_trava(ui):
    carregar_partida(ui)
    ui.tratar(("rp_erro", "enviar_partida", "Partida não encontrada na GC."))
    assert any("Partida não encontrada" in a for a in ui.avisos)
