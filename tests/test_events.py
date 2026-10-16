import logging
import threading

import pytest

from toxigarga_core.events import (
    CanalResposta, Despachante, Evento, ToxiAdaptador, evento_dominio, evento_para_garga,
    evento_shell, garga_para_evento, valido,
)

TUPLAS_GARGA = [
    ("progresso", 3, 10, "Extraindo"), ("resultado", {"id": "1"}), ("pedir_login",),
    ("login_resolvido",), ("alvo", "123", "ok", "detalhe"), ("toast", "oi", "success"),
    ("erro", "falhou"), ("fim",), ("progresso_extra", "x"), ("progresso_ban", "m", 1, 2),
    ("fim_ban", 1, 2, "9", ["a"]), ("placar", 4, 5), ("registro_salvo", "1", "Smurf", "Banida"),
    ("alerta_feito", "1", "nome", "http://l"), ("popup_aviso", "aviso"),
    ("notificacao_planilha", "m"), ("fim_planilha", "m"), ("reset_planilha",),
]


@pytest.mark.parametrize("tupla", TUPLAS_GARGA)
def test_garga_ida_e_volta_identica(tupla):
    ev = garga_para_evento(tupla)
    assert ev is not None and valido(ev)
    assert evento_para_garga(ev) == tupla


def test_garga_mapeia_para_shell_e_dominio():
    assert garga_para_evento(("toast", "m", "info")).modulo == "shell"
    assert garga_para_evento(("placar", 1, 2)).tipo == "garga.placar"
    ev = garga_para_evento(("progresso", 1, 2, "x"))
    assert ev.payload == {"atual": 1, "total": 2, "mensagem": "x"}


def test_garga_tupla_desconhecida_nao_levanta(caplog):
    with caplog.at_level(logging.WARNING):
        assert garga_para_evento(("nao_existe", 1)) is None
        assert garga_para_evento(()) is None
        assert garga_para_evento(None) is None
    assert "desconhecida" in caplog.text


def test_garga_argumentos_extras_sobrevivem():
    t = ("toast", "m", "info", "sobra")
    assert evento_para_garga(garga_para_evento(t)) == t


def test_evento_sem_equivalente_para_garga():
    assert evento_para_garga(evento_dominio("toxi", "log", mensagem="x")) is None


def test_toxi_progresso_lembra_total():
    a = ToxiAdaptador()
    assert a.para_evento(("total_encontrado", 7)).payload["total"] == 7
    ev = a.para_evento(("contador", 3))
    assert ev.tipo == "progresso" and ev.payload["atual"] == 3 and ev.payload["total"] == 7


def test_toxi_login_resultado_fim_notificar():
    a = ToxiAdaptador()
    assert a.para_evento(("login_necessario",)).tipo == "pedir_login"
    assert a.para_evento(("login_ok",)).tipo == "login_resolvido"
    r = a.para_evento(("resultado", "5", "Hack", "prova", "motivo", "99", "nick", "o1"))
    assert r.payload["dados"]["numero"] == "5" and r.payload["dados"]["id_original"] == "o1"
    assert a.para_evento(("fim", 4, 5)).payload["resumo"] == {"processados": 4, "total": 5}
    assert a.para_evento(("notificar", "Erro Crítico", "boom")).payload["nivel"] == "error"
    assert a.para_evento(("notificar", "Login necessário", "x")).payload["nivel"] == "warning"


def test_toxi_pedir_ok_manual_canal_de_resposta():
    a = ToxiAdaptador()
    evento, resposta = threading.Event(), {}
    ev = a.para_evento(("pedir_ok_manual", "R1", evento, resposta))
    assert ev.tipo == "toxi.pedir_ok_manual" and valido(ev)
    ev.resposta.responder(ok=True)
    assert evento.is_set() and resposta == {"ok": True}
    assert "resposta" not in ev.para_dict()


def test_toxi_desconhecida_nao_levanta():
    assert ToxiAdaptador().para_evento(("xyz",)) is None
    assert ToxiAdaptador().para_evento(("contador",)) is None


def test_serializacao():
    ev = evento_shell("toast", mensagem="oi", nivel="info")
    assert Evento.de_dict(ev.para_dict()) == ev
    assert evento_shell("fim").payload == {"resumo": {}}
    with pytest.raises(ValueError):
        evento_shell("nada")


def test_valido():
    assert not valido(Evento("garga.x", "toxi"))
    assert not valido(Evento("foo", "shell"))
    assert valido(Evento("toxi.log", "toxi"))


def test_despachante_desconhecido_e_handler_com_erro(caplog):
    visto = []
    d = Despachante({"toast": lambda e: visto.append(e.payload["mensagem"])})
    d.registrar("erro", lambda e: 1 / 0)
    with caplog.at_level(logging.WARNING):
        assert d.despachar(evento_shell("toast", mensagem="a")) is True
        assert d.despachar(Evento("garga.sumiu", "garga")) is False
        assert d.despachar(evento_shell("erro", mensagem="x")) is False
    assert visto == ["a"] and "desconhecido" in caplog.text


def test_canal_resposta_aguardar():
    c = CanalResposta()
    assert c.aguardar(0.01) is False
    c.responder(ok=False)
    assert c.aguardar(0.01) is True and c.resposta == {"ok": False}


def test_update_disponivel_e_tipo_de_shell():
    ev = evento_shell("update_disponivel", versao="1.6.0", versao_atual="1.5.0",
                      notas="correcoes", tamanho=1234)
    assert valido(ev) and ev.e_shell()
    assert ev.payload == {"versao": "1.6.0", "versao_atual": "1.5.0", "notas": "correcoes", "tamanho": 1234}
    assert evento_shell("update_disponivel").payload == {
        "versao": "", "versao_atual": "", "notas": "", "tamanho": 0}
    assert Evento.de_dict(ev.para_dict()) == ev
