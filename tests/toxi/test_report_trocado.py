"""Caso do report 186184: depois de Salvar, a GC volta uma página no histórico e essa volta caía em cima do report seguinte.
O robô lia a página errada, chamava de "duplicado" e gravava nela. Aqui o robô só lê e grava com o cabeçalho conferido."""
import pytest

from modulos.toxi.bot import actions, duplicados, scraper
from toxigarga_core.acoes import resolvido
from tests.toxi.abas_falsas import AbasFalsas

CONFIG = {
    "url_analisar_template": "https://gc/analisar/{id}",
    "resultado_invalido_texto_opcao": "Inválido",
    "comentario_staff_template": "Bot - {inicial}",
}
COMENTARIO = "Bot - Celso - Duplicado"


class _El:
    def __init__(self, nome="el", texto=""):
        self.nome, self.text = nome, texto

    def clear(self): pass
    def send_keys(self, *_): pass


class _Navegador(AbasFalsas):
    """Histórico como o de um navegador. `voltas_ao_salvar` imita a GC voltando páginas depois do Salvar."""

    def __init__(self, atual, voltas_ao_salvar=0):
        self.historico = [atual]
        self.voltas_ao_salvar = voltas_ao_salvar
        self.salvos = []
        self.gravados = set()
        self.notificados = []
        self.gets = 0
        self.ao_procurar_form = None

    @property
    def atual(self):
        return self.historico[-1]

    def get(self, url):
        self.gets += 1
        self.historico.append(url.rsplit("/", 1)[-1])

    def refresh(self):
        pass

    def find_element(self, by, valor):
        if valor == "body":
            if self.atual == "pendente":
                return _El(texto="REPORTS PENDENTES")
            texto = f"Toxicidade\nANALISANDO REPORT ID: {self.atual}\nResultado da analise:\n"
            if self.atual in self.gravados:
                texto = (f"ANALISANDO REPORT ID: {self.atual}\nResultado do Report:\nResultado: Inválido\n"
                         f"Comentário:\n{COMENTARIO}\nResultado da analise:\n")
            return _El(texto=texto)
        return _El("campo")

    def execute_script(self, script, *args):
        if "click" not in script or not args:
            return
        if args[0].nome == "salvar":
            self.salvos.append(self.atual)
            self.gravados.add(self.atual)
            for _ in range(self.voltas_ao_salvar):
                self.historico.pop()


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    class Espera:
        def __init__(self, driver, timeout): pass
        def until(self, cond): return _El("salvar")

    class Select:
        def __init__(self, el): pass
        def select_by_visible_text(self, t): pass
        options = []

    relogio = {"t": 0.0}
    monkeypatch.setattr(actions, "WebDriverWait", Espera)
    monkeypatch.setattr(actions, "Select", Select)
    monkeypatch.setattr(actions, "checar_elemento", lambda el: None)
    monkeypatch.setattr(actions.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s + 0.01))
    monkeypatch.setattr(actions.time, "monotonic", lambda: relogio["t"])


def _marcar(driver, numero):
    actions.marcar_como_invalido(driver, CONFIG, "Celso", True, eh_duplicado=True, motivo="Duplicado", report_id=numero)


@pytest.mark.parametrize("texto, esperado", [
    ("analise\nanalisando report id: 186184\nemail do reportante", "186184"),
    ("ANALISANDO REPORT ID: 186196", "186196"),
    ("Toxicidade Analisando report 1", "1"),
    ("Perfil do Reportante: 486239\nLink da Partida 28135731", None),
    ("", None),
])
def test_numero_do_cabecalho(texto, esperado):
    assert scraper.numero_na_pagina(texto) == esperado


def test_pagina_aberta_de_outro_report_nao_recebe_o_resultado():
    """O robô recarrega o report pedido antes de preencher: o resultado vai só para o 186196, nunca para o 186184."""
    d = _Navegador("186184")
    _marcar(d, "186196")
    assert d.salvos == ["186196"] and d.gets >= 1


def test_nao_clica_salvar_se_a_pagina_mudar_depois_de_preencher():
    d = _Navegador("186196")
    original = d.find_element
    chamadas = {"n": 0}

    def muda_na_terceira_leitura(by, valor):
        if valor == "body":
            chamadas["n"] += 1
            if chamadas["n"] == 3:
                d.historico.append("186184")
        return original(by, valor)

    d.find_element = muda_na_terceira_leitura
    with pytest.raises((scraper.ReportTrocado, resolvido.NaoPendente)):   # a conferência pega a página trocada
        _marcar(d, "186196")
    assert d.salvos == []


def test_grava_no_report_certo():
    d = _Navegador("186196")
    _marcar(d, "186196")
    assert d.salvos == ["186196"]


def test_se_a_gc_sair_da_pagina_depois_de_salvar_nao_salva_de_novo_em_outro_report():
    d = _Navegador("186184")
    d.get("https://gc/analisar/186196")
    d.voltas_ao_salvar = 1
    _marcar(d, "186196")
    assert d.salvos == ["186196"], "a confirmação reabre o report pela URL, sem gravar no 186184"
    assert d.atual == "186196"


def test_gc_voltou_para_a_lista_depois_de_salvar_confere_reabrindo_o_report():
    d = _Navegador("pendente")
    d.get("https://gc/analisar/186196")
    d.voltas_ao_salvar = 1
    _marcar(d, "186196")
    assert d.salvos == ["186196"] and d.gets >= 2, "a confirmação vem da página do report, não da lista"


def test_sem_provar_a_gravacao_nao_da_o_report_por_feito():
    d = _Navegador("186196")
    d.get = lambda url: d.historico.append("pendente")
    d.execute_script = lambda script, *args: d.historico.append("pendente") if "click" in script else None
    with pytest.raises(scraper.ReportTrocado):
        _marcar(d, "186196")


def test_ler_pagina_de_outro_report_nao_vira_duplicado_nem_entra_na_memoria(monkeypatch):
    class SemLabel:
        def __init__(self, *a): pass
        def until(self, cond): raise TimeoutError

    monkeypatch.setattr(scraper, "WebDriverWait", SemLabel)
    memoria = duplicados.MemoriaDuplicados()
    monkeypatch.setattr(scraper, "memoria_duplicados", memoria)
    with pytest.raises(scraper.ReportTrocado):
        scraper.ler_report_atual(_Navegador("186184"), report_id="186196")
    assert memoria._originais == {}


class _Abertura:
    """`paginas`: o número mostrado depois de cada `get` (None = página sem cabeçalho)."""

    def __init__(self, paginas):
        self.paginas = list(paginas)
        self.mostra = None
        self.gets = 0
        self.current_url = "https://gc/analisar/1"
        self.title = "CX Panel"

    def get(self, url):
        self.gets += 1
        self.mostra = self.paginas.pop(0)

    def find_elements(self, *_):
        return [object()]

    def find_element(self, by, valor):
        return _El(texto=f"ANALISANDO REPORT ID: {self.mostra}" if self.mostra else "Provas")


@pytest.fixture
def _sem_espera_ao_abrir(monkeypatch):
    monkeypatch.setattr(scraper, "ESPERA_CABECALHO_SEG", 0)
    monkeypatch.setattr(scraper._esperar_cabecalho, "__defaults__", (0, 0.2))


def test_abrir_reabre_quando_a_pagina_e_de_outro_report(_sem_espera_ao_abrir):
    d = _Abertura(["186184", "186196"])
    scraper.abrir_report_por_id(d, CONFIG, "186196")
    assert d.gets == 2


def test_abrir_desiste_sem_aceitar_a_pagina_errada(_sem_espera_ao_abrir):
    d = _Abertura(["186184"] * scraper.TENTATIVAS_ABRIR)
    with pytest.raises(scraper.ReportTrocado, match="era a do report #186184"):
        scraper.abrir_report_por_id(d, CONFIG, "186196")


def test_abrir_nao_aceita_pagina_sem_numero(_sem_espera_ao_abrir):
    d = _Abertura([None] * scraper.TENTATIVAS_ABRIR)
    with pytest.raises(scraper.ReportTrocado, match="sem número"):
        scraper.abrir_report_por_id(d, CONFIG, "186196")
