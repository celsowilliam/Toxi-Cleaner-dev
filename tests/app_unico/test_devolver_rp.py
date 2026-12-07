"""Devolver RP por partida: motor falso e registro temporário. Nenhum RP real."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.devolver_rp import api
from modulos.toxi.bot import rp
from modulos.toxi import rp_worker
from toxigarga_core.acoes.registro import RegistroAcoes

C = api.CONFIRMACAO


class Motor:
    def __init__(self, eventos):
        self.eventos, self.pedidos = eventos, []

    def pedir(self, cmd):
        self.pedidos.append(cmd)

    def encerrar(self):
        pass


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    reg = RegistroAcoes(str(tmp_path / "registro.db"))
    reg.definir_dono(api.TIPO, "novo")
    criados = []
    api.reiniciar(lambda ev: criados.append(Motor(ev)) or criados[-1], reg)
    monkeypatch.setattr(api, "_limite", lambda: 100)
    yield reg, criados
    api.reiniciar()


def lida(criados, partida=555):
    api.buscar({"partida": f"https://gamersclub.com.br/lobby/partida/{partida}"})
    p = rp.PartidaRP(id=partida, encontrada=True, tem_formulario=True,
                     jogadores=[rp.JogadorPartida(11, -20, "A", 0), rp.JogadorPartida(22, 15, "B", 1)])
    criados[-1].eventos.put(("rp_partida", p))
    return api.estado({})


def corpo(**q):
    return {"partida": "555", "quantidades": q.get("q", {"11": 20}), "motivo": "cheater"}


def enviar():
    pedido = api.preparar(corpo())["pedido"]
    return api.enviar({**corpo(), "confirmacao": C}, pedido)


def codigo(f):
    with pytest.raises(ErroDeRota) as e:
        f()
    return e.value.codigo


def test_busca_por_url_e_sugere_so_para_quem_perdeu(mundo):
    e = lida(mundo[1])
    assert e["fase"] == "pronta" and [j["sugestao"] for j in e["jogadores"]] == [20, None]
    assert codigo(lambda: api.buscar({"partida": "abc"})) == "partida_invalida"


def test_chave_no_classico_recusa_sem_tocar_no_motor(mundo):
    reg, criados = mundo
    lida(criados)
    reg.definir_dono(api.TIPO, "classico")
    assert codigo(lambda: api.preparar(corpo())) == "acao_real_desligada"
    assert [c["tipo"] for c in criados[-1].pedidos] == ["buscar_partida"]


@pytest.mark.parametrize("q", [{"99": 5}, {"11": 101}, {"11": 0}, {"11": "5"}, {}])
def test_valor_ruim_nao_prepara(mundo, q):
    lida(mundo[1])
    with pytest.raises(ErroDeRota):
        api.preparar(corpo(q=q))


def test_confirmacao_pedido_e_uso_unico(mundo):
    lida(mundo[1])
    pedido = api.preparar(corpo())["pedido"]
    assert codigo(lambda: api.enviar({**corpo(), "confirmacao": "sim"}, pedido)) == "confirmacao_ausente"
    assert codigo(lambda: api.enviar({**corpo(q={"11": 21}), "confirmacao": C}, pedido)) == "pedido_diferente"
    assert api.enviar({**corpo(), "confirmacao": C}, pedido) == {"iniciado": True}
    assert codigo(lambda: api.enviar({**corpo(), "confirmacao": C}, pedido)) == "pedido_vencido"
    assert mundo[1][-1].pedidos[-1] == {"tipo": "enviar_partida", "id": 555, "quantidades": {11: 20}, "motivo": "cheater",
                                        "confirmado": True}


@pytest.mark.parametrize("evento, repete", [
    (("rp_resultado", {"jogador": 11, "quantidade": 20, "estado": "confirmado"}), False),
    (("rp_resultado", {"jogador": 11, "quantidade": 20, "estado": "erro"}), False),
    (("rp_erro", "enviar_partida", "Erro inesperado: caiu"), False),
    (("rp_erro", "enviar_partida", "Botão de envio não encontrado. Nada foi enviado."), True),
])
def test_so_repete_quando_ha_certeza_de_que_nada_foi_enviado(mundo, evento, repete):
    reg, criados = mundo
    lida(criados)
    enviar()
    criados[-1].eventos.put(evento)
    if evento[0] == "rp_resultado":
        criados[-1].eventos.put(("rp_fim", {"sucesso": 0, "erro": 0}))
    api.estado({})
    lida(criados)
    if repete:
        assert enviar() == {"iniciado": True}
    else:
        assert codigo(enviar) == "ja_registrado"


def test_o_programa_antigo_recusa_quando_a_chave_e_do_app(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert rp_worker._recusa_se_for_do_app() is None
    RegistroAcoes().definir_dono(api.TIPO, "novo")
    assert "app novo" in rp_worker._recusa_se_for_do_app()


def test_a_chave_do_rp_so_vai_pelo_nome_e_volta_na_emergencia(monkeypatch, tmp_path):
    from app_unico import __main__ as principal
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    principal.chave("todos", "app", str(tmp_path))
    assert RegistroAcoes().dono(api.TIPO) == "classico"
    assert principal.chave(api.TIPO, "app", str(tmp_path)) == 0 and RegistroAcoes().dono(api.TIPO) == "novo"
    assert principal.chave("todos", "classico", str(tmp_path)) == 0 and RegistroAcoes().dono(api.TIPO) == "classico"


@pytest.mark.parametrize("operacao, valor, comando", [("rp", -5, "enviar_jogador"), ("desafio", 3, "alterar_desafio"),
                                                      ("freeze", 0, "alterar_freeze")])
def test_por_jogador_envia_uma_vez(mundo, operacao, valor, comando):
    criados = mundo[1]

    def pronto():
        api.buscar_jogador({"jogador": "https://gamersclub.com.br/jogador/77"})
        criados[-1].eventos.put(("rp_jogador", rp.JogadorRP(id=77, encontrado=True, rating=1000)))
        api.estado({})

    corpo_j = {"jogador": "77", "operacao": operacao, "valor": valor, "motivo": "", "torneio": "", "partida": ""}

    def mandar():
        pedido = api.preparar_jogador(corpo_j)["pedido"]
        return api.enviar_jogador({**corpo_j, "confirmacao": C}, pedido)

    pronto()
    assert mandar() == {"iniciado": True} and criados[-1].pedidos[-1]["tipo"] == comando
    criados[-1].eventos.put(("rp_resultado", {"jogador": 77, "quantidade": valor, "estado": "enviado"}))
    criados[-1].eventos.put(("rp_fim", {"sucesso": 1, "erro": 0}))
    pronto()
    assert codigo(mandar) == "ja_registrado"
