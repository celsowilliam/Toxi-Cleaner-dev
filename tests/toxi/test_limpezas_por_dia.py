"""Histórico GC > Limpezas por dia: os reports de um dia reportado na mesma forma da lista da sessão."""
import flet as ft

from modulos.toxi import limpezas_por_dia as lpd
from modulos.toxi.resumo import categoria_do_status


def _item(rid, dia, grupo, resultado="", motivo="", **extra):
    return {"id": str(rid), "data_report": dia, "grupo": grupo, "resultado": resultado, "motivo": motivo, **extra}


ITENS = [
    _item(187011, "04/11/2026", "link", "Link inválido", "Troll"),
    _item(187005, "04/11/2026", "hack", "Hack/Smurf"),
    _item(187004, "04/11/2026", "sem_prova", "Sem provas"),
    _item(187010, "04/11/2026", "aprovados", "Válido", "Racismo, Tóxico"),
    _item(187006, "04/11/2026", "revisao", "Revisão manual", "Xenofobia, Tóxico"),
    _item(187007, "04/11/2026", "hack", "Hack"),
    _item(187020, "05/11/2026", "smurf", "Smurf"),
    _item(187021, "05/11/2026", "outros", "Erro de leitura"),
    _item(186000, "sem data", "aprovados", "Válido"),
]


def test_status_igual_ao_card_da_sessao_e_na_categoria_certa():
    esperado = {
        "187010": ("válido ✅", "valido"), "187005": ("Inválido - Hack/Smurf ❌", "hacksmurf"),
        "187007": ("Inválido - Hack ❌", "hack"), "187020": ("Inválido - Smurf ❌", "smurf"),
        "187006": ("Revisão Manual ⚠️", "revisao"), "187021": ("Erro de leitura", "erro"),
        "187011": ("inválido ❌", "invalido"), "187004": ("inválido ❌", "invalido"),
    }
    for item in ITENS[:-1]:
        status, _ = lpd.status_do_item(item)
        assert (status, categoria_do_status(status)) == esperado[item["id"]], item["id"]
    assert lpd.status_do_item(ITENS[0])[1] == "Link inválido · Troll"
    assert lpd.status_do_item(ITENS[3])[1] == "Racismo, Tóxico"


def test_duplicado_mostra_o_report_original():
    item = _item(187030, "04/11/2026", "duplicado", "Duplicado", registro={"duplicado_de": "187001"})
    assert lpd.status_do_item(item) == ("inválido ❌", "Duplicado do #187001")


def test_dias_do_mais_recente_com_quantidade_e_sem_data_invalida():
    assert lpd.dias(ITENS) == [("05/11/2026", 2), ("04/11/2026", 6)]
    assert lpd.dias(ITENS, limite=1) == [("05/11/2026", 2)]


def test_reports_do_dia_na_ordem_em_que_foram_limpos():
    assert [i["id"] for i in lpd.do_dia(ITENS, "04/11/2026")] == ["187004", "187005", "187006", "187007", "187010", "187011"]


class _Pagina:
    def __init__(self):
        self.abertos = []

    def open(self, dlg):
        self.abertos.append(dlg)

    def close(self, dlg):
        pass

    def update(self):
        pass


def _textos(controle):
    achados = []

    def visitar(c):
        if isinstance(c, ft.Text):
            achados.append(c.value)
        for f in getattr(c, "controls", None) or []:
            visitar(f)
        f = getattr(c, "content", None)
        if f is not None and not isinstance(f, str):
            visitar(f)
    visitar(controle)
    return achados


def test_clicar_no_dia_abre_a_lista_com_filtros_e_o_filtro_funciona():
    pagina, abertos = _Pagina(), []
    ui = lpd.construir(pagina, lambda: ITENS, abrir_report=abertos.append)
    ui.renderizar()
    assert [_textos(c)[0] for c in ui.linha_dias.controls] == ["05/11  ·  2", "04/11  ·  6"]
    ui.linha_dias.controls[1].on_click(None)
    dlg = pagina.abertos[-1]
    chips, lista = dlg.content.controls
    rotulos = [_textos(c)[0] for c in chips.controls]
    assert rotulos == ["Todos  6", "Válidos  1", "Hack  1", "Smurf  0", "Hack/Smurf  1", "Outros inválidos  2", "Revisão  1"]
    assert len(lista.controls) == 6
    chips.controls[1].on_click(None)            # só os válidos
    assert len(lista.controls) == 1 and "#187010" in _textos(lista)
    lista.controls[0].on_click(None)            # clicar no report abre na GC
    assert abertos == ["187010"]


def test_limpezas_tem_aba_propria_no_historico_e_saiu_da_aba_reports_gc(monkeypatch):
    from modulos.toxi import visoes
    from tests.toxi.test_analisar_ui import WorkerFalso
    from tests.toxi.test_nome_obrigatorio import PaginaFalsa
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    vs = {v.id: v for v in visoes.criar_visoes(PaginaFalsa(), None)}
    aba = vs["toxi.limpezas"]
    assert (aba.aba_de, aba.rotulo_aba, aba.ordem_aba) == ("historico", "Limpezas por dia", 2)
    assert vs["toxi.historico"].ordem_aba < aba.ordem_aba
    assert "Limpezas por dia" not in _textos(vs["toxi.historico"].controle)
    assert "Limpezas por dia" in _textos(aba.controle)
    aba.ao_mostrar()                     # abrir a aba lê o que está salvo, sem erro
