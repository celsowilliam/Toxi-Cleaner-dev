"""Inversão: depois de desbanir, a aba de punições precisa abrir mesmo se a página foi interrompida pelo recarregamento."""
import pytest

from modulos.garga import core


class _Pagina:
    def __init__(self, falhas):
        self.falhas = falhas      # quantas aberturas da tabela falham antes de funcionar
        self.visitas = 0
        self.esperas = []

    def wait_for_timeout(self, ms):
        self.esperas.append(ms)


def _motor(monkeypatch, falhas):
    pagina = _Pagina(falhas)
    motor = core.GargaEnforcer.__new__(core.GargaEnforcer)
    monkeypatch.setattr(motor, "_ir_para", lambda pg, url: setattr(pg, "visitas", pg.visitas + 1), raising=False)

    def abrir(pg):
        if pg.falhas > 0:
            pg.falhas -= 1
            raise TimeoutError("Page.wait_for_selector: Timeout 8000ms exceeded.")

    monkeypatch.setattr(core, "_abrir_punicoes", abrir)
    return motor, pagina


def test_recarrega_e_tenta_de_novo_quando_a_tabela_nao_aparece(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=1)
    motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 2


def test_desiste_depois_de_tres_tentativas(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=5)
    with pytest.raises(TimeoutError):
        motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 3


def test_abre_de_primeira_sem_recarregar(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=0)
    motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 1


TITULO = "ANALISANDO REPORT ID 186184\n"


class _PaginaResultado:
    def __init__(self, textos):
        self.textos = list(textos)

    def inner_text(self, seletor, timeout=0):
        return self.textos.pop(0) if len(self.textos) > 1 else self.textos[0]

    def wait_for_timeout(self, ms): pass
    def reload(self, **kw): pass


def _motor_sem_formulario(monkeypatch):
    motor = core.GargaEnforcer.__new__(core.GargaEnforcer)
    monkeypatch.setattr(motor, "_ler_formulario_resultado", lambda pg: (None, None, [], "", ""), raising=False)
    return motor


def test_confere_o_resultado_no_bloco_da_gc_mesmo_com_o_formulario_vazio(monkeypatch):
    motor = _motor_sem_formulario(monkeypatch)
    pg = _PaginaResultado([TITULO + "Resultado do Report:\nResultado:\nCartão 1\nComentário:\nCelso - toxicidade\nResultado da analise:\n"])
    assert motor._resultado_gravado(pg, "186184", "Cartão 1", "Celso - toxicidade") is True


def test_aceita_o_bloco_aparecendo_so_depois_de_um_instante(monkeypatch):
    motor = _motor_sem_formulario(monkeypatch)
    pg = _PaginaResultado([TITULO, TITULO + "Resultado do Report:\nResultado da analise:\n",
                           TITULO + "Resultado do Report:\nResultado:\nCartão 1\nComentário:\nCelso - toxicidade\nResultado da analise:\n"])
    assert motor._resultado_gravado(pg, "186184", "Cartão 1", "Celso - toxicidade") is True


def test_nao_confirma_quando_o_bloco_tem_outro_resultado(monkeypatch):
    motor = _motor_sem_formulario(monkeypatch)
    pg = _PaginaResultado([TITULO + "Resultado do Report:\nResultado:\nAlerta\nComentário:\nC\nResultado da analise:\n"])
    assert motor._resultado_gravado(pg, "186184", "Cartão 1", "Celso - toxicidade") is False
