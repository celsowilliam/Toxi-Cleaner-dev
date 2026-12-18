"""Passo 8c: o Caminho real de toxi.punir. Motor FALSO (chama a porta como o motor real) e página FALSA. Nada na GC."""
import http.client
import json
import logging
import os
import socket
from types import MappingProxyType, SimpleNamespace

import pytest

from app_unico import __main__ as principal
from app_unico import acoes_fluxo as af
from app_unico import config
from app_unico.arquivos import IndiceArquivos
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.caso_aberto import api
from app_unico.servidor import Servidor
from app_unico.tokens import Tokens
from modulos.garga import core
from app_unico import caminho_novo as cn
from modulos.toxi import punicoes_aplicadas
from toxigarga_core.acoes import classico, donos
from toxigarga_core.acoes.registro import RegistroAcoes



def porta_livre_qualquer() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


TIPO = "toxi.punir"
REPORT = "100"
CASO = api._caso_id(REPORT)
DADOS = {"motivo_id": "4", "prova": "https://youtu.be/x", "descricao": "xingou", "staff": "Celso", "alerta": "",
         "avisar_denunciante": "", "motivo_ban": ""}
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
    dados = dict(DADOS if dados is None else dados)
    valores = decisao.values() if isinstance(decisao, dict) else (decisao,)
    if "ban" in valores and dados.get("motivo_ban") == "":
        dados["motivo_ban"] = core.MOTIVO_TOXICIDADE_BAN          # o que a tela pré-seleciona
    return {"tipo": TIPO, "caso": CASO, "decisao": decisao, "letras": list(letras), "dados": dados}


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
    assert punicao["toxicidade"]["reportante_id"]          # campo obrigatório do cartão, mesmo sem notificar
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


# ------------------------------------------------------------------ chave do PC
def test_registro_que_ainda_diz_classico_recusa_501(monkeypatch):
    RegistroAcoes().definir_dono(TIPO, donos.CLASSICO)
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, TIPO: donos.NOVO}))
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert e.value.codigo == "acao_real_desligada"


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


# ------------------------------------------------------------------ 8c ligado: o app, a chave deste PC e o Clássico
def _app_ligado(tmp_path):
    servidor = Servidor(porta_livre_qualquer(), Registro(), Tokens(), IndiceArquivos(str(tmp_path)),
                        pasta_estatico=str(tmp_path))
    principal.ligar_acoes(servidor, servidor.tokens)
    servidor.iniciar()
    return servidor


def _post(servidor, rota, dados, token):
    c = http.client.HTTPConnection("127.0.0.1", servidor.porta, timeout=10)
    try:
        c.request("POST", rota, body=json.dumps(dados).encode(), headers={
            "Host": servidor.host_exato, "Origin": servidor.origem_exata, "Content-Type": "application/json",
            "Authorization": "Bearer " + token})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    finally:
        c.close()


def _sessao(servidor):
    return servidor.tokens.trocar_chave(servidor.tokens.nova_abertura())[0]


@pytest.fixture
def pc_do_classico(mundo, monkeypatch):
    """Como o app sai de fábrica: `DONOS` real e nada virado no registro deste PC."""
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({t: donos.CLASSICO for t in donos.DONOS}))
    RegistroAcoes().definir_dono(TIPO, donos.CLASSICO)
    return mundo


def test_app_ligado_sem_a_chave_do_pc_responde_501_e_nem_le_o_site(pc_do_classico, tmp_path, monkeypatch):
    monkeypatch.setattr(cn, "_ler_vivo", lambda numero: pytest.fail("leu o site"))
    srv = _app_ligado(tmp_path)
    try:
        assert _post(srv, "/api/acao/preparar", corpo("1"), _sessao(srv)) == (501, {"erro": "acao_real_desligada"})
        token = srv.tokens.emitir_acao("x")[0]
        pedido = {**corpo("1"), "confirmacao": af.TEXTO_CONFIRMACAO}
        assert _post(srv, "/api/acao/confirmar", pedido, token)[0] == 501
    finally:
        srv.parar()
    assert pc_do_classico.cliques == []


def test_app_ligado_com_a_chave_prepara_confirma_pela_rede_e_o_classico_passa_a_recusar(pc_do_classico, tmp_path):
    assert principal.trocar_dono("app", str(tmp_path)) == 0
    srv = _app_ligado(tmp_path)
    try:
        status, r = _post(srv, "/api/acao/preparar", corpo("1"), _sessao(srv))
        assert status == 200 and pc_do_classico.cliques == []                  # preparar nunca clica
        pedido = {**corpo("1"), "confirmacao": af.TEXTO_CONFIRMACAO}
        assert _post(srv, "/api/acao/confirmar", pedido, r["token"]) == (200, {"executada": True, "estado": "feito"})
        assert _post(srv, "/api/acao/confirmar", pedido, r["token"])[0] == 403
    finally:
        srv.parar()
    assert pc_do_classico.cliques == ["111", "222", "report"]
    assert set(punicoes_aplicadas.consultar(REPORT)) == {"111", "222"}
    with pytest.raises(classico.Recusado):
        classico.Trava(REPORT, ["111"]).reservar()
    with pytest.raises(classico.Recusado):                                     # outro report: a punição é do app
        classico.Trava("200", ["333"]).reservar()


def test_montar_sem_ligar_nao_tem_acao_nem_com_a_chave_do_pc(mundo, tmp_path):
    srv, tokens = principal.montar(porta_livre_qualquer(), str(tmp_path))
    assert srv.fluxo is None


def test_com_a_chave_geral_desligada_o_app_nao_registra_o_caminho(mundo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACOES_REAIS_LIGADAS", False)
    servidor = SimpleNamespace(fluxo=None)
    principal.ligar_acoes(servidor, Tokens())
    assert servidor.fluxo is None
    assert principal.trocar_dono("app", str(tmp_path)) == 1


@pytest.mark.parametrize("tipo", ["toxi.devolver_rp"])
def test_outro_tipo_segue_501_mesmo_com_o_registro_virado(mundo, tmp_path, tipo):
    RegistroAcoes().definir_dono(tipo, donos.NOVO)
    servidor = SimpleNamespace(fluxo=None)
    principal.ligar_acoes(servidor, Tokens())
    pedido = {**corpo("1"), "tipo": tipo}
    with pytest.raises(ErroDeRota) as e:
        servidor.fluxo.preparar(pedido)
    assert e.value.status == 501 and mundo.motor.criados == []


def test_a_chave_do_pc_vai_e_volta(pc_do_classico, tmp_path):
    arquivo = tmp_path / "dono_toxi_punir.txt"
    classico.Trava(REPORT, ["111"]).reservar().encerrar(())                    # de fábrica: o Clássico pune
    assert principal.trocar_dono("app", str(tmp_path)) == 0 and "APP NOVO" in arquivo.read_text(encoding="ascii")
    with pytest.raises(classico.Recusado):
        classico.Trava(REPORT, ["111"]).reservar()
    assert principal.trocar_dono("classico", str(tmp_path)) == 0 and "CLASSICO" in arquivo.read_text(encoding="ascii")
    classico.Trava(REPORT, ["111"]).reservar().encerrar(())


def test_trocar_com_registro_ilegivel_falha(mundo, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "")
    assert principal.trocar_dono("app", str(tmp_path)) == 1
    assert "NAO TROQUEI" in (tmp_path / "dono_toxi_punir.txt").read_text(encoding="ascii")


def test_main_com_a_opcao_so_troca_a_chave_e_sai(pc_do_classico, monkeypatch):
    monkeypatch.setattr(principal, "InstanciaUnica", lambda: pytest.fail("abriu o app"))
    assert principal.main(["--toxi-punir", "app"]) == 0
    assert RegistroAcoes().dono(TIPO) == donos.NOVO


def test_abrir_o_app_liga_o_caminho_e_nunca_troca_a_chave(pc_do_classico, monkeypatch):
    ligados = []
    srv = SimpleNamespace(iniciar=lambda: ligados.append(srv.fluxo), parar=lambda: None, url_abertura=lambda c: "", fluxo=None)
    inst = SimpleNamespace(adquirir=lambda: True, liberar=lambda: None, ouvir_reaberturas=lambda f: None,
                           avisar_a_primeira=lambda: None)
    monkeypatch.setattr(principal, "InstanciaUnica", lambda: inst)
    monkeypatch.setattr(principal, "escolher_porta", lambda: (8779, None))
    monkeypatch.setattr(principal, "montar", lambda porta: (srv, Tokens()))
    monkeypatch.setattr(principal, "Casca", lambda: SimpleNamespace(abrir=lambda url: None))
    monkeypatch.setattr(principal.logs, "configurar", lambda pasta: None)
    monkeypatch.setattr(principal.config, "IMPORTAR_REPLAY_AO_ABRIR", False)
    assert principal.main([]) == 0
    assert isinstance(ligados[0], af.Fluxo) and set(ligados[0].caminhos) == set(donos.PODE_SER_DO_APP)
    assert RegistroAcoes().dono(TIPO) == donos.CLASSICO


def test_conta_que_falhou_depois_do_clique_nao_entra_no_ja_aplicado(mundo):
    Motor.roteiro = pagina_de_outro_jogador
    with pytest.raises(ErroDeRota):
        executa("1")
    assert punicoes_aplicadas.consultar(REPORT) == {}


@pytest.mark.parametrize("arquivo", ["voltar_punir_ao_classico.bat", "Voltar ao Classico (emergencia).bat"])
def test_o_unico_atalho_e_a_volta_de_emergencia(arquivo):
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(raiz, arquivo), encoding="ascii") as f:
        assert "--chave todos classico" in f.read()
    assert [n for n in os.listdir(raiz) if n.startswith(("ligar_", "Chave "))] == []
    with open(os.path.join(raiz, "build_unico.bat"), encoding="utf-8") as f:
        texto = f.read()
    assert "voltar_punir_ao_classico.bat" in texto and "ligar_punir" not in texto


@pytest.mark.parametrize("situacao", ["sem_arquivo", "invalida"])
def test_r1_exe_sem_a_pasta_do_classico_nao_liga_nem_troca_a_chave_mas_volta(mundo, tmp_path, monkeypatch, situacao):
    RegistroAcoes().definir_dono(TIPO, donos.CLASSICO)
    exe = SimpleNamespace(frozen=True, executable=str(tmp_path / "ToxiUnico.exe"))
    monkeypatch.setattr(principal.sys, "frozen", True, raising=False)
    monkeypatch.setattr(principal.sys, "executable", exe.executable)
    monkeypatch.setattr(principal, "apontar_dados_do_classico", lambda pasta: situacao)
    monkeypatch.setattr(principal.config, "pasta_dados", lambda: str(tmp_path))
    assert principal.main(["--toxi-punir", "app"]) == 1
    assert RegistroAcoes().dono(TIPO) == donos.CLASSICO
    assert "NAO TROQUEI" in (tmp_path / "logs" / "dono_toxi_punir.txt").read_text(encoding="ascii")
    RegistroAcoes().definir_dono(TIPO, donos.NOVO)                 # chave virada antes (a pasta sumiu depois)
    srv = SimpleNamespace(fluxo=None)
    principal.ligar_acoes(srv, Tokens(), situacao)
    assert srv.fluxo is None                                       # servidor sem fluxo responde 501
    assert principal.main(["--toxi-punir", "classico"]) == 0 and RegistroAcoes().dono(TIPO) == donos.CLASSICO


@pytest.mark.parametrize("situacao,liga", [("ok", True), ("sem_arquivo", False), ("invalida", False)])
def test_r1_abrir_o_exe_so_liga_a_acao_com_a_pasta_do_classico(pc_do_classico, tmp_path, monkeypatch, situacao, liga):
    vistos = []
    srv = SimpleNamespace(iniciar=lambda: vistos.append(srv.fluxo), parar=lambda: None, url_abertura=lambda c: "", fluxo=None)
    inst = SimpleNamespace(adquirir=lambda: True, liberar=lambda: None, ouvir_reaberturas=lambda f: None,
                           avisar_a_primeira=lambda: None)
    monkeypatch.setattr(principal.sys, "frozen", True, raising=False)
    monkeypatch.setattr(principal, "apontar_dados_do_classico", lambda pasta: situacao)
    monkeypatch.setattr(principal, "InstanciaUnica", lambda: inst)
    monkeypatch.setattr(principal, "escolher_porta", lambda: (8779, None))
    monkeypatch.setattr(principal, "montar", lambda porta: (srv, Tokens()))
    monkeypatch.setattr(principal, "Casca", lambda: SimpleNamespace(abrir=lambda url: None))
    monkeypatch.setattr(principal.logs, "configurar", lambda pasta: None)
    monkeypatch.setattr(principal.config, "IMPORTAR_REPLAY_AO_ABRIR", False)
    assert principal.main([]) == 0
    assert (vistos[0] is not None) is liga


# ------------------------------------------------------------------ motivo do banimento
def _preparar(decisao, motivo, **fora):
    c = {"tipo": TIPO, "caso": CASO, "decisao": decisao, "letras": ["A", "B"],
         "dados": {**DADOS, "motivo_ban": motivo, **fora}}
    return cn.montar_fluxo(Tokens()).preparar(c)


@pytest.mark.parametrize("decisao,motivo,codigo", [
    ("ban", "", "motivo_ban_obrigatorio"), ({"A": "1", "B": "ban"}, "", "motivo_ban_obrigatorio"),
    ("ban", "Outro motivo", "motivo_ban_invalido"), ("ban", "comportamento tóxico", "motivo_ban_invalido"),
    ("1", core.MOTIVO_TOXICIDADE_BAN, "motivo_ban_sem_ban"),
    ("invalido", core.MOTIVO_TOXICIDADE_BAN, "motivo_ban_sem_ban"),
])
def test_motivo_do_ban_e_exigido_e_fechado(mundo, decisao, motivo, codigo):
    with pytest.raises(ErroDeRota) as e:
        _preparar(decisao, motivo)
    assert (e.value.status, e.value.codigo) == (400, codigo) and mundo.cliques == []


def test_sem_a_chave_do_motivo_o_pedido_e_recusado(mundo):
    c = corpo("1")
    del c["dados"]["motivo_ban"]
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(c)
    assert e.value.codigo == "dados_invalidos"


@pytest.mark.parametrize("motivo", [v for v, _ in core.MOTIVOS_BAN])
def test_o_motor_recebe_o_motivo_escolhido(mundo, motivo):
    assert executa({"A": "2", "B": "ban"}, dados={**DADOS, "motivo_ban": motivo})["executada"] is True
    punicao = next(c for c in mundo.motor.criados if c["modo"] == core.MODO_TOXICIDADE)
    assert punicao["motivo_ban"] == motivo


def test_o_motivo_aparece_no_resumo_e_trocar_entre_os_passos_e_outro_pedido(mundo):
    tokens = Tokens()
    f = cn.montar_fluxo(tokens)
    c = corpo("ban")
    r = f.preparar(c)
    assert r["resumo"]["dados"]["motivo_ban"] == core.MOTIVO_TOXICIDADE_BAN
    ident = tokens.validar(r["token"], "acao")[1]["pedido"]
    outro = {**c, "dados": {**c["dados"], "motivo_ban": core.MOTIVO_SMURF}}
    with pytest.raises(ErroDeRota) as e:
        f.confirmar({**outro, "confirmacao": af.TEXTO_CONFIRMACAO}, ident)
    assert e.value.codigo == "pedido_diferente" and mundo.cliques == []


TODOS = sorted(donos.PODE_SER_DO_APP)


def test_pc_sem_configurar_nada_o_dono_de_tudo_que_o_app_faz_e_o_app():
    registro = RegistroAcoes()
    assert [t for t in donos.DONOS if registro.dono(t) == donos.NOVO] == [t for t in donos.DONOS if t in TODOS]
    assert registro.dono("toxi.devolver_rp") == donos.CLASSICO


def test_emergencia_volta_tudo_ao_classico_e_pode_ser_desfeita(tmp_path):
    assert principal.main(["--chave", "todos", "classico"]) == 0
    registro = RegistroAcoes()
    assert {registro.dono(t) for t in TODOS} == {donos.CLASSICO}
    classico.Trava(REPORT, ["111"]).reservar().encerrar(())
    assert principal.main(["--chave", "todos", "app"]) == 0
    assert {registro.dono(t) for t in TODOS} == {donos.NOVO}
    with pytest.raises(classico.Recusado, match="Use o app novo"):
        classico.Trava(REPORT, ["111"]).reservar()


@pytest.mark.parametrize("tipo", TODOS)
def test_chave_muda_so_o_tipo_pedido(tipo):
    assert principal.main(["--chave", tipo, "classico"]) == 0
    registro = RegistroAcoes()
    assert [t for t in TODOS if registro.dono(t) == donos.CLASSICO] == [tipo]


@pytest.mark.parametrize("para", ["app", "classico"])
def test_chave_nao_troca_com_acao_pendente(monkeypatch, para):
    antes = RegistroAcoes().dono("garga.punir")
    monkeypatch.setattr(RegistroAcoes, "tem_pendente", lambda self, tipo, com_incertas=True: True)
    assert principal.main(["--chave", "garga.punir", para]) == 1 and RegistroAcoes().dono("garga.punir") == antes


def test_incerta_barra_a_ida_para_o_app_mas_nao_a_volta():
    registro = RegistroAcoes()
    registro.definir_dono(TIPO, donos.CLASSICO)
    classico.Trava(REPORT, ["111"]).reservar().incerta("111")
    assert registro.tem_pendente(TIPO) and not registro.tem_pendente(TIPO, com_incertas=False)
    assert principal.main(["--chave", TIPO, "app"]) == 1 and registro.dono(TIPO) == donos.CLASSICO
    registro.definir_dono(TIPO, donos.NOVO)
    assert principal.main(["--chave", TIPO, "classico"]) == 0 and registro.dono(TIPO) == donos.CLASSICO


def test_tem_pendente_ve_a_reserva_aberta_e_so_a_do_tipo():
    RegistroAcoes().definir_dono(TIPO, donos.CLASSICO)
    classico.Trava(REPORT, ["111"]).reservar()
    assert RegistroAcoes().tem_pendente(TIPO) and not RegistroAcoes().tem_pendente("garga.punir")


@pytest.mark.parametrize("tipo, para", [("inventado", "app"),
                                        ("garga.punir", "novo")])
def test_chave_recusa_tipo_fora_da_lista_e_destino_invalido(tipo, para):
    antes = RegistroAcoes().dono(tipo)
    assert principal.main(["--chave", tipo, para]) == 1
    assert RegistroAcoes().dono(tipo) == antes


def test_chave_nao_vira_para_o_app_com_as_acoes_desligadas(monkeypatch):
    RegistroAcoes().definir_dono("garga.punir", donos.CLASSICO)
    monkeypatch.setattr(principal.config, "ACOES_REAIS_LIGADAS", False)
    assert principal.main(["--chave", "garga.punir", "app"]) == 1
    assert RegistroAcoes().dono("garga.punir") == donos.CLASSICO


def test_pc_novo_sem_configurar_nada_o_app_pune_e_o_classico_recusa(mundo, tmp_path):
    from toxigarga_core.acoes.registro import caminho_padrao
    os.remove(caminho_padrao())                          # PC novo: a fixture tinha gravado o dono, apaga o banco
    assert not os.path.exists(caminho_padrao())
    with pytest.raises(classico.Recusado, match="Use o app novo"):
        classico.Trava(REPORT, ["111"]).reservar()
    assert executa("1")["executada"] is True and mundo.cliques                                   # motor falso
    with pytest.raises(classico.Recusado, match="Use o app novo"):
        classico.Trava(REPORT, ["111"]).reservar()


# ------------------------------------------------------------------ report aprovado (decisão 19)
def _salvo(monkeypatch, grupo, jogadores=({"id": "111", "nick": "Ana"}, {"id": "222", "nick": "Bia"})):
    itens = [{"id": REPORT, "grupo": grupo, "registro": {"reportante": DENUNCIANTE, "jogadores": list(jogadores)}}]
    monkeypatch.setitem(api._fontes, "itens", lambda: itens)


def test_report_aprovado_e_punido_com_as_mesmas_conferencias(mundo, monkeypatch):
    _salvo(monkeypatch, "aprovados")
    assert executa({"A": "2", "B": "ban"})["executada"] is True
    assert mundo.cliques == ["111", "222", "report"]


@pytest.mark.parametrize("troca", [{"numero": "999"}, {"jogadores": [("111", "Ana"), ("333", "Bia")]},
                                   {"jogadores": [("222", "Bia"), ("111", "Ana")]}])
def test_report_aprovado_com_pagina_diferente_bloqueia(mundo, monkeypatch, troca):
    _salvo(monkeypatch, "aprovados")
    mundo.pagina.update(troca)
    r = cn.montar_fluxo(Tokens()).preparar(corpo({"A": "2", "B": "ban"}))
    assert r.get("bloqueado") is True and "token" not in r and mundo.cliques == []


@pytest.mark.parametrize("grupo", ["invalidos", "hack", "smurf", "erro"])
def test_report_que_a_limpeza_encerrou_nao_e_punido(mundo, monkeypatch, grupo):
    _salvo(monkeypatch, grupo)
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert (e.value.status, e.value.codigo) == (404, "caso_nao_encontrado") and mundo.cliques == []


def test_aprovado_sem_jogadores_salvos_nao_e_punido(mundo, monkeypatch):
    _salvo(monkeypatch, "aprovados", jogadores=())
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert e.value.codigo == "caso_nao_consegui_ler" and mundo.cliques == []


# ------------------------------------------------------------------ resolver incerta pelo app (ligado)
def test_o_app_resolve_uma_incerta_em_dois_passos(mundo):
    registro = RegistroAcoes()
    reserva = registro.reservar(TIPO, REPORT, ["111"], espaco="gc")
    registro.marcar_incerta(reserva)
    tokens = Tokens()
    servidor = SimpleNamespace(fluxo=None)
    principal.ligar_acoes(servidor, tokens)
    pedido = {"tipo": af.RESOLVER, "id": reserva.id, "decisao": "nao_aplicada"}
    saida = servidor.fluxo.preparar(pedido)
    assert registro.estado_de(TIPO, REPORT, ["111"]) == "incerto"          # preparar não muda nada
    ident = tokens.validar(saida["token"], "acao", consumir=True)[1]["pedido"]
    r = servidor.fluxo.confirmar({**pedido, "confirmacao": af.TEXTO_CONFIRMACAO}, ident)
    assert r == {"executada": True, "estado": "falhou"} and mundo.cliques == []


# ------------------------------------------------------------------ por jogador (a Análise do antigo)
def test_cada_jogador_leva_o_seu_motivo_prova_e_descricao(mundo):
    por_letra = {"A": {"motivo_id": "4", "prova": "https://p.exemplo.test/a", "descricao": "antijogo"},
                 "B": {"motivo_id": "5", "prova": "https://p.exemplo.test/b", "descricao": "xingou"}}
    dados = {**DADOS, "por_letra": json.dumps(por_letra)}
    r = executa({"A": "1", "B": "2"}, dados=dados)
    assert r["estado"] == "feito"
    vistos = [(c["smurfs_ids"], c["toxicidade"]["motivo_id"], c["prova"], c["toxicidade"]["descricao"])
              for c in mundo.motor.criados if c["modo"] == core.MODO_TOXICIDADE]
    assert vistos == [(["111"], "4", "https://p.exemplo.test/a", "antijogo"), (["222"], "5", "https://p.exemplo.test/b", "xingou")]


@pytest.mark.parametrize("por_letra", ["x", "[1]", '{"C": {}}', '{"A": {"conta": "9"}}', '{"A": {"motivo_id": "999"}}',
                                       '{"A": {"prova": "javascript:1"}}', '{"A": {"alerta": "nao_existe"}}'])
def test_por_jogador_estranho_e_recusado_antes_de_ler(mundo, por_letra):
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo({"A": "1"}, ("A",), {**DADOS, "por_letra": por_letra}))
    qual = ("motivo_invalido" if "999" in por_letra else "prova_invalida" if "javascript" in por_letra
            else "alerta_invalido" if "nao_existe" in por_letra else "dados_invalidos")
    assert e.value.codigo == qual and mundo.cliques == []


def test_quatro_textos_longos_somam_mais_de_2000_e_passam(mundo):
    v = {"motivo_id": "4", "prova": "https://p.exemplo.test/" + "a" * 600, "descricao": "b" * 900}
    r = cn.montar_fluxo(Tokens()).preparar(corpo({"A": "1", "B": "1"}, ("A", "B"),
                                                 {**DADOS, "por_letra": json.dumps({"A": v, "B": v})}))
    assert r["token"]


def test_com_a_limpeza_ou_o_analisar_rodando_nao_prepara(mundo, monkeypatch):
    from app_unico.secoes.limpar_toxi import api as limpeza
    monkeypatch.setitem(limpeza._estado, "job", SimpleNamespace(rodando=lambda: True))
    with pytest.raises(ErroDeRota) as e:
        cn.montar_fluxo(Tokens()).preparar(corpo("1"))
    assert e.value.codigo == "outra_acao_em_andamento" and mundo.cliques == []


def test_pagina_do_report_so_com_o_id_vale_pelo_id(mundo):
    """10/12: a página do report passou a mostrar "Jogador: ID" sem o nick. O ID prova quem é; nick diferente continua bloqueando."""
    mundo.pagina.update(jogadores=[("111", ""), ("222", "")])
    assert cn.montar(CASO, "1", ("A", "B")).divergente is False
    mundo.pagina.update(jogadores=[("333", ""), ("222", "")])
    assert cn.montar(CASO, "1", ("A", "B")).divergente is True
    assert cn._RE_JOGADOR.findall("Jogadores reportadosJogador: 227311  PERFIL  ADMIN\n") == [("227311", "")]


def test_resumo_so_tem_os_campos_que_a_tela_aceita(mundo):
    """A tela (acaoReal.ts, `exato`) recusa campo a mais com "Erro de leitura": o resumo não pode crescer."""
    pedido = cn.montar(CASO, "2", ("A",))
    assert set(pedido.resumo) == {"numero", "numero_na_pagina", "letras"}
