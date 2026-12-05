"""Planilha, Drive e excluir do Replay pelo app: dois passos, alvo relido e nada ligado. Replay de mentira: nada é real."""
import ast
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from app_unico import caminho_novo
from app_unico import caminho_replay as cr
from app_unico.acoes_fluxo import TEXTO_CONFIRMACAO, Fluxo, Guarda
from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import api, escritas, motor, voz
from app_unico.tokens import Tokens
from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import NadaAplicado, RegistroAcoes

TIPOS = {"replay.planilha", "replay.drive", "replay.apagar"}
SEMANA, ITEM, COMP, PARTIDA, SID = "Semana 98", "voz_0123abcd", "smurf_0123abcd", "9000001", "76561198000000001"
REF = voz._ref(PARTIDA, SID)
LINK = "https://drive.google.com/drive/folders/falso"


@pytest.fixture
def mundo(monkeypatch):
    """Um Replay de mentira atrás das funções do motor. `agir` muda o estado como o Replay mudaria (ou não, com `falha`)."""
    escritas._guardadas.clear()
    m = N(agidos=[], versao={"confere_ids": True}, falha=False, fila=[], drives=["Z:/falso"], gravacao_demora=1,
          trava=1, perfil={"nome": "", "nick": ""}, hora=0,
          semana={"nome": SEMANA, "situacao": "extraida",
                  "jogadores": [{"id": "111", "nick": "NickFalso", "partidas": [{"id": PARTIDA, "reports": [1]}]}]},
          previa=[{"id": PARTIDA, "decidida": True, "ocupada": False, "demo_mb": 100, "replay_mb": 20},
                  {"id": "9000002", "decidida": False, "ocupada": False, "demo_mb": 90, "replay_mb": 0}],
          vozes=[{"id": ITEM, "nome": "audio", "quando": "01/01", "tipo": "audio"}],
          comparacoes=[{"id": COMP, "quando": "01/01", "rodando": False,
                        "perfis": [{"gc": "111", "partidas": [{"lobby": PARTIDA, "estado": "pronta"}]}]}])

    def ler(nome, *p):
        return {"report": {"semanas": [m.semana]}, "vozes": {"vozes": m.vozes, "drives": m.drives},
                "smurf": {"comparacoes": m.comparacoes}, "drives": {"achados": m.drives},
                "voz_partida": {"jogadores": [{"sid": SID, "nome": "Nick: Falso"}]}}[nome]

    def estado():
        if m.fila:
            m.gravacao_demora -= 1
            if m.gravacao_demora < 0:
                m.fila.clear()
                if not m.falha:
                    m.semana["situacao"] = "gravada"
        return {"fila": list(m.fila), "atual": None, "biblioteca": [], "pausada": False, "versao": "x",
                **({} if m.trava is None else {"trava": m.trava}), "time": {"perfil": dict(m.perfil), "conectado": True}}

    def agir(nome, corpo):
        m.agidos.append((nome, corpo))
        if nome == "planilha":
            m.fila.append({"id": corpo["semana"]})
            return {}
        if m.falha:
            return {}
        if nome == "drive_prova":
            return {"link": LINK}
        if nome == "drive_prova_pronta":
            return {"link": LINK, "drive": "Z:/falso/x"}
        if nome == "nome":
            m.perfil.update(nome=corpo["nome"], nick=corpo["nick"])
        if nome == "drive_smurf":
            return {"link": "", "drive": "Z:/falso/x", "erro": ""}
        if nome == "apagar_voz":
            m.vozes.clear()
        if nome == "apagar_smurf":
            m.comparacoes.clear()
        if nome == "apagar_semana":
            return {"partidas": 1, "mb": 120, "sem_resumo": [], "soltas": 0}
        return {}

    monkeypatch.setattr(motor, "ler", ler)
    monkeypatch.setattr(motor, "estado", estado)
    monkeypatch.setattr(motor, "agir", agir)
    monkeypatch.setattr(motor, "previa_limpeza", lambda s, j="": {"partidas": list(m.previa), "soltas": 2, "mb_soltas": 5, **m.versao})
    monkeypatch.setattr(cr, "_dormir", lambda s: None)
    relogio = escritas.time.time()
    monkeypatch.setattr(escritas, "_agora", lambda: relogio + m.hora)
    monkeypatch.setattr(donos, "PODE_SER_DO_APP", donos.PODE_SER_DO_APP | TIPOS)       # o que a ligação mudaria
    for tipo in TIPOS:
        RegistroAcoes().definir_dono(tipo, donos.NOVO)
    return m


PEDIDOS = {"planilha": {"semana": SEMANA}, "drive_prova": {"partida": PARTIDA, "ref": REF}, "drive_smurf": {"comparacao": COMP},
           "apagar_semana": {"semana": SEMANA}, "apagar_voz": {"item": ITEM}, "apagar_smurf": {"comparacao": COMP},
           "drive_prova_pronta": {"tipo": "avulsa", "ref": ITEM, "titulo": "audio - 01-01"},
           "nome": {"nome": "Pessoa  Falsa", "nick": "Nick"}}
MUDA = {"planilha": lambda m: m.semana["jogadores"].append({"id": "222", "partidas": []}),
        "drive_prova": lambda m: m.drives.clear(),
        "drive_smurf": lambda m: m.comparacoes[0]["perfis"][0]["partidas"].append({"lobby": "9000003", "estado": "pronta"}),
        "apagar_semana": lambda m: m.previa[1].update(decidida=True),
        "apagar_voz": lambda m: m.fila.append({"id": ITEM}) or setattr(m, "gravacao_demora", 99),
        "apagar_smurf": lambda m: m.comparacoes[0].update(rodando=True),
        "drive_prova_pronta": lambda m: m.drives.clear(),
        "nome": lambda m: setattr(m, "hora", 7200)}


def pedir(acao, **mais):
    return api.ROTAS_LER["rascunho"]({"acao": acao, **PEDIDOS[acao], **mais})


def executar(saida, entre=lambda: None):
    tokens = Tokens()
    fluxo = Fluxo(tokens, cr.CAMINHOS, RegistroAcoes)
    corpo = {k: saida[k] for k in ("tipo", "caso", "decisao", "letras")}
    ficha = fluxo.preparar(corpo)
    ident = tokens.validar(ficha["token"], "acao", consumir=True)[1]["pedido"]
    entre()
    return fluxo.confirmar({**corpo, "confirmacao": TEXTO_CONFIRMACAO}, ident)


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo


def andamento(saida):
    return api.ROTAS_LER["andamento"]({"caso": saida["caso"]})


@pytest.mark.parametrize("tipo", sorted(TIPOS))
def test_do_app_por_padrao_e_501_na_volta_de_emergencia(tipo):
    assert tipo in donos.PODE_SER_DO_APP and donos.DONOS[tipo] == donos.CLASSICO
    f = caminho_novo.montar_fluxo(Tokens())
    assert tipo in f.caminhos and "toxi.devolver_rp" not in f.caminhos
    corpo = {"tipo": tipo, "caso": "c_x", "decisao": "x", "letras": ["A"]}
    assert RegistroAcoes().dono(tipo) == donos.NOVO                                # PC sem configurar nada
    RegistroAcoes().definir_dono(tipo, donos.CLASSICO)
    recusa("acao_real_desligada", lambda: f.preparar(corpo))                       # volta de emergência: 501


def test_as_rotas_comuns_nao_alcancam_a_acao_real():
    reais = {c for c, _ in motor.ROTAS_REAIS.values()}
    assert not reais & {c for c, _ in motor.ROTAS.values()}
    assert set(cr.CAMINHOS) == TIPOS == set(escritas.TIPOS.values())


@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_o_rascunho_nao_age_e_nao_entrega_caminho_nem_steam(mundo, acao):
    saida = pedir(acao)
    assert mundo.agidos == [] and SID not in str(saida) and "Z:/" not in str(saida) and "chave" not in saida["foto"]


@pytest.mark.parametrize("acao, esperado", [
    ("planilha", ("planilha", {"semana": SEMANA})),
    ("drive_prova", ("drive_prova", {"id": PARTIDA, "nome": "Nick Falso"})),
    ("drive_smurf", ("drive_smurf", {"id": COMP, "drive": "Z:/falso"})),
    ("apagar_semana", ("apagar_semana", {"semana": SEMANA, "jogador": "", "com_sem_veredito": False, "com_soltas": False,
                                        "ids": [PARTIDA], "soltas": 0})),
    ("apagar_voz", ("apagar_voz", {"id": ITEM})),
    ("apagar_smurf", ("apagar_smurf", {"id": COMP})),
    ("drive_prova_pronta", ("drive_prova_pronta", {"tipo": "avulsa", "ref": ITEM, "titulo": "audio - 01-01"})),
    ("nome", ("nome", {"nome": "Pessoa Falsa", "nick": "Nick"})),
])
def test_age_uma_vez_com_o_alvo_montado_no_python(mundo, acao, esperado):
    saida = pedir(acao)
    chave = cr.montar(saida["tipo"], saida["caso"], escritas.DECISAO, ("A",)).resumo["chave"]
    assert executar(saida)["executada"] is True
    assert mundo.agidos == [(esperado[0], {**esperado[1], "reserva": chave})]      # o Replay só age com a reserva
    assert andamento(saida)["estado"] == "feito"


def test_o_link_do_drive_chega_pela_rota_de_andamento(mundo):
    saida = pedir("drive_prova")
    executar(saida)
    assert andamento(saida)["link"] == LINK


@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_alvo_que_muda_entre_os_passos_nao_age(mundo, acao):
    saida = pedir(acao)
    with pytest.raises(ErroDeRota):
        executar(saida, entre=lambda: MUDA[acao](mundo))
    assert mundo.agidos == []


@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_sem_confirmacao_do_replay_fica_incerta_e_nao_repete(mundo, acao):
    mundo.falha = True
    saida = pedir(acao)
    recusa("resultado_incerto", lambda: executar(saida))
    assert andamento(saida)["estado"] == "erro" and len(mundo.agidos) == 1
    mundo.fila.clear()
    repetida = executar(pedir(acao))
    assert (repetida["executada"], repetida["estado"], len(mundo.agidos)) == (False, "incerto", 1)


def test_a_mesma_semana_nao_e_gravada_duas_vezes(mundo):
    executar(pedir("planilha"))
    recusa("semana_ja_gravada", lambda: pedir("planilha"))
    mundo.semana["situacao"] = "extraida"                       # mesmo se o Replay esquecesse, o registro barra
    assert executar(pedir("planilha"))["executada"] is False and len(mundo.agidos) == 1


def test_replay_antigo_nao_ganha_rascunho_de_limpeza(mundo):
    mundo.versao.clear()
    recusa("replay_desatualizado", lambda: pedir("apagar_semana"))


def test_limpeza_so_leva_o_que_esta_na_previa(mundo):
    foto = pedir("apagar_semana")["foto"]
    assert [p["id"] for p in foto["partidas"]] == [PARTIDA] and foto["soltas"] == 0 and foto["mb"] == 120
    com = pedir("apagar_semana", com_sem_veredito=True, com_soltas=True)["foto"]
    assert len(com["partidas"]) == 2 and com["soltas"] == 2 and com["mb"] == 215


@pytest.mark.parametrize("corpo, codigo", [
    ({"acao": "punir"}, "acao_invalida"),
    ({"acao": "planilha"}, "campo_faltando"),
    ({"acao": "planilha", "semana": SEMANA, "linha": 3}, "campo_nao_aceito"),
    ({"acao": "drive_smurf", "comparacao": COMP, "drive": "C:/"}, "campo_nao_aceito"),
    ({"acao": "apagar_voz", "item": "../x"}, "item_invalido"),
    ({"acao": "apagar_semana", "semana": SEMANA, "com_soltas": "sim"}, "campo_invalido"),
    ({"acao": "apagar_semana", "semana": SEMANA, "com_soltas": True, "jogador": "111"}, "campo_invalido"),
    ({"acao": "apagar_voz", "item": "voz_ffffffff"}, "item_inexistente"),
])
def test_recusas_do_rascunho(mundo, corpo, codigo):
    recusa(codigo, lambda: api.ROTAS_LER["rascunho"](corpo))
    assert mundo.agidos == []


def test_rascunho_de_um_tipo_nao_serve_para_outro(mundo):
    saida = pedir("apagar_voz")
    recusa("tipo_diferente", lambda: executar({**saida, "tipo": "replay.drive"}))
    assert mundo.agidos == []


@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_alvo_que_muda_depois_da_reserva_nao_age(mundo, acao):
    """O fluxo já remontou a ficha; a mudança vem na hora do executor, que relê antes do clique."""
    saida = pedir(acao)
    pedido = cr.montar(saida["tipo"], saida["caso"], escritas.DECISAO, ("A",))
    assert cr.ler_alvo(pedido).contas == pedido.contas
    MUDA[acao](mundo)
    with pytest.raises(NadaAplicado):
        cr.executar(pedido, Guarda(cr.CAMINHOS[saida["tipo"]], pedido, escritas.DECISAO))
    assert mundo.agidos == []


def test_ninguem_importa_o_caminho_e_so_ele_age_no_replay():
    """B1 do Cyber: o app só alcança a ação real pela montagem do fluxo, nunca por atalho."""
    raiz = Path(cr.__file__).resolve().parents[1]
    importam, agem = set(), set()
    for pasta in ("app_unico", "modulos", "toxigarga_core"):
        for arquivo in (raiz / pasta).rglob("*.py"):
            nome = arquivo.relative_to(raiz).as_posix()
            for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8-sig"))):
                if isinstance(no, (ast.Import, ast.ImportFrom)):
                    nomes = [a.name for a in no.names] + [getattr(no, "module", None) or ""]
                    if any(n.split(".")[-1] == "caminho_replay" for n in nomes):
                        importam.add(nome)
                    if (getattr(no, "module", None) or "").endswith("motor") and {a.name for a in no.names} & {"agir", "ROTAS_REAIS"}:
                        agem.add(nome)
                if isinstance(no, ast.Attribute) and no.attr in ("agir", "ROTAS_REAIS") and getattr(no.value, "id", "") == "motor":
                    agem.add(nome)
                if isinstance(no, ast.Constant) and no.value == "app_unico.caminho_replay":
                    importam.add(nome)
    assert (importam, agem) == ({"app_unico/caminho_novo.py"}, {"app_unico/caminho_replay.py"})



@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_replay_sem_a_trava_nao_ganha_rascunho(mundo, acao):
    """Condição do Cyber: o Replay clássico que não reserva no registro não recebe pedido do app."""
    mundo.trava = None
    recusa("replay_desatualizado", lambda: pedir(acao))
    assert mundo.agidos == []


def test_replay_trocado_por_um_antigo_entre_os_passos_nao_age(mundo):
    saida = pedir("apagar_voz")
    with pytest.raises(ErroDeRota):
        executar(saida, entre=lambda: setattr(mundo, "trava", None))
    assert mundo.agidos == []


@pytest.mark.parametrize("corpo, codigo", [
    ({"acao": "nome", "nome": " ", "nick": "n"}, "nome_invalido"),
    ({"acao": "nome", "nome": "n", "nick": 3}, "nick_invalido"),
    ({"acao": "drive_prova_pronta", "tipo": "partida", "ref": PARTIDA, "titulo": "x"}, "tipo_invalido"),
    ({"acao": "drive_prova_pronta", "tipo": "chat", "ref": PARTIDA, "titulo": ".."}, "titulo_invalido"),
    ({"acao": "drive_prova_pronta", "tipo": "chat", "ref": PARTIDA, "titulo": "a/b - 9000001"}, "titulo_invalido"),
    ({"acao": "drive_prova_pronta", "tipo": "chat", "ref": PARTIDA, "titulo": "outro - 9000002"}, "titulo_invalido"),
    ({"acao": "drive_prova_pronta", "tipo": "avulsa", "ref": "voz_ffffffff", "titulo": "x"}, "item_inexistente"),
])
def test_recusas_do_nome_e_da_prova_pronta(mundo, corpo, codigo):
    recusa(codigo, lambda: api.ROTAS_LER["rascunho"](corpo))
    assert mundo.agidos == []


# ---------------------------------------------------------------- a trava de verdade do Replay (branch replay-trava)
def _trava_do_replay(monkeypatch):
    pasta = Path(__file__).resolve().parents[3] / "ReplayGC-trava"
    if not (pasta / "trava_app.py").exists():
        pytest.skip("worktree ReplayGC-trava não está ao lado")
    from toxigarga_core.acoes import registro
    monkeypatch.setitem(sys.modules, "registro_acoes", registro)
    spec = importlib.util.spec_from_file_location("trava_app_teste", pasta / "trava_app.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _partes(nome, c):
    """O alvo como o `replay_app.py` o monta a partir do corpo que recebe."""
    if nome == "planilha":
        return "replay.planilha", ("planilha", c["semana"])
    if nome == "drive_prova":
        return "replay.drive", ("drive", f"{c['nome']} - {int(c['id'])}")
    if nome == "drive_prova_pronta":
        return "replay.drive", ("drive", c["titulo"])
    if nome == "drive_smurf":
        return "replay.drive", ("drive", c["id"])
    if nome == "nome":
        return "replay.drive", ("nome", c["nome"], c["nick"])
    if nome == "apagar_semana":
        return "replay.apagar", ("apagar", "semana", c["semana"], c["jogador"], ",".join(sorted(c["ids"])), c["soltas"])
    return "replay.apagar", ("apagar", c["id"])


@pytest.mark.parametrize("acao", sorted(PEDIDOS))
def test_o_replay_aceita_a_reserva_do_app_uma_vez(mundo, monkeypatch, acao):
    trava, original, aceitos = _trava_do_replay(monkeypatch), motor.agir, []

    def agir(nome, corpo):
        tipo, partes = _partes(nome, corpo)
        t = trava.Trava(tipo, partes, corpo["reserva"])
        t.aceitar()                                            # com a reserva do app em andamento: passa
        with pytest.raises(trava.Recusado):
            t.aceitar()                                        # só uma vez
        aceitos.append(nome)
        return original(nome, corpo)

    monkeypatch.setattr(motor, "agir", agir)
    assert executar(pedir(acao))["executada"] is True and len(aceitos) == 1


def test_a_chave_e_a_conta_sao_as_mesmas_dos_dois_lados(monkeypatch):
    trava = _trava_do_replay(monkeypatch)
    meu = escritas.alvo("", "apagar", ITEM)
    assert (meu["chave"], meu["conta"]) == trava.alvo("apagar", ITEM)
