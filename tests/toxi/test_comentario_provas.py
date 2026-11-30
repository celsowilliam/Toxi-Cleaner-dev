"""Regras do comentário do robô: duplicado é Inválido e aponta o report válido; Drive sem acesso leva o link do print."""
import os
import queue
from types import SimpleNamespace

import pytest

from modulos.toxi import toxi_flet
from modulos.toxi.bot import actions, drive_check

CONFIG = {
    "url_analisar_template": "https://cx.gamersclub.com.br/admin/toxicidade/analisar/{id}",
    "resultado_invalido_texto_opcao": "Inválido",
    "comentario_staff_template": "Bot - {inicial}",
}
LINK = "https://drive.google.com/file/d/abc/view"
PRINT = "https://drive.google.com/file/d/print/view"


def test_duplicado_aponta_o_report_valido():
    motivo = actions.motivo_do_comentario("Duplicado", CONFIG, id_original=186184)
    assert motivo == "Duplicado - https://cx.gamersclub.com.br/admin/toxicidade/analisar/186184"


def test_sem_acesso_leva_o_link_do_print():
    motivo = actions.motivo_do_comentario("Link sem acesso", CONFIG, link_print=PRINT)
    assert motivo == f"Inválido - Sem acesso - {PRINT}"


def test_outros_motivos_nao_mudam():
    assert actions.motivo_do_comentario("Link inválido", CONFIG) == "Link inválido"


def test_duplicado_grava_como_invalido_sem_notificar(monkeypatch):
    escolhidos, cliques = [], []

    class Select:
        def __init__(self, el): pass
        def select_by_visible_text(self, texto): escolhidos.append(texto)

    class Espera:
        def __init__(self, *a): pass
        def until(self, cond): return SimpleNamespace(nome="salvar", clear=lambda: None, send_keys=lambda *a: None)

    class Driver:
        def find_element(self, by, valor):
            if valor == "body":
                return SimpleNamespace(text="sem bloco")
            return SimpleNamespace(nome="campo", clear=lambda: None, send_keys=lambda *a: None)

        def execute_script(self, script, *args):
            if "click" in script:
                cliques.append(args[0].nome)

    monkeypatch.setattr(actions, "Select", Select)
    monkeypatch.setattr(actions, "WebDriverWait", Espera)
    monkeypatch.setattr(actions, "checar_elemento", lambda el: None)
    monkeypatch.setattr(actions.time, "sleep", lambda s: None)
    # este teste é do texto do comentário e do Select: a página, a trava de pendente e a confirmação têm os próprios testes
    monkeypatch.setattr(actions, "_recarregar_report", lambda driver, config, report_id: None)
    monkeypatch.setattr(actions, "_conferir_alvo", lambda driver, report_id: None)
    monkeypatch.setattr(actions, "_conferir_pendente", lambda driver, report_id: None)
    monkeypatch.setattr(actions, "_conferir_em_aba_nova", lambda driver, config, report_id: None)
    monkeypatch.setattr(actions, "_esperar_gravacao", lambda *a, **k: True)
    actions.marcar_como_invalido(Driver(), CONFIG, "Celso", True, eh_duplicado=True, motivo="Duplicado - x", report_id="186196")
    assert escolhidos == ["Inválido"]
    assert cliques == ["salvar"]


class _Verificador:
    def __init__(self, avaliacao):
        self.avaliacao = avaliacao
        self.pediu_print = None

    def verificar(self, url, capturar=False):
        self.pediu_print = capturar
        return dict(self.avaliacao)


def _bot(verificador):
    bot = toxi_flet.BotWorker.__new__(toxi_flet.BotWorker)
    bot._drive = verificador
    bot.fila = queue.Queue()
    bot.log = lambda *_: None
    return bot


@pytest.fixture
def _print_local(tmp_path):
    caminho = tmp_path / "print.png"
    caminho.write_bytes(b"png")
    return str(caminho)


def _avaliar(bot, com_print=True):
    return bot._avaliar_drive(LINK, {"status": "valido"}, "186196", com_print=com_print)


def test_sem_acesso_com_print_enviado_invalida_e_guarda_o_link(monkeypatch, _print_local):
    from modulos.garga import core
    monkeypatch.setattr(core, "_enviar_drive", lambda caminho, interativo=True: PRINT if not interativo else None)
    bot = _bot(_Verificador({"link": LINK, "status": "sem_permissao", "motivo": "m", "print": _print_local}))
    r = _avaliar(bot)
    assert r["status"] == "invalido" and r["categoria"] == "Link sem acesso" and r["link_print"] == PRINT
    assert not os.path.exists(_print_local), "o print local é apagado depois do envio"


def test_sem_acesso_sem_conseguir_enviar_vai_para_revisao_manual(monkeypatch, _print_local):
    from modulos.garga import core

    def falha(*a, **k):
        raise RuntimeError("Drive das provas não conectado")

    monkeypatch.setattr(core, "_enviar_drive", falha)
    bot = _bot(_Verificador({"link": LINK, "status": "sem_permissao", "motivo": "m", "print": _print_local}))
    assert _avaliar(bot)["status"] == "ambiguo"
    assert not os.path.exists(_print_local)


def test_sem_acesso_sem_print_tirado_vai_para_revisao_manual():
    bot = _bot(_Verificador({"link": LINK, "status": "sem_permissao", "motivo": "m", "print": None}))
    assert _avaliar(bot)["status"] == "ambiguo"


def test_zona_de_teste_nao_tira_nem_envia_print(monkeypatch):
    from modulos.garga import core
    monkeypatch.setattr(core, "_enviar_drive", lambda *a, **k: pytest.fail("não pode enviar"))
    v = _Verificador({"link": LINK, "status": "sem_permissao", "motivo": "m"})
    r = _avaliar(_bot(v), com_print=False)
    assert v.pediu_print is False and r["status"] == "invalido"


def test_print_tira_foto_so_de_link_sem_permissao(monkeypatch):
    tirados = []

    class Driver:
        current_url = LINK

        def get(self, url): pass

    v = drive_check.VerificadorDrive("edge")
    v._driver, v.sessao_ok = Driver(), True
    monkeypatch.setattr(v, "_capturar_print", lambda url: tirados.append(url) or "p.png")
    monkeypatch.setattr(drive_check, "_texto_pagina", lambda d: ("t", "x"))
    monkeypatch.setattr(drive_check, "classificar_pagina", lambda *a: ("sem_permissao", "m"))
    assert v.verificar(LINK, capturar=True)["print"] == "p.png"
    assert v.verificar(LINK)  # sem pedir, não tira
    assert tirados == [LINK]
    monkeypatch.setattr(drive_check, "classificar_pagina", lambda *a: ("ok", "m"))
    assert "print" not in v.verificar(LINK, capturar=True)
    assert tirados == [LINK]


@pytest.mark.parametrize("resposta_do_script", [False, None])
def test_print_nao_e_tirado_se_sobrar_algo_que_identifique(resposta_do_script):
    class Driver:
        fotos = 0

        def execute_script(self, script, *args):
            return resposta_do_script

        def save_screenshot(self, caminho):
            Driver.fotos += 1
            return True

    v = drive_check.VerificadorDrive("edge")
    v._driver = Driver()
    assert v._capturar_print(LINK) is None
    assert Driver.fotos == 0


def test_print_de_outro_motivo_nao_sobe_para_o_link_publico(monkeypatch, _print_local):
    from modulos.garga import core
    monkeypatch.setattr(core, "_enviar_drive", lambda *a, **k: pytest.fail("não pode publicar"))

    class Dois:
        respostas = [{"link": LINK, "status": "so_demo", "motivo": "m"},
                     {"link": LINK, "status": "sem_permissao", "motivo": "m", "print": _print_local}]

        def verificar(self, url, capturar=False):
            return self.respostas.pop(0)

    bot = _bot(Dois())
    r = bot._avaliar_drive(f"{LINK} {LINK}2", {"status": "valido"}, "186196", com_print=True)
    assert r["categoria"] == "Link inválido" and r["link_print"] is None
    assert not os.path.exists(_print_local)


def test_credenciais_sem_login_nao_abrem_a_tela_do_google(monkeypatch):
    from modulos.garga import core
    monkeypatch.setattr(core, "carregar_criptografado", lambda *a: {})
    with pytest.raises(RuntimeError, match="não conectado"):
        core._credenciais_drive(interativo=False)
