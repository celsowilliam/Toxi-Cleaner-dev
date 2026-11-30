"""Garga clássico e a trava compartilhada: reserva antes do navegador; conta concluída = feita, clicada sem concluir =
incerta, nunca clicada = liberada. Sem janela e sem navegador."""
from types import SimpleNamespace

import pytest

from modulos.garga import core
from modulos.garga import main as gmain
from toxigarga_core.acoes import classico, donos
from toxigarga_core.acoes.registro import RegistroAcoes

A, B, C = "100001", "100002", "100003"


def tela():
    avisos = []
    app = SimpleNamespace(_toast=lambda *a: avisos.append(a), page=SimpleNamespace(update=lambda: None),
                          lbl_status_ban=SimpleNamespace(value=""), _ponte_painel=None)
    return app, avisos


def reservar(modo=core.MODO_SMURF, main=A, smurfs=(B,)):
    app, avisos = tela()
    return gmain.GargaApp._reservar_no_registro(app, {"modo": modo, "main_id": main, "smurfs_ids": list(smurfs)}), avisos


def estado(conta, modalidade="smurf", tipo="smurf.punir"):
    return RegistroAcoes().estado_de(tipo, None, [conta], chave_alternativa=classico.chave_manual(modalidade))


def motor(tocadas=(), concluidas=()):
    return SimpleNamespace(tocados_exibidos=lambda: set(tocadas), concluidos_exibidos=lambda: set(concluidas))


def test_reserva_cada_conta_e_fecha_pelo_que_o_robo_fez():
    trava, _ = reservar(smurfs=(B, C))
    gmain.fechar_registro(trava, motor(tocadas={B, C}, concluidas={B}))
    assert [estado(B), estado(C), estado(A)] == ["feito", "incerto", "falhou"]


def test_sem_saber_o_que_foi_clicado_tudo_vira_incerto():
    trava, _ = reservar()
    gmain.fechar_registro(trava, SimpleNamespace())
    assert estado(A) == estado(B) == "incerto"


def test_incerta_barra_repetir_e_feita_pelo_classico_pode_repetir():
    trava, _ = reservar()
    gmain.fechar_registro(trava, motor(tocadas={B}, concluidas={A}))
    assert reservar()[0] is None
    assert reservar(main=A, smurfs=(C,))[0] is not None


@pytest.mark.parametrize("modo,tipo", [(core.MODO_SMURF, "smurf.punir"), (core.MODO_INVERSAO, "smurf.punir"),
                                       (core.MODO_SMURF_SEM_PUNICAO, "smurf.punir"),
                                       (core.MODO_TOXICIDADE, "garga.punir"), (core.MODO_ALERTA, "garga.punir"),
                                       (core.MODO_COMPARTILHAMENTO, "garga.punir")])
def test_com_o_dono_no_app_novo_nada_e_aberto(modo, tipo):
    RegistroAcoes().definir_dono(tipo, donos.NOVO)
    trava, avisos = reservar(modo=modo)
    assert trava is None and "app novo" in avisos[0][0]


def test_registro_ilegivel_recusa(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA")
    assert reservar()[0] is None


def test_toda_modalidade_do_classico_tem_o_mesmo_nome_no_app():
    from app_unico.secoes.punir import rascunho
    assert gmain.CHAVES_DO_REGISTRO == {m[4]: m[0] for m in rascunho.MODALIDADES}


def test_recusa_nao_cria_o_robo(monkeypatch):
    app, _ = tela()
    app._reservar_no_registro = lambda cfg: None
    monkeypatch.setattr(gmain, "GargaEnforcer", lambda **k: pytest.fail("não pode criar o robô"))
    gmain.GargaApp._iniciar_enforcement(app, {"modo": core.MODO_SMURF})


def test_o_robo_chama_o_fechamento_mesmo_sem_abrir_o_navegador(monkeypatch):
    import queue
    import threading
    monkeypatch.setattr(core, "_tentar_reservar_navegador", lambda f: False)
    fim = []
    m = core.GargaEnforcer(modo=core.MODO_ALERTA, main_id="", smurfs_ids=[A], obs_principal="", obs_smurfs="",
                           admin_id="1", nivel_punicao="1", main_inativa=False, fila_eventos=queue.Queue(),
                           evento_login=threading.Event(), invisivel=False, ao_terminar=fim.append)
    m.run()
    assert fim == [m] and m.tocados_exibidos() == set() and m.concluidos_exibidos() == set()


@pytest.mark.parametrize("onde", ["save_local_prefs", "tela", "construtor", "start"])
def test_falha_antes_de_o_robo_comecar_libera_as_contas(monkeypatch, onde):
    def quebra(*a, **k):
        raise ValueError("falhou")

    class Motor:
        def __init__(self, **k):
            if onde == "construtor":
                quebra()

        start = quebra if onde == "start" else (lambda self: None)

    app, _ = tela()
    app.__dict__.update(
        _reservar_no_registro=lambda cfg: gmain.GargaApp._reservar_no_registro(app, cfg), prefs={},
        cb_planilha=SimpleNamespace(value="Celso"), _renderizar_execucao=quebra if onde == "tela" else (lambda: None),
        btn_banir=SimpleNamespace(), barra_ban=SimpleNamespace(), fila=None, evento_login=None)
    monkeypatch.setattr(gmain, "save_local_prefs", quebra if onde == "save_local_prefs" else (lambda d: None))
    monkeypatch.setattr(gmain, "GargaEnforcer", Motor)
    with pytest.raises(ValueError):
        gmain.GargaApp._iniciar_enforcement(app, {"modo": core.MODO_SMURF, "admin_id": "1", "main_id": A,
                                                  "smurfs_ids": [B]})
    assert estado(A) == estado(B) == "falhou" and reservar()[0] is not None
