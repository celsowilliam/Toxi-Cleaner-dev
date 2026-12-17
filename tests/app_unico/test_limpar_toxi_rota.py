"""Rota `limpar_toxi` (preparar/iniciar/estado/parar) e o caminho pelo servidor com token `acao`.

Motor, registro e navegador são FALSOS. Nenhum teste chama a GC ou a nuvem. Cada teste diz qual proteção cobre.
"""
import time

import pytest

from app_unico import config
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.limpar_toxi import api
from toxigarga_core.acoes.registro import RegistroIndisponivel

DATA = "01/12/2026"
CORPO = {"data": DATA, "quantidade_maxima": None, "staff": "PA"}
CONFIRMA = {**CORPO, "confirmacao": api.CONFIRMACAO}


class RegistroDono:
    def __init__(self, toxi_limpar="novo", toxi_resultado="novo", indisponivel=False):
        self.valores = {"toxi.limpar": toxi_limpar, "toxi.resultado": toxi_resultado}
        self.indisponivel = indisponivel

    def dono(self, tipo):
        if self.indisponivel:
            raise RegistroIndisponivel("x")
        return self.valores[tipo]


class MotorFalso:
    def __init__(self, casos=()):
        self.gravou = []

    def executar(self, data, quantidade, ao_contar):
        return {"estado": "terminou", "motivo": None}

    def parar(self):
        pass

    def gravar_ultimo_dia(self, data):
        self.gravou.append(data)
        return True


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    """Estado do módulo zerado a cada teste; a fábrica real NUNCA é chamada sem dono do app (ver testes abaixo)."""
    monkeypatch.setitem(api._estado, "fabrica", None)
    monkeypatch.setitem(api._estado, "registro", RegistroDono())
    monkeypatch.setitem(api._estado, "job", None)
    monkeypatch.setitem(api._estado, "pedidos", {})
    yield
    job = api._estado.get("job")
    if job is not None and job._thread is not None:
        job._thread.join(5)


def _fabrica_que_nao_pode_rodar(staff):
    raise AssertionError("o motor não podia ser criado")


def test_preparar_sem_dono_do_app_responde_501_e_nao_guarda_pedido():
    """Protege: sem o dono `novo` em toxi.resultado (a reserva real), nada é preparado (o Clássico segue)."""
    api._estado["registro"] = RegistroDono(toxi_resultado="classico")
    with pytest.raises(ErroDeRota) as e:
        api.preparar(dict(CORPO))
    assert (e.value.status, e.value.codigo) == (501, "acao_real_desligada")
    assert api._estado["pedidos"] == {}


def test_so_toxi_resultado_conta_para_o_dono_do_app(tmp_path):
    """Protege: o dono exigido é só o de `toxi.resultado` (a reserva real). `toxi.limpar` do Clássico NÃO bloqueia.
    Sem a correção (exigir também toxi.limpar == novo), esta rota responderia 501 e o teste falha."""
    from toxigarga_core.acoes.registro import RegistroAcoes
    reg = RegistroAcoes(str(tmp_path / "registro.db"))
    reg.definir_dono("toxi.limpar", "classico")
    assert reg.dono("toxi.resultado") == "novo" and reg.dono("toxi.limpar") == "classico"
    api._estado["registro"] = reg
    assert "pedido" in api.preparar(dict(CORPO))


def test_toxi_resultado_do_classico_bloqueia_mesmo_com_toxi_limpar_do_app(tmp_path):
    """Protege: se o Clássico é o dono de `toxi.resultado` neste PC, o Limpar do app responde 501."""
    from toxigarga_core.acoes.registro import RegistroAcoes
    reg = RegistroAcoes(str(tmp_path / "registro.db"))
    reg.definir_dono("toxi.resultado", "classico")
    api._estado["registro"] = reg
    with pytest.raises(ErroDeRota) as e:
        api.preparar(dict(CORPO))
    assert (e.value.status, e.value.codigo) == (501, "acao_real_desligada")


def test_iniciar_sem_dono_do_app_nao_cria_o_motor(monkeypatch):
    """Protege: sem dono do app o motor nem é criado (a fábrica real abriria o navegador)."""
    api._estado["registro"] = RegistroDono(toxi_resultado="classico")
    api._estado["fabrica"] = _fabrica_que_nao_pode_rodar
    ident = "p1"
    api._estado["pedidos"][ident] = {"data": DATA, "quantidade": None, "staff": "PA", "vence": time.time() + 60}
    with pytest.raises(ErroDeRota) as e:
        api.iniciar(dict(CONFIRMA), ident)
    assert (e.value.status, e.value.codigo) == (501, "acao_real_desligada")


def test_iniciar_sem_pedido_ou_com_pedido_vencido_e_401():
    """Protege: iniciar só com o pedido preparado (token `acao` preso a ele)."""
    with pytest.raises(ErroDeRota) as e:
        api.iniciar(dict(CONFIRMA), None)
    assert (e.value.status, e.value.codigo) == (401, "pedido_vencido")


def test_pedido_de_outra_data_ou_staff_e_403_e_nao_consome():
    """Protege: o pedido vale só para os campos que foram preparados."""
    api._estado["fabrica"] = lambda staff: MotorFalso()
    ident = "p2"
    api._estado["pedidos"][ident] = {"data": DATA, "quantidade": None, "staff": "PA", "vence": time.time() + 60}
    with pytest.raises(ErroDeRota) as e:
        api.iniciar({**CONFIRMA, "staff": "OUTRO"}, ident)
    assert (e.value.status, e.value.codigo) == (403, "pedido_diferente")
    assert ident in api._estado["pedidos"]


def test_confirmacao_errada_e_400():
    """Protege: a confirmação exata do staff é obrigatória (texto diferente não inicia)."""
    api._estado["fabrica"] = lambda staff: MotorFalso()
    ident = "p3"
    api._estado["pedidos"][ident] = {"data": DATA, "quantidade": None, "staff": "PA", "vence": time.time() + 60}
    with pytest.raises(ErroDeRota) as e:
        api.iniciar({**CONFIRMA, "confirmacao": "sim"}, ident)
    assert (e.value.status, e.value.codigo) == (400, "confirmacao_ausente")


def test_pedido_serve_uma_vez_e_inicia_quando_tudo_bate():
    """Protege: uso único. O 1º início roda; o mesmo pedido de novo não serve."""
    api._estado["fabrica"] = lambda staff: MotorFalso(casos=[])
    ident = "p4"
    api._estado["pedidos"][ident] = {"data": DATA, "quantidade": None, "staff": "PA", "vence": time.time() + 60}
    assert api.iniciar(dict(CONFIRMA), ident) == {"iniciado": True}
    with pytest.raises(ErroDeRota) as e:
        api.iniciar(dict(CONFIRMA), ident)
    assert e.value.codigo == "pedido_vencido"


def test_campos_a_mais_ou_data_ruim_sao_400():
    with pytest.raises(ErroDeRota) as e:
        api.preparar({**CORPO, "extra": 1})
    assert e.value.codigo == "campos_invalidos"
    with pytest.raises(ErroDeRota) as e:
        api.preparar({**CORPO, "data": "31/02/2026"})
    assert e.value.codigo == "data_invalida"
    with pytest.raises(ErroDeRota) as e:
        api.preparar({**CORPO, "staff": "<script>"})
    assert e.value.codigo == "staff_invalido"


def test_estado_sem_limpeza_e_parado_e_parar_sem_limpeza_e_409():
    assert api.estado({})["estado"] == "parado"
    with pytest.raises(ErroDeRota) as e:
        api.parar({})
    assert e.value.codigo == "nada_rodando"


def test_registro_indisponivel_nao_inicia():
    """Protege: sem conseguir ler o dono, falha fechada (503), nada inicia."""
    api._estado["registro"] = RegistroDono(indisponivel=True)
    with pytest.raises(ErroDeRota) as e:
        api.preparar(dict(CORPO))
    assert (e.value.status, e.value.codigo) == (503, "registro_indisponivel")


def test_lista_fechada_so_libera_limpar_iniciar():
    """Protege: só entram na lista os antigos (X e Excluir todas, ordem do Celso de 15/12); a limpeza da semana segue fora."""
    assert config.ROTAS_AGIR_LIBERADAS == frozenset({("limpar_toxi", "iniciar"), ("remocao_teste", "executar"),
                                                      ("devolver_rp", "enviar"), ("devolver_rp", "enviar_jogador"),
                                                      ("ferramentas_replay", "antigos_apagar")})
    assert ("ferramentas_replay", "semana_limpar") not in config.ROTAS_AGIR_LIBERADAS
    assert config.ROTAS_QUE_EMITEM_ACAO == frozenset({("limpar_toxi", "preparar"), ("remocao_teste", "preparar"),
                                                       ("devolver_rp", "preparar"), ("devolver_rp", "preparar_jogador"),
                                                       ("ferramentas_replay", "antigos_preparar")})


# -- pelo servidor (token `acao`, uso único, o pedido nunca chega ao cliente) ---------------------
@pytest.fixture
def registro(monkeypatch):
    reg = Registro()
    reg.adicionar("limpar_toxi", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    return reg


def test_servidor_preparar_devolve_token_acao_e_iniciar_so_com_ele(app, pedir, sessao, tokens):
    """Protege: o front recebe um token `acao` (não o `pedido`) e o início exige esse token, uma vez só."""
    api._estado["fabrica"] = lambda staff: MotorFalso(casos=[])
    api._estado["registro"] = RegistroDono()
    r = pedir("POST", "/api/limpar_toxi/preparar", CORPO, token=sessao)
    assert r.status == 200
    dados = r.json()
    assert "pedido" not in dados and isinstance(dados["token"], str)
    token_acao = dados["token"]

    # o token `ler` não serve para iniciar (escopo errado)
    assert pedir("POST", "/api/limpar_toxi/iniciar", CONFIRMA, token=sessao).status == 403

    r = pedir("POST", "/api/limpar_toxi/iniciar", CONFIRMA, token=token_acao)
    assert r.status == 200 and r.json() == {"iniciado": True}

    # token `acao` é de uso único
    assert pedir("POST", "/api/limpar_toxi/iniciar", CONFIRMA, token=token_acao).status == 403


def test_servidor_com_desligador_geral_desligado_responde_501_sem_chamar_a_funcao(app, pedir, tokens, monkeypatch):
    """Protege: `ACOES_REAIS_LIGADAS = False` desliga a rota liberada mesmo com token `acao` válido: 501 e o motor
    nem é criado. Sem a conferência em servidor.py, esta chamada cria o motor e responde 200, e o teste falha."""
    monkeypatch.setattr(config, "ACOES_REAIS_LIGADAS", False)
    api._estado["registro"] = RegistroDono()
    chamadas = []
    api._estado["fabrica"] = lambda staff: chamadas.append(staff) or MotorFalso(casos=[])
    ident = "pd-desligado"
    api._estado["pedidos"][ident] = {"data": DATA, "quantidade": None, "staff": "PA", "vence": time.time() + 60}
    token = tokens.emitir_acao(ident)[0]
    r = pedir("POST", "/api/limpar_toxi/iniciar", CONFIRMA, token=token)
    assert r.status == 501 and r.json()["erro"] == "acao_real_desligada"
    assert chamadas == []


def test_servidor_iniciar_sem_token_e_401(app, pedir):
    assert pedir("POST", "/api/limpar_toxi/iniciar", CONFIRMA).status == 401


def test_servidor_agir_fora_da_lista_segue_501_sem_chamar(app, pedir, sessao, tokens):
    """Protege: a abertura da lista não muda o resto: uma rota `agir` fora dela segue 501 e nunca roda."""
    chamadas = []
    reg = app.registro
    reg.adicionar("ferramentas_replay", agir={"semana_limpar": lambda p, pedido=None: chamadas.append(p) or {"ok": True}})
    tk = tokens.emitir_acao("x")[0]
    r = pedir("POST", "/api/ferramentas_replay/semana_limpar", {}, token=tk)
    assert r.status == 501 and r.json()["erro"] == "acao_real_desligada"
    assert chamadas == []


def test_login_do_drive_abre_uma_janela_e_nunca_durante_a_limpeza(monkeypatch):
    """Protege: o perfil do Drive não é aberto duas vezes (a limpeza usa o mesmo)."""
    import threading
    solta, abertas = threading.Event(), []
    monkeypatch.setitem(api._estado, "abrir_login", lambda: abertas.append(1) or solta.wait(5))
    monkeypatch.setitem(api._estado, "login_drive", None)
    assert api.login_drive({}) == {"aberto": True} and api.login_drive({}) == {"aberto": True}
    solta.set()
    api._estado["login_drive"].join(5)
    assert abertas == [1]
    monkeypatch.setitem(api._estado, "job", type("J", (), {"rodando": lambda s: True, "_thread": None})())
    with pytest.raises(ErroDeRota) as e:
        api.login_drive({})
    assert e.value.codigo == "ja_rodando"
