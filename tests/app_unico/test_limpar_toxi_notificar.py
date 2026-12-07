"""App novo: sem Notificar não salva; clique incerto não repete. O Clássico segue como era (test_limpeza_rapida)."""
import time

import pytest

from modulos.toxi import limpar_app
from modulos.toxi.bot import actions
from modulos.toxi.toxi_flet import BotWorker
from tests.toxi.test_limpeza_rapida import _Driver, _Elemento, _Espera, _Select
from toxigarga_core import erros
from toxigarga_core.acoes import classico


@pytest.fixture
def pagina(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(actions, "WebDriverWait", _Espera)
    monkeypatch.setattr(actions, "Select", _Select)
    monkeypatch.setattr(actions, "checar_elemento", lambda el: None)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    for nome in ("_recarregar_report", "_conferir_alvo", "_conferir_pendente", "_conferir_em_aba_nova"):
        monkeypatch.setattr(actions, nome, lambda *a: None)
    monkeypatch.setattr(actions, "_esperar_gravacao", lambda *a, **k: True)
    driver = _Driver()
    _Espera.sequencia = [_Elemento("select")] + [driver.notificar] * 3 + [driver.salvar]
    return driver


def _marcar(driver):
    config = {"resultado_invalido_texto_opcao": "Inválido", "comentario_staff_template": "Staff {inicial}"}
    with classico.como_app():
        actions.marcar_como_invalido(driver, config, "C", True, report_id="186196", exigir_notificacao=True)


def _clicados(driver):
    return [el.nome for script, el in driver.scripts if "click()" in script]


def test_botao_barrado_nao_salva(pagina, monkeypatch):
    def checar(el):
        if el.nome == "notificar":
            raise RuntimeError("barrado")

    monkeypatch.setattr(actions, "checar_elemento", checar)
    with pytest.raises(actions.NotificarFalhou) as e:
        _marcar(pagina)
    assert _clicados(pagina) == [] and e.value.houve_clique is False
    assert "Nada foi gravado" in erros.frase(e.value, "Ao gravar o Inválido", False)


def test_clique_que_falha_nao_repete_nem_salva(pagina):
    normal = pagina.execute_script

    def script(s, *args):
        normal(s, *args)
        if "click()" in s:
            raise RuntimeError("navegador caiu")

    pagina.execute_script = script
    with pytest.raises(actions.NotificacaoIncerta) as e:
        _marcar(pagina)
    assert _clicados(pagina) == ["notificar"] and e.value.houve_clique is True
    assert "Não sei se o jogador foi notificado" in erros.frase(e.value, "Ao gravar o Inválido", None)


def test_so_o_app_novo_exige():
    assert limpar_app.MotorLimparApp.EXIGE_NOTIFICAR is True and BotWorker.EXIGE_NOTIFICAR is False


@pytest.mark.parametrize("notificar,clicados", [(False, ["salvar"]), (True, ["notificar", "salvar"])])
def test_duplicado_so_notifica_quando_a_regra_manda(pagina, notificar, clicados):
    _Espera.sequencia = [_Elemento("select")] + ([pagina.notificar] if notificar else []) + [pagina.salvar]
    config = {"resultado_invalido_texto_opcao": "Inválido", "comentario_staff_template": "Staff {inicial}"}
    with classico.como_app():
        actions.marcar_como_invalido(pagina, config, "C", True, report_id="186196", exigir_notificacao=True,
                                     eh_duplicado=True, notificar=notificar)
    assert _clicados(pagina) == clicados
