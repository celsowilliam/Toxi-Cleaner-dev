"""Win+V: quando o app cola o histórico por conta própria (lógica pura, sem Windows)."""
from app import colar_historico as ch


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _win_v(e):
    e.tecla(ch.VK_LWIN, True, False, False)
    e.tecla(ch.VK_V, True, False, False)
    e.tecla(ch.VK_V, False, False, False)
    e.tecla(ch.VK_LWIN, False, False, False)


def test_ctrl_v_injetado_depois_do_win_v_cola_o_historico():
    e = ch._Estado()
    _win_v(e)
    assert e.tecla(ch.VK_V, True, True, True) is True
    assert e.tecla(ch.VK_V, True, True, True) is False        # só uma vez por escolha


def test_ctrl_v_do_teclado_ou_injetado_sem_win_v_nao_e_tratado():
    e = ch._Estado()
    assert e.tecla(ch.VK_V, True, False, True) is False        # Ctrl+V comum: o Flutter cola sozinho
    assert e.tecla(ch.VK_V, True, True, True) is False         # injetado sem Win+V antes (outro programa)


def test_esc_ou_ctrl_v_comum_fecham_o_painel_e_outra_janela_nao_vale():
    e = ch._Estado()
    _win_v(e)
    e.tecla(ch.VK_ESC, True, False, True)
    assert e.tecla(ch.VK_V, True, True, True) is False
    _win_v(e)
    assert e.tecla(ch.VK_V, True, True, False) is False        # janela da frente não é a do app


def test_painel_esquecido_por_muito_tempo_nao_cola():
    r = Relogio()
    e = ch._Estado(agora=r)
    _win_v(e)
    r.t = ch.PAINEL_ABERTO_SEG + 1
    assert e.tecla(ch.VK_V, True, True, True) is False


def test_texto_vira_eventos_unicode_com_quebra_de_linha_e_emoji():
    assert ch.eventos_de_texto("aé") == [("u", ord("a")), ("u", ord("é"))]
    assert ch.eventos_de_texto("a\r\nb") == [("u", ord("a")), ("enter",), ("u", ord("b"))]
    assert ch.eventos_de_texto("\x07x") == [("u", ord("x"))]   # controle descartado
    assert len(ch.eventos_de_texto("😀")) == 2                  # par substituto (UTF-16)
    assert len(ch.eventos_de_texto("x" * 50000)) == ch.LIMITE_TEXTO


def test_so_a_janela_do_app_recebe_o_texto():
    assert ch.eh_janela_do_app("ToxiCleaner + Garga Intel v1.6", "FLUTTER_RUNNER_WIN32_WINDOW")
    assert not ch.eh_janela_do_app("ToxiCleaner - Explorador de Arquivos", "CabinetWClass")
    assert not ch.eh_janela_do_app("ToxiCleaner + Garga Intel - Edge", "Chrome_WidgetWin_1")
    assert not ch.eh_janela_do_app("Outro app Flutter", "FLUTTER_RUNNER_WIN32_WINDOW")


def test_nao_digita_se_o_foco_saiu_do_app(monkeypatch):
    digitados = []
    monkeypatch.setattr(ch.time, "sleep", lambda s: None)
    monkeypatch.setattr(ch, "ler_texto_da_area", lambda: "senha copiada")
    monkeypatch.setattr(ch, "digitar", digitados.append)
    monkeypatch.setattr(ch, "janela_do_app_na_frente", lambda: False)
    ch.colar_do_historico()
    assert digitados == []


def test_instalar_duas_vezes_liga_um_gancho_so(monkeypatch):
    ligados = []
    monkeypatch.setattr(ch, "_instalado", False)
    monkeypatch.setattr(ch.sys, "platform", "win32")
    monkeypatch.setattr(ch, "_gancho", lambda: ligados.append(1))
    ch.instalar()
    ch.instalar()
    for t in ch.threading.enumerate():
        if t.name == "colar-historico":
            t.join(1)
    assert ligados == [1]
