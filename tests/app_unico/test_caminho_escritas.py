"""Corrigir número, Enviar para a planilha e Marcar no EMAC pelo app: dois passos, alvo relido e nada ligado.
Sem nuvem, planilha, EMAC ou navegador (tudo falso)."""
from types import SimpleNamespace as N

import pytest

from app_unico import caminho_escritas as ce
from app_unico import caminho_novo
from app_unico.acoes_fluxo import TEXTO_CONFIRMACAO, Fluxo
from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import api, escritas, rascunho
from app_unico.secoes.smurf import api as smurf
from app_unico.tokens import Tokens
from modulos.garga import core, security
from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import RegistroAcoes

A, B = "76561198000000001", "76561198000000002"
TIPOS = set(escritas.TIPOS.values())


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    escritas._guardadas.clear()
    dados = tmp_path / "garga"
    dados.mkdir()
    monkeypatch.setattr(core, "APP_DIR", str(dados))
    monkeypatch.setattr(core, "LOCAL_DATA_FILE", str(dados / "d.json"))
    monkeypatch.setattr(core, "_corrigir_na_nuvem", lambda *a: None)
    hoje = core._hoje()
    security.salvar_criptografado(core.LOCAL_DATA_FILE, {"scores": {hoje: {"42": {"smurfs": 7, "principais": 1}}}},
                                  core.APP_DIR)
    envios, marcas = [], []

    class Planilha:
        falha = False

        def __init__(self, nome, total, fila, admin_id="", ja_enviado=None):
            self.dados, self.fila = (nome, total, admin_id, ja_enviado), fila

        def run(self):
            envios.append(self.dados)
            self.fila.put(("erro", "x") if Planilha.falha else ("fim_planilha", "Planilha atualizada"))

    monkeypatch.setattr(ce, "_planilha", Planilha)
    resposta = {"ok": True}
    monkeypatch.setattr(ce, "_marcar", lambda a, b, r, invisivel: (marcas.append((a, b, r)) or resposta["ok"], "msg"))
    par = {"id": 55, "steam_a": A, "steam_b": B}
    motor = N(estado_par=N(foto=lambda: {"id": 55, "steams": [A, B]}), estado=N(foto=lambda: {"pares": [par]}),
              decididos=set())
    monkeypatch.setattr(smurf, "motor", lambda: motor)
    monkeypatch.setattr(donos, "PODE_SER_DO_APP", donos.PODE_SER_DO_APP | TIPOS)       # o que a ligação mudaria
    for tipo in TIPOS:
        RegistroAcoes().definir_dono(tipo, donos.NOVO)
    return N(envios=envios, marcas=marcas, planilha=Planilha, resposta=resposta, motor=motor, par=par)


def pedir(acao):
    corpo = {"placar": {"admin_id": "42", "smurfs": 5}, "planilha": {"admin_id": "42", "planilha": "Gui"},
             "emac": {"marca": rascunho.marca_do_par([A, B]), "resposta": "nao"}}[acao]
    return api.rota_rascunho_escrita({"acao": acao, **corpo})


def executar(saida, entre=lambda: None):
    tokens = Tokens()
    fluxo = Fluxo(tokens, ce.CAMINHOS, RegistroAcoes)
    corpo = {k: saida[k] for k in ("tipo", "caso", "decisao", "letras")}
    ficha = fluxo.preparar(corpo)
    ident = tokens.validar(ficha["token"], "acao", consumir=True)[1]["pedido"]
    entre()
    return fluxo.confirmar({**corpo, "confirmacao": TEXTO_CONFIRMACAO}, ident)


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo


@pytest.mark.parametrize("tipo", sorted(TIPOS))
def test_do_app_por_padrao_e_501_na_volta_de_emergencia(tipo):
    assert tipo in donos.PODE_SER_DO_APP and donos.DONOS[tipo] == donos.CLASSICO
    f = caminho_novo.montar_fluxo(Tokens())
    assert tipo in f.caminhos and "toxi.devolver_rp" not in f.caminhos
    corpo = {"tipo": tipo, "caso": "c_x", "decisao": "x", "letras": ["A"]}
    assert RegistroAcoes().dono(tipo) == donos.NOVO                                # PC sem configurar nada
    RegistroAcoes().definir_dono(tipo, donos.CLASSICO)
    recusa("acao_real_desligada", lambda: f.preparar(corpo))                       # volta de emergência: 501


def test_corrigir_numero(mundo):
    saida = pedir("placar")
    assert saida["foto"] == {"atual": 7, "novo": 5}
    assert executar(saida)["executada"] is True and escritas._placar_de_hoje("42") == 5


def test_enviar_para_a_planilha_uma_vez(mundo):
    assert executar(pedir("planilha"))["executada"] is True
    assert mundo.envios == [("Gui", 7, "42", None)]
    assert executar(pedir("planilha"))["executada"] is False and len(mundo.envios) == 1


def test_planilha_sem_confirmacao_fica_incerta_e_nao_repete(mundo):
    mundo.planilha.falha = True
    recusa("resultado_incerto", lambda: executar(pedir("planilha")))
    mundo.planilha.falha = False
    assert executar(pedir("planilha"))["estado"] == "incerto" and len(mundo.envios) == 1


@pytest.mark.parametrize("falha,titulo", [(False, "Planilha: enviado"), (True, "Planilha: FALHOU")])
def test_o_fim_do_envio_avisa_na_tela(mundo, monkeypatch, falha, titulo):
    vistos = []
    monkeypatch.setattr(ce.avisos_planilha, "avisar", lambda t, texto, icone: vistos.append(t))
    mundo.planilha.falha = falha
    try:
        executar(pedir("planilha"))
    except ErroDeRota:
        pass
    assert vistos == [titulo]


def test_marcar_no_emac(mundo):
    assert executar(pedir("emac"))["executada"] is True
    assert mundo.marcas == [(A, B, "nao")] and mundo.motor.decididos == {55}
    recusa("par_ja_decidido", lambda: pedir("emac"))


def test_emac_que_nao_confirma_fica_incerto(mundo):
    mundo.resposta["ok"] = False
    recusa("resultado_incerto", lambda: executar(pedir("emac")))
    assert mundo.motor.decididos == set()


@pytest.mark.parametrize("acao", ["placar", "planilha"])
def test_numero_que_muda_entre_os_passos_nao_grava(mundo, acao):
    saida = pedir(acao)
    antes = escritas._placar_de_hoje("42")
    with pytest.raises(ErroDeRota) as e:
        executar(saida, entre=lambda: core.corrigir_placar("42", antes + 1))
    assert e.value.status == 409 and mundo.envios == [] and escritas._placar_de_hoje("42") == antes + 1


def test_par_trocado_entre_os_passos_nao_marca(mundo):
    saida = pedir("emac")
    with pytest.raises(ErroDeRota):
        executar(saida, entre=lambda: mundo.par.update(steam_b="76561198000000009"))
    assert mundo.marcas == []


@pytest.mark.parametrize("corpo,codigo", [
    ({"acao": "apagar"}, "acao_invalida"),
    ({"acao": "placar", "admin_id": "42"}, "campos_invalidos"),
    ({"acao": "placar", "admin_id": "42", "smurfs": 1, "principais": 2}, "campos_invalidos"),
    ({"acao": "placar", "admin_id": "42", "smurfs": -1}, "numero_invalido"),
    ({"acao": "placar", "admin_id": "42", "smurfs": "5"}, "numero_invalido"),
    ({"acao": "placar", "admin_id": "0", "smurfs": 1}, "admin_invalido"),
    ({"acao": "planilha", "admin_id": "42", "planilha": "Outro"}, "planilha_invalida"),
    ({"acao": "planilha", "admin_id": "43", "planilha": "Gui"}, "nada_para_enviar"),
    ({"acao": "emac", "marca": "x", "resposta": "nao"}, "par_mudou"),
    ({"acao": "emac", "marca": "x", "resposta": "talvez"}, "resposta_invalida"),
])
def test_recusas_do_rascunho(mundo, corpo, codigo):
    recusa(codigo, lambda: api.rota_rascunho_escrita(corpo))
    assert not escritas._guardadas


def test_comparar_contas_sem_par_do_emac_nao_marca(mundo):
    mundo.motor.estado_par.foto = lambda: {"id": None, "steams": [A, B]}
    recusa("sem_par_do_emac", lambda: pedir("emac"))


def test_o_par_ja_marcado_nao_troca_de_resposta_depois_de_reabrir(mundo):
    """Cyber: a chave não leva a resposta, então Sim e depois Não do mesmo par não passam no registro."""
    assert executar(pedir("emac"))["executada"] is True
    mundo.motor.decididos.clear()                              # reabrir o app esquece a lista em memória
    outra = api.rota_rascunho_escrita({"acao": "emac", "marca": rascunho.marca_do_par([A, B]), "resposta": "sim"})
    assert executar(outra)["executada"] is False and len(mundo.marcas) == 1


# ----------------------------------------------------------------- Atualizar com a nuvem (F1/F7)
class _Equipe:
    def __init__(self, falha=False):
        self.falha, self.chamadas = falha, []

    def placar_registrar(self, dia, smurfs, principais):
        self.chamadas.append((smurfs, principais))
        if self.falha:
            raise RuntimeError("x")
        return {"smurfs": 9, "principais": 2}


def nuvem():
    return api.rota_rascunho_escrita({"acao": "nuvem", "admin_id": "42"})


def test_atualizar_com_a_nuvem(mundo, monkeypatch):
    equipe = _Equipe()
    monkeypatch.setattr(core, "_cliente_equipe", lambda: equipe)
    saida = nuvem()
    assert saida["tipo"] == "garga.placar" and saida["foto"] == {"smurfs": 7, "principais": 1}
    assert equipe.chamadas == []                                    # o rascunho não fala com a nuvem
    assert executar(saida)["executada"] is True
    assert equipe.chamadas == [(7, 1)] and escritas._placar_de_hoje("42") == 9
    assert executar(saida)["executada"] is False and len(equipe.chamadas) == 1      # o mesmo rascunho não repete
    assert executar(nuvem())["executada"] is True and len(equipe.chamadas) == 2     # um novo pedido pode


def test_nuvem_que_falha_fica_incerta_e_nunca_diz_atualizado(mundo, monkeypatch):
    monkeypatch.setattr(core, "_cliente_equipe", lambda: _Equipe(falha=True))
    recusa("resultado_incerto", lambda: executar(nuvem()))
    assert escritas._placar_de_hoje("42") == 7 and "atualizado" not in api.rota_andamento({})["mensagem"]


def test_sem_conexao_com_a_nuvem_e_nada_aplicado(mundo, monkeypatch):
    monkeypatch.setattr(core, "_cliente_equipe", lambda: None)
    monkeypatch.setattr(core, "get_supabase", lambda: None)
    recusa("nada_aplicado", lambda: executar(nuvem()))


def test_placar_corrigido_a_mao_nao_volta_pela_nuvem(mundo, monkeypatch):
    equipe = _Equipe()
    monkeypatch.setattr(core, "_cliente_equipe", lambda: equipe)
    saida = nuvem()
    with pytest.raises(ErroDeRota) as e:
        executar(saida, entre=lambda: core.corrigir_placar("42", 3))
    assert e.value.codigo == "placar_corrigido" and equipe.chamadas == []
    assert escritas._placar_de_hoje("42") == 3
    recusa("placar_corrigido", nuvem)


def test_o_classico_continua_sem_levantar_erro_na_sincronizacao(mundo, monkeypatch):
    monkeypatch.setattr(core, "_cliente_equipe", lambda: _Equipe(falha=True))
    assert core.sincronizar_dados_nuvem_para_local("42") == (7, 1)
    with pytest.raises(RuntimeError):
        core.sincronizar_dados_nuvem_para_local("42", exigir_nuvem=True)


def test_corrigir_e_depois_enviar_no_mesmo_app(mundo, monkeypatch):
    """A trava de 30 min é de punição: o mesmo ID Admin corrige o número e envia em seguida (só a de 15 s vale)."""
    relogio = [ce._agora()]
    monkeypatch.setattr(ce, "_agora", lambda: relogio[0])
    tokens = Tokens()
    fluxo = Fluxo(tokens, ce.CAMINHOS, RegistroAcoes, agora=lambda: relogio[0])
    for acao in ("placar", "planilha"):
        saida = pedir(acao)
        corpo = {k: saida[k] for k in ("tipo", "caso", "decisao", "letras")}
        ident = tokens.validar(fluxo.preparar(corpo)["token"], "acao", consumir=True)[1]["pedido"]
        assert fluxo.confirmar({**corpo, "confirmacao": TEXTO_CONFIRMACAO}, ident)["executada"] is True
        relogio[0] += 20
    assert mundo.envios == [("Gui", 5, "42", None)]
