"""Formulário de punição do app novo: mesmo plano do motor que a tela antiga do Garga, e recusa de tudo que está fora da
lista. Só validação: nada abre navegador. IDs falsos."""
import queue
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace as N

import pytest

from app_unico.contrato import ErroDeRota, carregar_secoes
from app_unico.secoes.punir import api, rascunho
from app_unico.secoes.smurf import api as smurf
from modulos.garga import core
from modulos.garga import main as antigo
from modulos.garga.alertas import ALERTAS

A, B, C = "76561198000000001", "76561198000000002", "76561198000000003"


@pytest.fixture(autouse=True)
def limpo():
    rascunho.limpar()
    yield
    rascunho.limpar()


def corpo(modalidade, **campos):
    return {"modalidade": modalidade, "admin_id": "111", **campos}


EXEMPLOS = {
    "smurf": corpo("smurf", principal="100001", smurfs="100002, 100003", obs_principal="op", obs_smurfs="",
                   nivel="3", principal_inativa=True, motivo_ban=core.MOTIVO_SMURF),
    "smurf_sem_punicao": corpo("smurf_sem_punicao", principal="100001", smurfs="100002", obs_principal="", obs_smurfs="",
                               motivo_ban=core.MOTIVO_SMURF),
    "inversao": corpo("inversao", conta_atual="100001", contas_novas="100002", observacao="troca", nivel="2",
                      principal_inativa=False, motivo_ban=core.MOTIVO_SMURF),
    "compartilhamento": corpo("compartilhamento", contas="100001 100002", observacao="mesma conta", nivel="4"),
    "toxicidade": corpo("toxicidade", reportante="100009", partida="https://x/partida/555", motivo_id="23",
                        descricao="xingou", prova="https://x/prova",
                        jogadores=[{"conta": "100001", "nivel": "1"}, {"conta": "100002", "nivel": "ban"}],
                        motivo_ban=core.MOTIVO_TOXICIDADE_BAN),
    "alerta": corpo("alerta", alerta="padrao", assunto="", texto="", contas="100001 100002 100001"),
}


def motor(cfg):
    return core.GargaEnforcer(**cfg, fila_eventos=queue.Queue(), evento_login=threading.Event())


def cfg_antigo(modalidade, c):
    """O `cfg` que a tela antiga montaria com os mesmos campos (`GargaApp._ler_config_banimento`)."""
    modo = next(m[4] for m in rascunho.MODALIDADES if m[0] == modalidade)
    campo = lambda v="": N(value=v)
    avisos = []
    tela = N(
        cb_modo=campo(modo), cb_nivel=campo(c.get("nivel") or core.NIVEL_PADRAO), txt_prova=campo(c.get("prova", "")),
        chk_main_inativa=campo(c.get("principal_inativa", False)), chk_invisivel=campo(False),
        txt_main_id=campo(c.get("principal", "")), txt_smurfs=campo(c.get("smurfs", "")),
        txt_obs_pri=campo(c.get("obs_principal", "")), txt_obs_smu=campo(c.get("obs_smurfs", "")),
        txt_inv_atual=campo(c.get("conta_atual", "")), txt_inv_nova=campo(c.get("contas_novas", "")),
        txt_nota_inv=campo(c.get("observacao", "")), txt_comp_ids=campo(c.get("contas", "")),
        txt_obs_comp=campo(c.get("observacao", "")), txt_reportante=campo(c.get("reportante", "")),
        txt_partida=campo(c.get("partida", "")), dd_motivo=campo(c.get("motivo_id")),
        txt_descricao=campo(c.get("descricao", "")), txt_alerta_ids=campo(c.get("contas", "")),
        dd_alerta=campo(c.get("alerta")), _mensagem_editada=None,
        linhas_tox=[{"txt": campo(j["conta"]), "dd": campo(j["nivel"])} for j in c.get("jogadores", [])],
        _admin_id=lambda: c["admin_id"], _toast=lambda *a: avisos.append(a),
    )
    for nome in ("_ler_config_banimento", "_config_smurf", "_config_inversao", "_config_compartilhamento",
                 "_config_toxicidade", "_config_alerta", "_ler_ids", "_ler_jogadores", "_alerta_escolhido",
                 "_alerta_padrao", "_rotulo_nivel"):
        setattr(tela, nome, getattr(antigo.GargaApp, nome).__get__(tela))
    saida = tela._ler_config_banimento()
    assert saida is not None, avisos
    return saida[0]


@pytest.mark.parametrize("modalidade", list(EXEMPLOS))
def test_o_motor_faz_o_mesmo_plano_que_com_a_tela_antiga(modalidade):
    r = rascunho.criar(EXEMPLOS[modalidade])
    cfg = dict(r.cfg)
    if modalidade == "toxicidade":      # a ÚNICA diferença de propósito: a observação do ban vai com as URLs (regra de 08/12)
        cfg["toxicidade"] = {k: v for k, v in cfg["toxicidade"].items() if k not in ("partida_url", "reportante_url")}
    novo, velho = motor(cfg), motor(cfg_antigo(modalidade, EXEMPLOS[modalidade]))
    assert novo._montar_plano() == velho._montar_plano()
    assert [x[0] for x in novo._montar_plano()] == [r.contas[x["letra"]] for x in r.linhas]     # letra = ordem do motor
    assert r.tipo == (rascunho.SMURF if modalidade.startswith(("smurf", "inversao")) else rascunho.GARGA)


def test_sem_punir_a_principal_nao_tem_cartao_ban_nem_mensagem_na_principal():
    r = rascunho.criar(EXEMPLOS["smurf_sem_punicao"])
    plano = {alvo: [a["tipo"] for a in acoes] for alvo, acoes, _ in motor(dict(r.cfg))._montar_plano()}
    assert plano == {"100002": ["ban"], "100001": ["observacao"]}


@pytest.mark.parametrize("modalidade,troca,codigo", [
    ("smurf", {"nivel": "6"}, "nivel_invalido"), ("smurf", {"nivel": ""}, "nivel_invalido"),
    ("smurf", {"nivel": "ban"}, "nivel_invalido"), ("smurf", {"nivel": 2}, "nivel_invalido"),
    ("smurf", {"principal": ""}, "principal_vazia"), ("smurf", {"smurfs": ""}, "smurf_vazia"),
    ("smurf", {"smurfs": "100001"}, "principal_e_smurf"), ("smurf", {"smurfs": "100002 100002"}, "conta_repetida"),
    ("smurf", {"smurfs": "abc"}, "conta_invalida"), ("smurf", {"principal_inativa": "sim"}, "campo_invalido"),
    ("smurf", {"admin_id": ""}, "admin_invalido"), ("smurf", {"main_id": "1"}, "campos_invalidos"),
    ("smurf_sem_punicao", {"nivel": "2"}, "campos_invalidos"),
    ("inversao", {"contas_novas": "100001"}, "principal_e_smurf"),
    ("compartilhamento", {"contas": ""}, "contas_vazias"),
    ("compartilhamento", {"contas": " ".join(str(200000 + i) for i in range(13))}, "contas_demais"),
    ("toxicidade", {"motivo_id": "999"}, "motivo_invalido"), ("toxicidade", {"motivo_id": ""}, "motivo_invalido"),
    ("toxicidade", {"prova": " "}, "prova_vazia"), ("toxicidade", {"descricao": ""}, "descricao_vazia"),
    ("toxicidade", {"reportante": ""}, "reportante_invalido"), ("toxicidade", {"partida": "sem"}, "partida_invalida"),
    ("toxicidade", {"jogadores": []}, "jogadores_invalidos"),
    ("toxicidade", {"jogadores": [{"conta": "100001", "nivel": ""}]}, "nivel_invalido"),
    ("toxicidade", {"jogadores": [{"conta": "100001", "nivel": "1"}] * 2}, "conta_repetida"),
    ("alerta", {"alerta": "qualquer"}, "alerta_invalido"), ("alerta", {"assunto": "só o título"}, "mensagem_incompleta"),
])
def test_recusa_sem_padrao_silencioso(modalidade, troca, codigo):
    with pytest.raises(ErroDeRota) as e:
        rascunho.criar({**EXEMPLOS[modalidade], **troca})
    assert (e.value.status, e.value.codigo) == (400, codigo)
    assert not rascunho._rascunhos


def test_modalidade_e_origem_desconhecidas():
    for ruim, codigo in (({"modalidade": "ban"}, "modalidade_invalida"),
                         ({**EXEMPLOS["alerta"], "origem": "par"}, "origem_invalida")):
        with pytest.raises(ErroDeRota) as e:
            rascunho.criar(ruim)
        assert e.value.codigo == codigo


def test_alerta_editado_vale_so_para_este_envio():
    r = rascunho.criar({**EXEMPLOS["alerta"], "assunto": "Meu título", "texto": "Meu texto"})
    assert r.cfg["toxicidade"]["texto"] == "Meu texto" and "editada" in r.textos["mensagem"]
    assert rascunho.criar(EXEMPLOS["alerta"]).cfg["toxicidade"]["texto"] != "Meu texto"


def test_rascunho_vence_e_a_copia_nao_altera_o_guardado(monkeypatch):
    r = rascunho.criar(EXEMPLOS["compartilhamento"])
    rascunho.buscar(r.caso).cfg["smurfs_ids"].append("999999")
    assert rascunho.buscar(r.caso).cfg["smurfs_ids"] == ["100001", "100002"]
    monkeypatch.setattr(rascunho, "_agora", lambda: r.criado + rascunho.VALIDADE_S + 1)
    assert rascunho.buscar(r.caso) is None


# ------------------------------------------------------------------ origem "par" (Painel de Smurf)
def conta(banido=False, admin=True, emac=True, idade=0):
    hora = (datetime.now() - timedelta(seconds=idade)).strftime("%H:%M:%S")
    return {"emac": {"nick": "n", "gc_id": "1"} if emac else None,
            "admin": {"banido": banido} if admin else None, "lido_em": hora}


@pytest.fixture
def foto(monkeypatch):
    f = {"estado": "pronto", "steams": [A, B, C], "contas": {"A": conta(), "B": conta(), "C": conta()}}
    monkeypatch.setattr(smurf, "motor", lambda: N(estado_par=N(foto=lambda: dict(f))))
    return f


def do_par(foto, modalidade="smurf", **troca):
    c = corpo(modalidade, origem="par", marca=smurf.rota_par_estado({})["marca"], principal="A", smurfs=["B"], nivel="2",
              motivo_ban=core.MOTIVO_SMURF)
    return api.rota_rascunho({**c, **troca})


def test_do_par_traduz_letras_nas_contas_lidas_pelo_app(foto):
    saida = do_par(foto)
    r = rascunho.buscar(saida["caso"])
    assert r.cfg["main_id"] == A and r.cfg["smurfs_ids"] == [B] and r.cfg["modo"] == core.MODO_SMURF
    assert saida["tipo"] == "smurf.punir" and [x["papel"] for x in saida["contas"]] == ["smurf", "principal"]
    assert C not in r.contas.values()


@pytest.mark.parametrize("modalidade,extra", [("smurf", {"so_observacao": True}), ("smurf_sem_punicao", {})])
def test_do_par_sem_punir_a_principal_vira_so_observacao(foto, modalidade, extra):
    saida = do_par(foto, modalidade, **extra)
    r = rascunho.buscar(saida["caso"])
    assert r.cfg["modo"] == core.MODO_SMURF_SEM_PUNICAO and r.modalidade == "smurf_sem_punicao"
    assert not r.cfg["punir_principal"] and not r.cfg["main_inativa"]
    assert "só observação" in saida["contas"][-1]["acao"]


@pytest.mark.parametrize("estraga,troca,codigo", [
    (lambda f: None, {"marca": "outra"}, "par_mudou"),
    (lambda f: f["contas"].update(B=conta(banido=True)), {}, "smurf_ja_banida"),
    (lambda f: f["contas"].update(B=conta(admin=False)), {}, "admin_nao_lido"),
    (lambda f: f["contas"].update(A=conta(emac=False)), {}, "conta_nao_lida"),
    (lambda f: f["contas"].update(A=conta(idade=6 * 60)), {}, "leitura_velha"),
    (lambda f: f.update(estado="buscando"), {}, "leitura_em_andamento"),
    (lambda f: None, {"smurfs": ["A"]}, "principal_invalida"),
    (lambda f: None, {"smurfs": [B]}, "smurf_invalida"),
    (lambda f: None, {"nivel": None}, "nivel_invalido"),
    (lambda f: None, {"steams": [A, B, C]}, "campos_invalidos"),
])
def test_do_par_recusa_na_duvida(foto, estraga, troca, codigo):
    marca = smurf.rota_par_estado({})["marca"]
    estraga(foto)
    with pytest.raises(ErroDeRota) as e:
        do_par(foto, **{"marca": marca, **troca})
    assert e.value.codigo == codigo and not rascunho._rascunhos


def test_a_marca_muda_com_o_par_e_nao_traz_steam():
    assert rascunho.marca_do_par([A, B]) != rascunho.marca_do_par([A, C])
    assert A not in rascunho.marca_do_par([A, B])


# ------------------------------------------------------------------ rotas
def test_a_secao_so_le_e_o_catalogo_traz_as_listas_do_motor(monkeypatch):
    monkeypatch.setattr(core, "load_local_prefs", lambda: {"admin_id": "42"})
    reg = carregar_secoes()
    assert "punir" not in reg.falhas and api.ROTAS_AGIR == {}
    assert {n for s, n, e in reg.listar() if s == "punir" and e == "ler"} == {"catalogo", "rascunho", "andamento", "nick", "jogador", "registros", "log", "rascunho_escrita", "ultimos", "demo", "nick", "jogador"}
    c = api.rota_catalogo({})
    assert [m["id"] for m in c["modalidades"]] == list(EXEMPLOS)
    assert [n["valor"] for n in c["niveis"]] == ["1", "2", "3", "4", "5"] and c["admin_id"] == "42"
    assert len(c["motivos"]) == len(core.MOTIVOS_PUNICAO) and len(c["alertas"]) == len(ALERTAS)


def test_andamento_fecha_o_que_ficou_aberto():
    api.iniciar_andamento("c_x", ["A", "B", "C"])
    api.marcar_alvo("A", "concluido", "Feito")
    api.marcar_alvo("B", "executando")
    api.encerrar_andamento("erro", "parou")
    foto = api.rota_andamento({})
    assert [x["estado"] for x in foto["alvos"]] == ["concluido", "interrompido", "ignorado"]
    assert foto["estado"] == "erro" and foto["mensagem"] == "parou"


# ------------------------------------------------------------------ motivo do banimento
def _recusa(c, codigo):
    with pytest.raises(ErroDeRota) as e:
        rascunho.criar(c)
    assert (e.value.status, e.value.codigo) == (400, codigo) and not rascunho._rascunhos


def test_a_lista_de_motivos_e_a_do_site_e_o_catalogo_traz_os_padroes():
    catalogo = api.rota_catalogo({})
    assert [x["valor"] for x in catalogo["motivos_ban"]] == [
        "Comportamento Tóxico", "Entrar em contato com a administração",
        "Entrar em contato com a administração - Chargeback", "Infração das Regras de Campeonato",
        "Conta banida por violação dos Termos de Uso",
        "Usuário suspenso por uso de conta secundária ou smurf na Gamers Club"]
    padrao = catalogo["motivo_ban_padrao"]
    assert padrao["toxicidade"] == "Comportamento Tóxico"
    assert padrao["smurf"] == padrao["smurf_sem_punicao"] == padrao["inversao"] == core.MOTIVO_SMURF


@pytest.mark.parametrize("modalidade", ["smurf", "smurf_sem_punicao", "inversao", "toxicidade"])
@pytest.mark.parametrize("motivo,codigo", [("", "motivo_ban_obrigatorio"), ("Outro", "motivo_ban_invalido"),
                                           (32, "motivo_ban_invalido")])
def test_ban_exige_motivo_da_lista(modalidade, motivo, codigo):
    _recusa({**EXEMPLOS[modalidade], "motivo_ban": motivo}, codigo)


@pytest.mark.parametrize("modalidade", ["smurf", "smurf_sem_punicao", "inversao", "toxicidade"])
def test_o_motor_bane_com_o_escolhido(modalidade):
    escolhido = "Infração das Regras de Campeonato"
    r = rascunho.criar({**EXEMPLOS[modalidade], "motivo_ban": escolhido})
    bans = [a["motivo"] for _, acoes, _ in motor(dict(r.cfg))._montar_plano() for a in acoes if a["tipo"] == "ban"]
    assert bans and set(bans) == {escolhido} and r.textos["motivo_ban"] == escolhido


def test_toxicidade_sem_ban_nao_leva_motivo():
    c = {**EXEMPLOS["toxicidade"], "jogadores": [{"conta": "100001", "nivel": "1"}]}
    _recusa(c, "motivo_ban_sem_ban")
    r = rascunho.criar({**c, "motivo_ban": ""})
    assert "motivo_ban" not in r.cfg and "motivo_ban" not in r.textos


@pytest.mark.parametrize("modalidade", ["compartilhamento", "alerta"])
def test_modalidade_sem_ban_nao_tem_o_campo(modalidade):
    _recusa({**EXEMPLOS[modalidade], "motivo_ban": core.MOTIVO_SMURF}, "campos_invalidos")


def test_do_par_exige_o_motivo(foto):
    with pytest.raises(ErroDeRota) as e:
        do_par(foto, motivo_ban="")
    assert e.value.codigo == "motivo_ban_obrigatorio" and not rascunho._rascunhos


def test_motor_recusa_motivo_fora_da_lista_e_o_antigo_segue_com_o_padrao():
    cfg = dict(rascunho.criar(EXEMPLOS["smurf"]).cfg)
    with pytest.raises(ValueError):
        motor({**cfg, "motivo_ban": "Outro"})
    del cfg["motivo_ban"]
    assert motor(cfg)._montar_plano()[0][1][0]["motivo"] == core.MOTIVO_SMURF


def test_so_ban_dispensa_o_motivo_de_cartao_e_cartao_continua_exigindo():
    from app_unico.secoes.punir import rascunho

    def montar(*niveis):
        corpo = {"reportante": "111111", "partida": "900", "motivo_id": "", "descricao": "x", "prova": "https://x.invalid/p",
                 "jogadores": [{"conta": str(222220 + i), "nivel": n} for i, n in enumerate(niveis)],
                 "motivo_ban": core.MOTIVO_TOXICIDADE_BAN}
        return rascunho._toxicidade(corpo, {})

    cfg, _, textos, _ = montar(core.NIVEL_BAN)
    assert cfg["toxicidade"]["motivo_id"] == "" and textos["motivo"] == "" and cfg["motivo_ban"] == core.MOTIVO_TOXICIDADE_BAN
    with pytest.raises(ErroDeRota):
        montar(core.NIVEL_BAN, "1")


def test_varios_denunciantes_so_ids_da_gc_e_um_errado_recusa_tudo():
    corpo = {"reportante": "50100, 50200,50100", "partida": "", "descricao": "texto", "prova": ".report", "motivo_id": core.MOTIVOS_PUNICAO[0][0],
             "jogadores": [{"conta": "100002", "nivel": "1"}]}
    cfg = {}
    saida = rascunho._toxicidade(corpo, cfg)
    t = saida[0]["toxicidade"]
    assert (t["reportante_id"], t["reportantes"], t["reportante_txt"]) == ("50100", "50100,50200", "50100, 50200")
    for ruim in ("50100, abc", "50100, 12", "50100, 76561190000000000"):
        with pytest.raises(ErroDeRota):
            rascunho._toxicidade({**corpo, "reportante": ruim}, {})
    um = rascunho._toxicidade({**corpo, "reportante": "50100"}, {})[0]["toxicidade"]
    assert "reportantes" not in um and um["reportante_id"] == "50100"


def test_cartao_manda_todos_no_campo_do_site_e_o_ban_guarda_a_lista_na_observacao():
    motor = N(toxicidade={"descricao": "texto", "partida_txt": "9", "reportante_txt": "50100, 50200", "reportantes": "50100,50200"})
    assert core.GargaEnforcer._nota_toxicidade(motor, cartao=True) == "texto - 9"
    assert core.GargaEnforcer._nota_toxicidade(motor) == "texto - 9 _ 50100, 50200"


def test_ban_de_toxicidade_exige_as_quatro_partes_e_monta_a_observacao():
    corpo = {"reportante": "50100", "partida": "900", "descricao": "falou isso", "prova": "https://drive.google.com/x",
             "motivo_ban": core.MOTIVOS_BAN[0][0], "jogadores": [{"conta": "100002", "nivel": core.NIVEL_BAN}]}
    t = rascunho._toxicidade(corpo, {})[0]
    motor = N(toxicidade=t["toxicidade"], prova=t["prova"])
    nota = f"{motor.prova} - {core.GargaEnforcer._nota_ban(motor)}"
    assert nota == ("https://drive.google.com/x - falou isso - https://gamersclub.com.br/lobby/partida/900"
                    " - https://gamersclub.com.br/player/50100")
    for campo, ruim in (("reportante", "50100,50200"), ("partida", ""), ("prova", ".report"), ("prova", ""), ("descricao", "")):
        with pytest.raises(ErroDeRota):
            rascunho._toxicidade({**corpo, campo: ruim}, {})


def test_cartao_pelo_report_vai_sem_partida_e_a_nota_e_so_prova_e_texto():
    corpo = {"reportante": "50100", "partida": "", "descricao": "xingou (900, 901)", "prova": ".report", "nota_limpa": True,
             "motivo_id": core.MOTIVOS_PUNICAO[0][0], "jogadores": [{"conta": "100002", "nivel": "1"}]}
    t = rascunho._toxicidade(corpo, {})[0]["toxicidade"]
    assert t["partida_id"] == ""
    assert core.GargaEnforcer._nota_toxicidade(N(toxicidade=t), cartao=True) == "xingou (900, 901)"


def test_a_nota_da_smurf_e_so_a_conta_principal():
    r = rascunho.criar({**EXEMPLOS["smurf"], "obs_smurfs": "texto que não vai"})
    assert r.cfg["obs_smurfs"] == ""
