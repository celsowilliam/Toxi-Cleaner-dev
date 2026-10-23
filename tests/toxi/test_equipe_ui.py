"""Tela de conexão com a equipe: GCID/nome validados, código nunca devolvido, erro sem vazar o segredo."""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

from app import equipe_ui
from toxigarga_core.cofre import pareamento as p

URL, CHAVE, CODIGO = "https://x.supabase.co", "anon", "tg_" + "ab" * 20
STRING = p.montar_string(URL, CHAVE, CODIGO)


def _form(estado, parear=None, notificar=None):
    guardado = {"cfg": estado}

    def _parear(texto, gcid, nome):
        g, n = p.validar_identidade(gcid, nome)
        if parear:
            parear(texto, g, n)
        guardado["cfg"] = SimpleNamespace(nome=n, gcid=g, codigo=CODIGO, url=URL, chave=CHAVE)
        return {"gcid": g, "nome": n}

    f = equipe_ui.construir_formulario(MagicMock(), carregar=lambda: guardado["cfg"], parear=_parear,
                                       desparear=lambda: guardado.update(cfg=None),
                                       notificar=notificar or (lambda: None), sincrono=True)
    return f, guardado


def test_nao_conectado_pede_codigo_gcid_e_nome():
    f, _ = _form(None)
    assert "ainda não está conectado" in f.status.value and f.btn_conectar.text == "Conectar" and not f.btn_desconectar.visible
    f.conectar()
    assert "Cole o código" in f.msg.value


def test_gcid_invalido_nao_conecta_e_nao_mostra_o_codigo():
    f, g = _form(None)
    f.campo_codigo.value, f.campo_gcid.value, f.campo_nome.value = STRING, "abc", "Ana"
    f.conectar()
    assert g["cfg"] is None and "GCID" in f.msg.value and CODIGO not in f.msg.value and STRING not in f.msg.value


def test_conecta_uma_vez_limpa_o_campo_do_codigo_e_avisa_quem_envia():
    avisos = []
    f, g = _form(None, notificar=lambda: avisos.append(1))
    f.campo_codigo.value, f.campo_gcid.value, f.campo_nome.value = STRING, "1234567", "Ana"
    f.conectar()
    assert f.campo_codigo.value == "" and f.status.value == "Conectado como Ana (GCID 1234567)"
    assert avisos == [1] and f.btn_desconectar.visible and g["cfg"].gcid == "1234567"


def test_trocar_so_o_nome_reaproveita_o_codigo_guardado():
    cfg = SimpleNamespace(nome="Ana", gcid="1234", codigo=CODIGO, url=URL, chave=CHAVE)
    recebido = []
    f, _ = _form(cfg, parear=lambda t, g, n: recebido.append(t))
    f.campo_nome.value = "Ana Souza"
    f.conectar()                                   # campo do código vazio
    assert recebido == [STRING] and "Ana Souza" in f.status.value


def test_desconectar_limpa_tudo():
    cfg = SimpleNamespace(nome="Ana", gcid="1234", codigo=CODIGO, url=URL, chave=CHAVE)
    f, g = _form(cfg)
    f.desconectar()
    assert g["cfg"] is None and "ainda não está conectado" in f.status.value and f.campo_gcid.value == ""


def test_erro_do_servidor_aparece_sem_vazar_o_codigo():
    def recusa(*_):
        raise p.ErroPareamento("o servidor não aceitou este código da equipe (confira se é o atual)")

    f, g = _form(None, parear=recusa)
    f.campo_codigo.value, f.campo_gcid.value, f.campo_nome.value = STRING, "1234", "Ana"
    f.conectar()
    assert g["cfg"] is None and "não aceitou" in f.msg.value and CODIGO not in f.msg.value


def test_dialogo_de_primeira_vez_nao_abre_conectado_e_respeita_adiar():
    pagina = MagicMock()
    pagina.client_storage.get.return_value = False
    guardado = os.environ.pop("PYTEST_CURRENT_TEST", None)     # o guarda de teste do módulo não vale aqui
    try:
        assert equipe_ui.avisar_primeira_vez(pagina, carregar=lambda: object()) is None
        dlg = equipe_ui.avisar_primeira_vez(pagina, carregar=lambda: None)
        assert dlg is not None and pagina.open.called
        dlg.actions[0].on_click(None)
        pagina.client_storage.set.assert_called_with(equipe_ui.CHAVE_ADIADO, True)
        pagina.client_storage.get.return_value = True
        assert equipe_ui.avisar_primeira_vez(pagina, carregar=lambda: None) is None
    finally:
        if guardado is not None:
            os.environ["PYTEST_CURRENT_TEST"] = guardado


def test_estados_claros_erro_sob_o_campo_carregando_e_sucesso():
    f, _ = _form(None)
    assert f.campo_gcid.label and f.campo_nome.label and f.campo_codigo.label                # rótulos sempre visíveis
    assert "Fica guardado só neste PC, protegido pelo Windows" in f.ajuda_codigo.value
    f.campo_codigo.value, f.campo_gcid.value, f.campo_nome.value = STRING, "abc", "Ana"
    f.conectar()
    assert f.campo_gcid.error_text and "GCID" in f.campo_gcid.error_text and f.msg_icone.visible and not f.anel.visible
    f.campo_gcid.value = "1234567"
    f.campo_codigo.value = STRING
    f.conectar()
    assert not f.campo_gcid.error_text and f.msg.value == "Conectado." and f.msg_icone.name == "check_circle_rounded"
    assert f.status.value == "Conectado como Ana (GCID 1234567)" and f.btn_conectar.text == "Salvar"


def test_cartao_com_largura_maxima_e_campos_iguais():
    f, _ = _form(None)
    assert f.controle.width == equipe_ui.LARGURA_CARTAO == 420
    estilos = {(c.filled, c.border_radius, c.text_size) for c in (f.campo_codigo, f.campo_gcid, f.campo_nome)}
    assert len(estilos) == 1                                                                 # mesmo estilo/altura nos três
