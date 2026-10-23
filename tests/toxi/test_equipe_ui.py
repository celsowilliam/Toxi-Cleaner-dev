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
    assert "Digite o código" in f.msg.value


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


def _bloqueio(cfg_inicial, revalidar=lambda cfg: "ok"):
    """exigir_conexao com cofre simulado: devolve (controle, página, estado do cofre)."""
    pagina = MagicMock()
    cofre = {"cfg": cfg_inicial}
    ctrl = equipe_ui.exigir_conexao(pagina, carregar=lambda: cofre["cfg"], revalidar=revalidar,
                                    remover_codigo=lambda: cofre.update(cfg=None), sincrono=True,
                                    parear=lambda t, g, n: cofre.update(cfg=SimpleNamespace(nome=n, gcid=g, codigo=CODIGO, url=URL, chave=CHAVE)) or {},
                                    notificar=lambda: None)
    return ctrl, pagina, cofre


CFG = SimpleNamespace(nome="Ana", gcid="1234567", codigo=CODIGO, url=URL, chave=CHAVE)


def test_sem_conexao_o_app_fica_bloqueado_sem_botao_de_saida():
    ctrl, pagina, _ = _bloqueio(None)
    assert ctrl.bloqueado() and pagina.open.called
    dlg = ctrl.estado["dlg"]
    assert dlg.modal is True and not dlg.actions            # sem "Agora não" nem qualquer botão de saída


def test_esc_ou_clique_fora_nao_fecha_enquanto_nao_conectado():
    ctrl, pagina, _ = _bloqueio(None)
    dlg = ctrl.estado["dlg"]
    dlg.open = False                       # o Flutter fechou (Esc)
    dlg.on_dismiss(None)
    assert dlg.open is True and ctrl.bloqueado()


def test_conectar_libera_o_app():
    ctrl, pagina, cofre = _bloqueio(None)
    form = ctrl.estado["form"]
    form.campo_codigo.value, form.campo_gcid.value, form.campo_nome.value = STRING, "1234567", "Ana"
    form.conectar()
    assert cofre["cfg"] is not None and not ctrl.bloqueado()


def test_ja_conectado_abre_normal_inclusive_sem_internet():
    for resposta in ("ok", "indisponivel"):
        ctrl, pagina, cofre = _bloqueio(CFG, revalidar=lambda cfg, r=resposta: r)
        assert not ctrl.bloqueado() and not pagina.open.called and cofre["cfg"] is CFG


def test_codigo_revogado_bloqueia_de_novo_e_pede_o_codigo_novo():
    ctrl, pagina, cofre = _bloqueio(CFG, revalidar=lambda cfg: "revogado")
    assert ctrl.bloqueado() and cofre["cfg"] is None          # o código antigo saiu do cofre
    form = ctrl.estado["form"]
    assert "trocado ou revogado" in form.status.value
    assert form.campo_gcid.value == "1234567" and form.campo_nome.value == "Ana"   # só redigita o código


def test_revogado_no_meio_do_uso_bloqueia_pelo_gancho():
    ctrl, pagina, cofre = _bloqueio(CFG)
    assert not ctrl.bloqueado()
    ctrl.revogado()                                            # o que conexao.notificar_revogado() dispara
    assert ctrl.bloqueado() and cofre["cfg"] is None


def test_gancho_de_revogacao_da_conexao_chama_os_ouvintes():
    from toxigarga_core.history import conexao

    chamadas = []
    conexao.ao_revogar(lambda: chamadas.append(1))
    conexao.notificar_revogado()
    assert chamadas == [1]


def test_revalidar_padrao_distingue_revogado_de_sem_rede(monkeypatch):
    from toxigarga_core.history import AcessoNegado, equipe as eq
    from toxigarga_core.history.erros import ErroTemporario

    def falha(exc):
        monkeypatch.setattr(eq.ClienteEquipe, "validar", lambda self: (_ for _ in ()).throw(exc))

    falha(AcessoNegado("acesso_negado"))
    assert equipe_ui._revalidar_padrao(CFG) == "revogado"
    falha(ErroTemporario("rede indisponivel (URLError)"))
    assert equipe_ui._revalidar_padrao(CFG) == "indisponivel"
    monkeypatch.setattr(eq.ClienteEquipe, "validar", lambda self: {"versao": 1})
    assert equipe_ui._revalidar_padrao(CFG) == "ok"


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


def test_link_alterna_entre_codigo_e_string_de_pareamento():
    f, _ = _form(None)
    assert f.campo_codigo.label == "Código da equipe" and f.campo_codigo.hint_text == "XXXXX-XXXXX-XXXXX-XXXXX"
    f.link_string.on_click(None)
    assert f.campo_codigo.label == "String de pareamento" and "TG1." in f.ajuda_codigo.value
    f.link_string.on_click(None)
    assert f.campo_codigo.label == "Código da equipe" and f.link_string.text.startswith("Tenho")


def test_formato_do_codigo_invalido_marca_o_campo_do_codigo():
    def recusa(*_):
        raise p.ErroFormatoCodigo("formato do código inválido: são 20 letras e números")

    f, g = _form(None, parear=recusa)
    f.campo_codigo.value, f.campo_gcid.value, f.campo_nome.value = "abc", "1234567", "Ana"
    f.conectar()
    assert g["cfg"] is None and "formato" in f.campo_codigo.error_text.lower()
