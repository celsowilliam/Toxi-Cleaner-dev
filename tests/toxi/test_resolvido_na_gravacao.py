"""Trava "report já resolvido" nos cliques que gravam do Clássico (Notificar, Salvar, Salvar de novo e o modal manual).

Página falsa no formato do site, sem navegador e sem rede. O registro de ações é o de verdade, isolado por teste. Cada
teste falha sem a trava: sem `resolvido.exigir_pendente` antes dos cliques, o robô clicaria em Salvar num report resolvido.
"""
import pytest

from modulos.toxi.bot import actions
from toxigarga_core.acoes import classico, resolvido
from toxigarga_core.acoes.registro import RegistroAcoes
from tests.toxi.abas_falsas import AbasFalsas

SEQ = []    # elementos que o WebDriverWait falso devolve antes do padrão "salvar" (ex.: o botão Notificar)
REPORT = "186196"
CONFIG = {"url_analisar_template": "https://gc/analisar/{id}", "resultado_invalido_texto_opcao": "Inválido",
          "comentario_staff_template": "Staff {inicial}"}
COMENTARIO = "Staff C - Link inválido"


def _pendente():
    return f"ANALISANDO REPORT ID: {REPORT}\nResultado da analise:\n"


def _resolvido(comentario=""):
    return f"ANALISANDO REPORT ID: {REPORT}\nResultado do Report:\nResultado: Inválido\nComentário:\n{comentario}\nResultado da analise:\n"


class _Campo:
    def __init__(self, site):
        self.site, self.nome = site, "campo"

    def clear(self): pass

    def send_keys(self, *_):
        self.site.preenchido = True


class _El:
    def __init__(self, nome="el"):
        self.nome, self.text = nome, ""


class _Site(AbasFalsas):
    """`resolve_apos_preencher`: outra pessoa resolve o report enquanto o robô preenche.
    `resolve_apos_notificar`: a GC resolve o report logo depois do clique em Notificar (furo entre Notificar e Salvar).
    `resolve_apos_cliques`: depois do N-ésimo clique em Salvar, a página mostra o report resolvido por outro (sem o nosso
    comentário). `grava_no_clique`: em qual clique de Salvar o nosso comentário aparece. `sem_aba`: não abre aba nova."""

    def __init__(self, resolvido_na_leitura=None, resolve_apos_preencher=False, resolve_apos_cliques=None,
                 grava_no_clique=None, formulario=True, resolve_apos_notificar=False, sem_aba=False):
        self.resolvido_na_leitura = resolvido_na_leitura
        self.resolve_apos_preencher = resolve_apos_preencher
        self.resolve_apos_cliques = resolve_apos_cliques
        self.resolve_apos_notificar = resolve_apos_notificar
        self.grava_no_clique = grava_no_clique
        self.formulario = formulario
        self._abas()["sem_aba"] = sem_aba
        self.preenchido = False
        self.leituras = 0
        self.gets = 0
        self.cliques = []

    def get(self, url):
        self.gets += 1

    def execute_script(self, script, *args):
        if "click" in script and args:
            self.cliques.append(args[0].nome)

    def _pagina(self):
        self.leituras += 1
        if not self.formulario:
            return f"ANALISANDO REPORT ID: {REPORT}\n"
        if self.grava_no_clique and self.cliques.count("salvar") >= self.grava_no_clique:
            return _resolvido(COMENTARIO)
        if self.resolve_apos_notificar and "notificar" in self.cliques:
            return _resolvido("")
        if self.resolve_apos_cliques is not None and self.cliques.count("salvar") >= self.resolve_apos_cliques:
            return _resolvido("Outro comentário")
        if self.resolvido_na_leitura is not None and self.leituras >= self.resolvido_na_leitura:
            return _resolvido("")
        if self.resolve_apos_preencher and self.preenchido:
            return _resolvido("")
        return _pendente()

    def find_element(self, by, valor):
        if valor == "body":
            return type("Corpo", (), {"text": self._pagina()})()
        if valor == "staffComments":
            return _Campo(self)
        return _El("campo")


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    SEQ.clear()

    class Espera:
        def __init__(self, driver, timeout): pass
        def until(self, cond): return _El(SEQ.pop(0) if SEQ else "salvar")

    class Select:
        def __init__(self, el): pass
        def select_by_visible_text(self, t): pass
        options = []

    relogio = {"t": 0.0}
    monkeypatch.setattr(actions, "WebDriverWait", Espera)
    monkeypatch.setattr(actions, "Select", Select)
    monkeypatch.setattr(actions, "checar_elemento", lambda el: None)
    monkeypatch.setattr(actions.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s))
    monkeypatch.setattr(actions.time, "monotonic", lambda: relogio["t"])


def _notificar_e_salvar(site):
    """Caminho normal (não silencioso): Notificar primeiro, depois Salvar. Sequência do Espera: select, notificar, salvar."""
    SEQ[:] = ["select", "notificar"]
    return actions.marcar_como_invalido(site, CONFIG, "C", True, motivo="Link inválido", report_id=REPORT)


def _invalidar(site, modo_automatico=True, **k):
    return actions.marcar_como_invalido(site, CONFIG, "C", modo_automatico, eh_hack=True, motivo="Link inválido",
                                        report_id=REPORT, **k)


def estado():
    return RegistroAcoes().estado_de(classico.TIPO_RESULTADO, REPORT, ["0"])


def test_pendente_grava_normalmente_e_fica_feito():
    """Controle: com o report pendente, a trava deixa passar e o resultado é gravado uma vez."""
    site = _Site(grava_no_clique=1)
    _invalidar(site)
    assert site.cliques == ["salvar"] and estado() == "feito"


def test_resolvido_antes_de_preencher_nao_clica_em_nada():
    site = _Site(resolvido_na_leitura=1)
    with pytest.raises(resolvido.NaoPendente) as e:
        _invalidar(site)
    assert e.value.motivo == resolvido.RESOLVIDO
    assert site.cliques == [] and estado() == "falhou"        # nada clicado: a ação fica livre


def test_duvida_sem_o_formulario_nao_clica_em_nada():
    site = _Site(formulario=False)
    with pytest.raises(resolvido.NaoPendente) as e:
        _invalidar(site)
    assert e.value.motivo == resolvido.DUVIDA
    assert site.cliques == [] and estado() == "falhou"


def test_resolvido_enquanto_preenche_para_antes_de_salvar():
    site = _Site(resolve_apos_preencher=True, grava_no_clique=1)
    with pytest.raises(resolvido.NaoPendente) as e:
        _invalidar(site)
    assert e.value.motivo == resolvido.RESOLVIDO
    assert site.cliques == [] and estado() == "falhou"


def test_resolvido_depois_do_nosso_salvar_nao_salva_de_novo_e_fica_incerto():
    """O primeiro Salvar foi clicado e a GC não mostrou o nosso comentário; antes de repetir, a página já está resolvida."""
    site = _Site(resolve_apos_cliques=1)
    with pytest.raises(resolvido.NaoPendente) as e:
        _invalidar(site)
    assert e.value.motivo == resolvido.RESOLVIDO
    assert site.cliques == ["salvar"], "o Salvar de novo não pode acontecer"
    assert estado() == "incerto"                              # clicamos: pode ter gravado


def test_manual_resolvido_para_antes_do_modal_da_staff():
    site = _Site(resolvido_na_leitura=1)
    chamadas = []
    with pytest.raises(resolvido.NaoPendente):
        _invalidar(site, modo_automatico=False, callback_aguardar_manual=lambda: chamadas.append(1) or True)
    assert chamadas == [] and site.cliques == []


# ------------------------------------------------------------------ furo entre Notificar e Salvar (conferência em aba nova)
def test_resolvido_entre_notificar_e_salvar_nao_salva_e_fica_incerto():
    """Sem a conferência antes do Salvar, depois do Notificar o robô salvaria num report que a GC já resolveu."""
    site = _Site(resolve_apos_notificar=True, grava_no_clique=1)
    with pytest.raises(resolvido.NaoPendente) as e:
        _notificar_e_salvar(site)
    assert e.value.motivo == resolvido.RESOLVIDO
    assert site.cliques == ["notificar"], "o Salvar não pode acontecer"
    assert estado() == "incerto"                              # já clicamos em Notificar
    assert site.current_window_handle == "original"           # a aba original voltou, mesmo depois do erro


def test_notificar_pendente_confere_em_aba_nova_e_salva_uma_vez():
    site = _Site(grava_no_clique=1)
    _notificar_e_salvar(site)
    assert site.cliques == ["notificar", "salvar"] and estado() == "feito"
    assert site._abas()["novas"] == 1 and site._abas()["fechadas"] == 1, "a conferência usa uma aba e a fecha"
    assert site.current_window_handle == "original"


def test_sem_aba_nova_depois_do_notificar_nao_salva_e_fica_incerto():
    site = _Site(grava_no_clique=1, sem_aba=True)
    with pytest.raises(RuntimeError, match="aba nova"):
        _notificar_e_salvar(site)
    assert site.cliques == ["notificar"] and estado() == "incerto"


def test_sem_o_select_na_pagina_nao_clica_em_nada():
    """O texto parece pendente, mas a página não terminou de carregar: sem o select, é dúvida."""
    site = _Site(grava_no_clique=1)
    site.sem_select = True
    with pytest.raises(resolvido.NaoPendente) as e:
        _invalidar(site)
    assert e.value.motivo == resolvido.DUVIDA
    assert site.cliques == [] and estado() == "falhou"
