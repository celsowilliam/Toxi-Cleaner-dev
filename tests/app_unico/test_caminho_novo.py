"""Passo 8c: o Caminho real de toxi.punir. Motor FALSO (chama a porta como o motor real) e página FALSA. Nada na GC."""
import logging
import os
from types import MappingProxyType, SimpleNamespace

import pytest

from app_unico import acoes_fluxo as af
from app_unico import config
from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api
from app_unico.tokens import Tokens
from modulos.garga import core
from app_unico import caminho_novo as cn
from modulos.toxi import punicoes_aplicadas
from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import RegistroAcoes

TIPO = "toxi.punir"
REPORT = "100"
CASO = api._caso_id(REPORT)
DADOS = {"motivo_id": "4", "prova": "https://youtu.be/x", "descricao": "xingou", "staff": "Celso", "alerta": "",
         "avisar_denunciante": ""}
DENUNCIANTE = "555"                     # o reportante salvo no registro (só o ID)
CLIQUES = []


# ------------------------------------------------------------------ motor falso (chama a porta como o motor real)
def roteiro_ok(porta, cfg, fila):
    if cfg["modo"] == core.MODO_RESULTADO:
        porta.report(lambda: REPORT, lambda: CLIQUES.append("report"), lambda: None)
    else:
        for c in cfg["smurfs_ids"]:
            porta.conta(c, lambda c=c: c, lambda c=c: CLIQUES.append(c), lambda: None)
        if cfg.get("resultado_final"):
            porta.report(lambda: REPORT, lambda: CLIQUES.append("report"), lambda: None)
    fila.put(("fim_ban", 1, 0, "Vários", []))


def erro_antes_do_clique(porta, cfg, fila):
    fila.put(("erro", "Perfil em uso"))


def erro_depois_do_clique(porta, cfg, fila):
    if cfg["modo"] != core.MODO_RESULTADO:
        c = cfg["smurfs_ids"][0]
        porta.conta(c, lambda: c, lambda: CLIQUES.append(c), lambda: None)
        fila.put(("erro", "caiu depois do clique"))


def pagina_de_outro_jogador(porta, cfg, fila):
    if cfg["modo"] != core.MODO_RESULTADO:
        porta.conta(cfg["smurfs_ids"][0], lambda: "999", lambda: CLIQUES.append("x"), lambda: None)
    fila.put(("erro", "Gravação parada"))


class Motor:
    roteiro = roteiro_ok
    criados = []

    def __init__(self, fila_eventos, evento_login, porta=None, **cfg):
        self.fila, self.porta, self.cfg = fila_eventos, porta, cfg
        Motor.criados.append(cfg)

    def run(self):
        Motor.roteiro(self.porta, self.cfg, self.fila)


@pytest.fixture
def mundo(monkeypatch):
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, TIPO: donos.NOVO}))
    RegistroAcoes().definir_dono(TIPO, donos.NOVO)
    itens = [{"id": REPORT, "grupo": "revisao", "registro": {"reportante": DENUNCIANTE, "jogadores": [
        {"id": "111", "nick": "Ana"}, {"id": "222", "nick": "Bia"}]}}]
    monkeypatch.setitem(api._fontes, "itens", lambda: itens)
    pagina = {"numero": REPORT, "jogadores": [("111", "Ana"), ("222", "Bia")], "reportante": (DENUNCIANTE, "Carla")}
    monkeypatch.setattr(cn, "_ler_vivo", lambda numero: (pagina["numero"], list(pagina["jogadores"]), pagina["reportante"]))
    monkeypatch.setattr(cn, "_admin", lambda: "")
    monkeypatch.setattr(cn, "_motor_cls", Motor)
    Motor.roteiro, Motor.criados = roteiro_ok, []
    CLIQUES.clear()
    return SimpleNamespace(pagina=pagina, cliques=CLIQUES, motor=Motor)


def corpo(decisao, letras=("A", "B"), dados=None):
    return {"tipo": TIPO, "caso": CASO, "decisao": decisao, "letras": list(letras),
            "dados": dict(DADOS) if dados is None else dados}


def executa(decisao, letras=("A", "B"), dados=None):
    """Preparar + confirmar, como a tela faz (token de uso único, texto exato). Devolve a resposta da confirmação."""
    tokens = Tokens()
    f = cn.montar_fluxo(tokens)
    c = corpo(decisao, letras, dados)
    r = f.preparar(c)
    estado_token, dados_token = tokens.validar(r["token"], "acao")
    assert estado_token == "ok"
    return f.confirmar({**c, "confirmacao": af.TEXTO_CONFIRMACAO}, dados_token["pedido"])


# o registro guarda UMA ação por report (o conjunto de contas + o Resultado "0"), como no fluxo de 8a
COMBO = ["111", "222", af.CONTA_REPORT]


def estado(contas=COMBO, report=REPORT):
    return RegistroAcoes().estado_de(TIPO, report, contas)


# ------------------------------------------------------------------ montar (1)
def test_pagina_igual_a_ficha_nao_diverge(mundo):
    p = cn.montar(CASO, "1", ("A", "B"))
    assert p.divergente is False and p.report == REPORT
    assert p.resumo["letras"][0] == {"letra": "A", "salvo": {"id": "111", "nick": "Ana"},
                                     "pagina": {"id": "111", "nick": "Ana"}, "bate": True}


@pytest.mark.parametrize("mudar", [
    lambda m: m.pagina.update(jogadores=[("333", "Ana"), ("222", "Bia")]),     # ID trocado
    lambda m: m.pagina.update(jogadores=[("111", "Outra"), ("222", "Bia")]),   # nick diferente
    lambda m: m.pagina.update(numero="101"),                                   # outro report na tela
    lambda m: m.pagina.update(jogadores=[("111", "Ana")]),                     # falta uma letra na página
    lambda m: m.pagina.update(jogadores=[("222", "Bia"), ("111", "Ana")]),     # ordem trocada
])
def test_qualquer_diferenca_deixa_divergente(mundo, mudar):
    mudar(mundo)
    assert cn.montar(CASO, "1", ("A", "B")).divergente is True


def test_divergente_nao_ganha_token_e_bloqueia(mundo):
    mundo.pagina["jogadores"] = [("333", "Ana"), ("222", "Bia")]
    r = cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert r["bloqueado"] is True and "token" not in r
    assert r["resumo"]["letras"][0]["bate"] is False


def test_conta_ja_punida_neste_report_recusa(mundo):
    punicoes_aplicadas.registrar(REPORT, "111", "C2", quem="Celso")
    with pytest.raises(ErroDeRota) as e:
        cn.montar(CASO, "1", ("A",))
    assert (e.value.status, e.value.codigo) == (409, "conta_ja_punida_neste_report")


def test_ficha_lida_em_e_a_hora_da_leitura_ao_vivo(mundo, monkeypatch):
    monkeypatch.setattr(cn, "_agora", lambda: 555.0)
    assert cn.montar(CASO, "1", ("A",)).ficha_lida_em == 555.0


def test_leitura_indisponivel_nao_monta_nada(mundo, monkeypatch):
    def fora(numero):
        raise cn.LeituraIndisponivel("login não feito")
    monkeypatch.setattr(cn, "_ler_vivo", fora)
    with pytest.raises(ErroDeRota) as e:
        cn.montar(CASO, "1", ("A",))
    assert (e.value.status, e.value.codigo) == (503, "leitura_indisponivel")


# ------------------------------------------------------------------ ler_alvo (2) e ler_conta (3)
def test_ler_alvo_devolve_o_que_a_pagina_mostra_e_nao_a_ficha(mundo):
    mundo.pagina["jogadores"] = [("333", "Ana"), ("222", "Bia")]          # a ficha salva diz 111
    prova = cn.ler_alvo(af.Pedido(REPORT, {"A": "111", "B": "222"}, {}, 0.0))
    assert prova.report == REPORT and prova.contas == {"A": "333", "B": "222"}


def test_ler_alvo_com_cabecalho_de_outro_report_devolve_outro_numero(mundo):
    mundo.pagina["numero"] = "101"
    assert cn.ler_alvo(af.Pedido(REPORT, {"A": "111"}, {}, 0.0)).report == "101"


def test_ler_conta_sem_pagina_do_motor_levanta(mundo):
    with pytest.raises(cn.LeituraIndisponivel):
        cn.ler_conta(af.Pedido(REPORT, {"A": "111"}, {}, 0.0), "A")


# ------------------------------------------------------------------ executar (4) pelo fluxo de verdade
def test_caminho_feliz_grava_cada_conta_e_o_resultado_no_fim(mundo):
    assert executa({"A": "2", "B": "ban"})["executada"] is True
    assert mundo.cliques == ["111", "222", "report"]
    assert estado() == "feito"


def test_por_letra_manda_o_nivel_e_nao_alerta_o_denunciante(mundo):
    executa({"A": "2", "B": "ban"})
    punicao = next(c for c in mundo.motor.criados if c["modo"] == core.MODO_TOXICIDADE)
    assert punicao["nivel_por_alvo"] == {"111": "2", "222": core.NIVEL_BAN}
    assert not any(c["toxicidade"].get("reportante_id") for c in mundo.motor.criados)
    assert not any(c["modo"] == core.MODO_ALERTA for c in mundo.motor.criados)


def test_alerta_usa_o_tipo_escolhido_no_cartao(mundo):
    executa({"A": "alerta", "B": "1"}, dados={**DADOS, "alerta": "denuncia_falsa"})
    alerta = next(c for c in mundo.motor.criados if c["modo"] == core.MODO_ALERTA)
    assert alerta["smurfs_ids"] == ["111"] and alerta["toxicidade"]["nome"]


def test_invalido_so_grava_o_resultado_com_o_comentario_do_staff(mundo):
    assert executa("invalido")["executada"] is True
    assert mundo.cliques == ["report"]
    assert [c["modo"] for c in mundo.motor.criados] == [core.MODO_RESULTADO]
    assert mundo.motor.criados[0]["toxicidade"]["comentario"] == "Celso - Inválido"


def test_sem_staff_nada_e_clicado(mundo):
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"}, dados={**DADOS, "staff": ""})
    assert e.value.codigo == "nada_aplicado"
    assert mundo.motor.criados == [] and mundo.cliques == []


def test_erro_antes_do_clique_e_nada_aplicado_e_pode_tentar_de_novo(mundo):
    Motor.roteiro = erro_antes_do_clique
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert e.value.codigo == "nada_aplicado" and mundo.cliques == []
    assert estado() == "falhou"                            # liberada: a próxima tentativa passa
    Motor.roteiro = roteiro_ok
    assert executa({"A": "2", "B": "ban"})["executada"] is True


def test_erro_depois_do_clique_e_resultado_incerto_e_nunca_repete(mundo):
    Motor.roteiro = erro_depois_do_clique
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert (e.value.status, e.value.codigo) == (502, "resultado_incerto")
    assert mundo.cliques == ["111"]
    assert estado() == "incerto"


def test_porta_recusa_conta_de_outro_jogador_antes_do_clique(mundo):
    Motor.roteiro = pagina_de_outro_jogador
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert mundo.cliques == []                              # a Guarda confere a página do jogador antes de clicar
    # o alvo mudou (a Guarda ficou estragada): pela regra do 8a isto nunca vira "nada aplicado", fica incerto
    assert (e.value.status, e.value.codigo) == (502, "resultado_incerto")
    assert estado() == "incerto"


def test_decisao_que_nao_age_por_letra_e_recusada(mundo):
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo({"A": "nada", "B": "ban"}))
    assert e.value.codigo == "decisao_invalida"


def test_dados_fora_do_contrato_sao_recusados(mundo):
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar({**corpo("1"), "dados": {**DADOS, "report": "100"}})
    assert e.value.codigo == "dados_invalidos"
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar({**corpo("1"), "dados": {k: v for k, v in DADOS.items() if k != "staff"}})
    assert e.value.codigo == "dados_invalidos"


def estoura_com_dados(porta, cfg, fila):
    raise RuntimeError(f"falha com {cfg['smurfs_ids']} Ana {REPORT}")


@pytest.mark.parametrize("roteiro", [erro_depois_do_clique, estoura_com_dados])
def test_log_nao_mostra_report_id_nick_nem_conta(mundo, caplog, roteiro):
    caplog.set_level(logging.DEBUG)
    Motor.roteiro = roteiro
    with pytest.raises(ErroDeRota):
        executa({"A": "2", "B": "ban"})
    texto = " ".join(r.getMessage() for r in caplog.records)
    for proibido in (REPORT, "111", "Ana", "76561"):
        assert proibido not in texto


# ------------------------------------------------------------------ desligado e fora do app
def test_registro_que_ainda_diz_classico_recusa_501(monkeypatch):
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, TIPO: donos.NOVO}))
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert e.value.codigo == "acao_real_desligada"


def test_o_app_nao_importa_o_caminho_novo():
    """Só o próprio módulo pode ter o nome; nenhum outro arquivo do app usa o caminho (desligado)."""
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for pasta, _, arquivos in os.walk(os.path.join(raiz, "app_unico")):
        for nome in arquivos:
            if nome.endswith(".py") and nome != "caminho_novo.py":
                with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                    assert "caminho_novo" not in f.read(), nome


def test_config_do_app_continua_desligada():
    assert config.ACOES_REAIS_LIGADAS is False


def test_pagina_que_muda_entre_preparar_e_confirmar_nao_executa(mundo):
    tokens = Tokens()
    f = cn.montar_fluxo(tokens)
    c = corpo("1")
    r = f.preparar(c)
    _, dados_token = tokens.validar(r["token"], "acao")
    mundo.pagina["jogadores"] = [("333", "Ana"), ("222", "Bia")]       # o site trocou o jogador da letra A
    with pytest.raises(ErroDeRota) as e:
        f.confirmar({**c, "confirmacao": af.TEXTO_CONFIRMACAO}, dados_token["pedido"])
    assert (e.value.status, e.value.codigo) == (409, "ficha_mudou")
    assert mundo.cliques == [] and Motor.criados == []


# ------------------------------------------------------------------ alerta ao denunciante (conta R, desligado por padrão)
SIM = {**DADOS, "avisar_denunciante": "sim"}


def test_avisar_com_valor_fora_do_contrato_e_recusado(mundo):
    with pytest.raises(ErroDeRota) as e:
        cn.montar(CASO, "1", ("A",), dados={**DADOS, "avisar_denunciante": "talvez"})
    assert (e.value.status, e.value.codigo) == (400, "dados_invalidos")


def test_sem_avisar_nao_entra_conta_r_nem_linha_r(mundo):
    p = cn.montar(CASO, "1", ("A", "B"), dados=DADOS)
    assert set(p.contas) == {"A", "B"} and [x["letra"] for x in p.resumo["letras"]] == ["A", "B"]


def test_avisar_acrescenta_r_com_o_denunciante_salvo_e_confere_na_linha(mundo):
    p = cn.montar(CASO, "1", ("A",), dados=SIM)
    assert p.contas == {"A": "111", "R": DENUNCIANTE} and p.divergente is False
    assert p.resumo["letras"][-1] == {"letra": "R", "salvo": {"id": DENUNCIANTE, "nick": ""},
                                      "pagina": {"id": DENUNCIANTE, "nick": "Carla"}, "bate": True}


def test_avisar_feliz_clica_o_denunciante_depois_das_letras_e_avisa_com_o_payload_da_analise(mundo):
    assert executa({"A": "2", "B": "ban"}, dados=SIM)["executada"] is True
    assert mundo.cliques.index(DENUNCIANTE) > mundo.cliques.index("222")          # ele entra depois das letras
    assert mundo.cliques[-1] == "report"
    alerta = [c for c in mundo.motor.criados if c["modo"] == core.MODO_ALERTA and DENUNCIANTE in c["smurfs_ids"]]
    assert len(alerta) == 1 and alerta[0]["toxicidade"]["nome"]


@pytest.mark.parametrize("mudar", [
    lambda m: m.pagina.update(reportante=("999", "Carla")),       # o site mostra outro denunciante
    lambda m: m.pagina.update(reportante=("", "")),               # página sem denunciante: não lido
    lambda m: m.pagina.update(reportante=(DENUNCIANTE, "Outra")),  # nick diferente não muda o ID: continua bate
])
def test_denunciante_que_nao_bate_bloqueia_e_nick_sozinho_nao_bloqueia(mundo, mudar):
    mudar(mundo)
    p = cn.montar(CASO, "1", ("A",), dados=SIM)
    assert p.divergente is (mundo.pagina["reportante"][0] != DENUNCIANTE)


def test_denunciante_que_nao_bate_nao_ganha_token_e_nao_clica(mundo):
    mundo.pagina["reportante"] = ("999", "Carla")
    r = cn.montar_fluxo(Tokens()).preparar(corpo("1", dados=SIM))
    assert r["bloqueado"] is True and "token" not in r
    assert [x for x in r["resumo"]["letras"] if x["letra"] == "R"][0]["bate"] is False
    assert mundo.cliques == [] and Motor.criados == []


def test_denunciante_salvo_vazio_e_divergente_nunca_avisa_na_duvida(mundo):
    api._fontes["itens"] = lambda: [{"id": REPORT, "grupo": "revisao", "registro": {"reportante": "", "jogadores": [
        {"id": "111", "nick": "Ana"}, {"id": "222", "nick": "Bia"}]}}]
    assert cn.montar(CASO, "1", ("A",), dados=SIM).divergente is True


def test_avisar_com_invalido_ou_insuficiente_e_recusado_sem_clique(mundo):
    for decisao in ("invalido", "insuficiente"):
        with pytest.raises(ErroDeRota) as e:
            cn.montar(CASO, decisao, ("A", "B"), dados=SIM)
        assert (e.value.status, e.value.codigo) == (409, "denunciante_sem_punicao")
    assert mundo.cliques == []


def test_denunciante_tambem_reportado_e_recusado(mundo):
    mundo.pagina["reportante"] = ("222", "Bia")                  # o denunciante é o jogador B do report
    with pytest.raises(ErroDeRota) as e:
        cn.montar(CASO, "1", ("A",), dados=SIM)
    assert (e.value.status, e.value.codigo) == (409, "denunciante_reportado")


def test_denunciante_ja_avisado_neste_report_e_recusado(mundo):
    punicoes_aplicadas.registrar(REPORT, DENUNCIANTE, "Alerta", quem="Celso")
    with pytest.raises(ErroDeRota) as e:
        cn.montar(CASO, "1", ("A",), dados=SIM)
    assert (e.value.status, e.value.codigo) == (409, "denunciante_ja_avisado")


def test_ler_alvo_le_o_denunciante_no_perfil_da_pagina_e_nao_a_ficha(mundo):
    mundo.pagina["reportante"] = ("999", "Carla")
    prova = cn.ler_alvo(af.Pedido(REPORT, {"A": "111", "R": DENUNCIANTE}, {}, 0.0))
    assert prova.contas == {"A": "111", "R": "999"}


def test_ler_conta_cobre_r_pela_pagina_do_motor(mundo, monkeypatch):
    monkeypatch.setattr(cn._atual, "ler", lambda: DENUNCIANTE, raising=False)
    assert cn.ler_conta(af.Pedido(REPORT, {"R": DENUNCIANTE}, {}, 0.0), "R") == DENUNCIANTE


def test_payload_do_motor_so_avisa_com_r_e_nunca_pune_o_denunciante(mundo):
    p = af.Pedido(REPORT, {"A": "111", "R": DENUNCIANTE}, {}, 0.0)
    d = cn._payload(p, "2", DADOS)
    assert d["alertar_reportante"] is True and d["reportante_id"] == DENUNCIANTE
    assert [j["id"] for j in d["jogadores"]] == ["111"]
    sem = cn._payload(af.Pedido(REPORT, {"A": "111"}, {}, 0.0), "2", DADOS)
    assert sem["alertar_reportante"] is False and sem["reportante_id"] == ""


def test_denunciante_nao_lido_nem_salvo_nem_na_pagina_e_divergente(mundo):
    api._fontes["itens"] = lambda: [{"id": REPORT, "grupo": "revisao", "registro": {"reportante": "", "jogadores": [
        {"id": "111", "nick": "Ana"}, {"id": "222", "nick": "Bia"}]}}]
    mundo.pagina["reportante"] = ("", "")
    p = cn.montar(CASO, "1", ("A",), dados=SIM)
    assert p.divergente is True and p.resumo["letras"][-1]["bate"] is False
