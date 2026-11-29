"""Aplicação real das punições da Análise: tradução do payload para o motor do Garga e fluxo do diálogo.
Motor falso: nunca abre navegador nem toca na plataforma."""
from tests.toxi.painel_util import concluir_todos
import queue
import threading
from types import SimpleNamespace

import flet as ft
import pytest

from modulos.garga import core
from modulos.toxi import aplicar_punicoes as ap, visoes
from toxigarga_core.acoes import classico
from modulos.toxi.toxi_flet import BotWorker  # noqa: F401  (garante o import do módulo da tela)
from tests.toxi.test_analisar_ui import DADOS, _achar, _esperar
from tests.toxi.test_nome_obrigatorio import PaginaFalsa, WorkerFalso


def _payload(**k):
    base = {"report_id": 10, "partida": "28066362", "motivo": "ANTIJOGO", "prova": "https://youtu.be/x",
            "descricao": "xingou", "motivo_id": "4", "reportante_id": "1412514", "aplicavel": True,
            "jogadores": [{"id": "111", "acao": 3}, {"id": "222", "acao": "ban"}, {"id": "333", "acao": "nada"},
                          {"id": "444", "acao": "alerta"}]}
    base.update(k)
    return base


def test_cartao_e_ban_vao_para_a_punicao_o_alerta_tem_etapa_propria_e_nada_fica_de_fora():
    assert ap.jogadores_aplicaveis(_payload()) == [("111", "3"), ("222", "ban")]
    assert ap.jogadores_alerta(_payload()) == ["444"]
    assert ap.alvos_da_aplicacao(_payload()) == [("111", "3"), ("222", "ban"), ("444", "alerta")]
    assert ap.ignorados(_payload()) == [("333", "Nada")]


def test_config_vira_toxicidade_do_garga_com_nivel_por_jogador():
    cfg = ap.montar_config(_payload(), admin_id="9")
    assert cfg["modo"] == core.MODO_TOXICIDADE and cfg["smurfs_ids"] == ["111", "222"]
    assert cfg["nivel_por_alvo"] == {"111": "3", "222": core.NIVEL_BAN} and cfg["prova"] == "https://youtu.be/x"
    assert cfg["toxicidade"]["motivo_id"] == "4" and cfg["toxicidade"]["partida_id"] == "28066362"
    assert cfg["toxicidade"]["reportante_id"] == "1412514" and cfg["admin_id"] == "9"
    # o motor monta o plano real: cartão para um, ban para o outro
    plano = core.GargaEnforcer(fila_eventos=None, evento_login=None, **cfg)._montar_plano()
    assert [(a, ac[0]["tipo"]) for a, ac, _ in plano] == [("111", "punicao"), ("222", "ban")]
    assert plano[0][1][0]["nivel"] == "3" and plano[0][1][0]["reason"] == "4" and plano[0][1][0]["partida"] == "28066362"
    assert plano[0][1][0]["nota"].startswith("https://youtu.be/x - xingou")


@pytest.mark.parametrize("mudar,msg", [
    ({"prova": ""}, "prova"),
    ({"motivo_id": ""}, "motivo"),
    ({"jogadores": [{"id": "1", "acao": "nada"}, {"id": "2", "acao": "alerta"}]}, "nenhum jogador"),   # alerta não é punição
    ({"jogadores": [{"id": "1", "acao": 2}, {"id": "1", "acao": 3}]}, "repetido"),
])
def test_config_invalida_e_barrada_antes_de_abrir_qualquer_coisa(mudar, msg):
    with pytest.raises(ap.ErroAplicacao) as e:
        ap.montar_config(_payload(**mudar))
    assert msg in str(e.value).lower()


def test_ban_nao_exige_motivo():
    cfg = ap.montar_config(_payload(motivo_id="", jogadores=[{"id": "222", "acao": "ban"}]))
    assert cfg["nivel_por_alvo"] == {"222": core.NIVEL_BAN}


def test_executar_repassa_os_eventos_do_motor_e_nao_roda_se_invalido():
    class MotorFalso(threading.Thread):
        criados = []

        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila, self.cfg = fila_eventos, cfg
            MotorFalso.criados.append(self)

        def run(self):
            for jid in self.cfg["smurfs_ids"]:
                self.fila.put(("alvo", jid, "concluido", "Feito"))
            self.fila.put(("fim_ban", 1, 0, "Vários", []))

    vistos, pronto = [], threading.Event()
    sem_alerta = _payload(jogadores=[{"id": "111", "acao": 3}, {"id": "222", "acao": "ban"}, {"id": "333", "acao": "nada"}])
    ap.executar(sem_alerta, lambda ev: (vistos.append(ev), ev[0] == "fim_ban" and pronto.set()), enforcer_cls=MotorFalso)
    assert pronto.wait(3) and [e[0] for e in vistos] == ["alvo", "alvo", "fim_ban"]
    with pytest.raises(ap.ErroAplicacao):
        ap.executar(_payload(prova=""), lambda ev: None, enforcer_cls=MotorFalso)
    assert len(MotorFalso.criados) == 1   # a inválida nem chegou a criar o motor


# ---- alerta (ferramenta de alertas do Garga) ----
def test_motivo_antijogo_escolhe_a_mensagem_de_antijogo():
    assert ap.alerta_do_motivo("4")["chave"] == "toxicidade_antijogo"
    assert ap.alerta_do_motivo("22")["chave"] == "toxicidade_antijogo"
    assert ap.alerta_do_motivo("27")["chave"] == "avatar_nick"
    assert ap.alerta_do_motivo("5")["chave"] == "padrao"      # sem mensagem própria: alerta padrão
    assert ap.alerta_do_motivo("")["chave"] == "padrao"


def test_config_de_alerta_vira_modo_alerta_do_garga_e_o_motor_monta_o_envio():
    cfg, = ap.montar_configs_alerta(_payload(jogadores=[{"id": "444", "acao": "alerta"}]), admin_id="9", invisivel=True)
    assert cfg["modo"] == core.MODO_ALERTA and cfg["smurfs_ids"] == ["444"] and cfg["prova"] == ""
    assert cfg["toxicidade"]["nome"] == "Toxicidade por antijogo" and cfg["toxicidade"]["obs"] == "Alerta antijogo"
    assert cfg["contexto"]["origem"] == "analise" and cfg["invisivel"] is True
    plano = core.GargaEnforcer(fila_eventos=None, evento_login=None, **cfg)._montar_plano()
    assert [(a, ac[0]["tipo"]) for a, ac, _ in plano] == [("444", "mensagem")]
    assert plano[0][1][0]["assunto"].startswith("Alerta")


def test_alerta_nao_exige_motivo_nem_link_de_prova():
    p = _payload(prova="", motivo_id="", jogadores=[{"id": "444", "acao": "alerta", "alerta": "chat_partida"}])
    etapas = ap.montar_configs(p)
    assert len(etapas) == 1 and etapas[0]["toxicidade"]["nome"] == "Uso indevido do chat da partida"
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_configs_alerta(_payload(jogadores=[{"id": "1", "acao": 2}]))      # sem jogador de alerta


def test_cada_jogador_usa_o_tipo_de_alerta_escolhido_no_cartao():
    p = _payload(jogadores=[{"id": "1", "acao": "alerta", "alerta": "toxicidade_antijogo"},
                            {"id": "2", "acao": "alerta", "alerta": "chat_partida"},
                            {"id": "3", "acao": "alerta", "alerta": "toxicidade_antijogo"},
                            {"id": "4", "acao": "alerta"}])        # sem tipo: o motivo (Antijogo) sugere
    por = ap.alertas_por_jogador(p)
    assert {j: a["chave"] for j, a in por.items()} == {"1": "toxicidade_antijogo", "2": "chat_partida",
                                                       "3": "toxicidade_antijogo", "4": "toxicidade_antijogo"}
    cfgs = ap.montar_configs_alerta(p)          # uma etapa por tipo; quem tem o mesmo tipo vai junto
    assert [(c["toxicidade"]["nome"], c["smurfs_ids"]) for c in cfgs] == [
        ("Toxicidade por antijogo", ["1", "3", "4"]), ("Uso indevido do chat da partida", ["2"])]
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_configs_alerta(_payload(jogadores=[{"id": "1", "acao": "alerta", "alerta": "inventado"}]))


def test_alerta_so_aparece_no_cartao_em_alerta_e_o_motivo_sugere_o_tipo(toxi):
    p = toxi.paineis[10]
    j1, j2 = p.jogadores
    assert not j1["dd_alerta"].visible and not j2["dd_alerta"].visible
    p.definir_acao(j1["id"], "alerta")
    assert j1["dd_alerta"].visible and not j2["dd_alerta"].visible
    assert [o.key for o in j1["dd_alerta"].options][:1] == ["denuncia_ok"]          # a mesma lista do Garga
    j1["dd_motivo"].value = "4"
    j1["dd_motivo"].on_change(None)
    assert j1["dd_alerta"].value == "toxicidade_antijogo"                           # Antijogo sugere antijogo
    j1["dd_alerta"].value = "chat_partida"                                          # escolha manual
    j1["dd_alerta"].on_change(None)
    j1["dd_motivo"].value = "4"
    j1["dd_motivo"].on_change(None)
    assert j1["dd_alerta"].value == "chat_partida"                                  # o motivo não sobrescreve
    p.definir_acao(j1["id"], "nada")
    assert not j1["dd_alerta"].visible


def test_so_alerta_esconde_motivo_e_link_e_o_payload_leva_o_tipo(toxi):
    p = toxi.paineis[10]
    j1, j2 = p.jogadores
    p.definir_acao(j1["id"], "alerta")
    p.definir_acao(j2["id"], "nada")
    assert not j1["linha_prova"].visible and not j1["tf_desc"].visible              # alerta não pede link nem descrição
    assert p.concluir_jogador(j1["id"]) and p.concluir_jogador(j2["id"]) and not p.btn_final.disabled
    pay = p.payload()
    assert [j.get("alerta") for j in pay["jogadores"]] == [j1["dd_alerta"].value, None]
    p.definir_acao(j2["id"], "2")                       # entrou um cartão: motivo, link e descrição voltam
    assert j2["linha_prova"].visible and j2["tf_desc"].visible and j2["dd_motivo"].visible
    j2["dd_motivo"].value = "5"
    j2["tf_desc"].value = " "
    assert p.concluir_jogador(j2["id"]) and not p.btn_final.disabled   # o report trouxe um link: vale quando o campo fica vazio


def test_alerta_sem_tipo_escolhido_nao_libera_o_concluir(toxi):
    p = toxi.paineis[10]
    j1, j2 = p.jogadores
    p.definir_acao(j1["id"], "alerta")
    p.definir_acao(j2["id"], "nada")
    j1["dd_alerta"].value = None
    assert not p.concluir_jogador(j1["id"]) and "tipo de alerta" in j1["aviso"].value and p.btn_final.disabled


def test_punicao_e_alerta_no_mesmo_report_rodam_em_duas_etapas_nesta_ordem():
    etapas = ap.montar_configs(_payload())
    assert [e["modo"] for e in etapas] == [core.MODO_TOXICIDADE, core.MODO_ALERTA]
    assert etapas[0]["smurfs_ids"] == ["111", "222"] and etapas[1]["smurfs_ids"] == ["444"]
    # com cartão no meio, o link da prova continua obrigatório
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_configs(_payload(prova=""))


def test_executar_com_punicao_e_alerta_so_avisa_o_fim_na_ultima_etapa():
    class Motor(threading.Thread):
        modos = []

        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila, self.cfg = fila_eventos, cfg
            Motor.modos.append(cfg["modo"])

        def run(self):
            for jid in self.cfg["smurfs_ids"]:
                self.fila.put(("alvo", jid, "concluido", "Feito"))
            self.fila.put(("fim_ban", 1, 0, "Vários", []))

    vistos, pronto = [], threading.Event()
    ap.executar(_payload(), lambda ev: (vistos.append(ev), ev[0] == "fim_ban" and pronto.set()), enforcer_cls=Motor)
    assert pronto.wait(5)
    assert Motor.modos == [core.MODO_TOXICIDADE, core.MODO_ALERTA]
    assert [e[0] for e in vistos] == ["alvo", "alvo", "alvo", "fim_ban"]     # um único fim, depois do alerta
    assert [e[1] for e in vistos if e[0] == "alvo"] == ["111", "222", "444"]


def test_erro_na_punicao_nao_dispara_o_alerta():
    class Motor(threading.Thread):
        modos = []

        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila, self.cfg = fila_eventos, cfg
            Motor.modos.append(cfg["modo"])

        def run(self):
            self.fila.put(("erro", "navegador fechado"))

    vistos, pronto = [], threading.Event()
    ap.executar(_payload(), lambda ev: (vistos.append(ev), pronto.set()), enforcer_cls=Motor)
    assert pronto.wait(5)
    import time; time.sleep(0.3)
    assert Motor.modos == [core.MODO_TOXICIDADE] and [e[0] for e in vistos] == ["erro"]


# ---- resultado do report (Resultado da análise + Comentário da Staff) e observação interna ----
def test_observacao_interna_da_punicao_leva_so_a_prova_e_a_descricao():
    cfg = ap.montar_config(_payload(descricao="TK no time", prova="https://youtu.be/BKND9ubscgE"))
    plano = core.GargaEnforcer(fila_eventos=None, evento_login=None, **cfg)._montar_plano()
    notas = [ac[0]["nota"] for _, ac, _ in plano]
    assert notas[0] == "https://youtu.be/BKND9ubscgE - TK no time"       # sem "- partida _ reportante"
    # o BAN leva "prova - descrição - URL da partida - URL do perfil do reportante"
    assert notas[1] == ("https://youtu.be/BKND9ubscgE - TK no time - https://gamersclub.com.br/lobby/partida/28066362"
                        " - https://gamersclub.com.br/player/1412514")
    # partida e reportante continuam nos campos próprios do formulário
    assert plano[0][1][0]["partida"] == "28066362" and plano[0][1][0]["reporters"] == "1412514"


def test_garga_manual_continua_com_partida_e_reportante_na_nota():
    e = core.GargaEnforcer(fila_eventos=None, evento_login=None, modo=core.MODO_TOXICIDADE, main_id="", smurfs_ids=["1"],
                           obs_principal="", obs_smurfs="", admin_id="9", nivel_punicao="2", main_inativa=False,
                           invisivel=False, nivel_por_alvo={"1": "2"}, prova="https://youtu.be/x",
                           toxicidade={"motivo_id": "4", "descricao": "TK", "partida_id": "5", "partida_txt": "5",
                                       "reportante_id": "6", "reportante_txt": "6"})
    assert e._nota_toxicidade() == "TK - 5 _ 6"


@pytest.mark.parametrize("acoes,resultado,comentario", [
    ([("1", "ban"), ("2", 2)], "Banido", "Celso - Ban no 1, C2 no 2"),
    ([("1", 2), ("2", 5)], "Cartão 3", "Celso - C5 no 2, C2 no 1"),             # o dropdown da GC vai até o Cartão 3
    ([("1", "alerta"), ("2", "nada")], "Alerta", "Celso - alerta no 1"),          # quem ficou em Nada não entra
])
def test_resultado_e_comentario_do_report(acoes, resultado, comentario):
    p = _payload(nome="Celso", jogadores=[{"id": i, "acao": a} for i, a in acoes])
    assert ap.resultado_do_report(p) == (resultado, comentario)


def test_sem_punicao_nem_alerta_ou_sem_nome_nao_ha_o_que_gravar():
    assert ap.resultado_do_report(_payload(nome="Celso", jogadores=[{"id": "1", "acao": "nada"}])) is None
    assert ap.resultado_do_report(_payload(jogadores=[{"id": "1", "acao": 2}])) is None      # sem nome do admin


def test_resultado_do_report_vai_junto_da_ultima_etapa_sem_reabrir_o_navegador():
    etapas = ap.montar_configs(_payload(nome="Celso", url_report="https://cx.gamersclub.com.br/admin/toxicidade/analisar/10"))
    assert [e["modo"] for e in etapas] == [core.MODO_TOXICIDADE, core.MODO_ALERTA]      # não há etapa extra
    assert "resultado_final" not in etapas[0]
    final = etapas[-1]["resultado_final"]
    assert final["report_id"] == "10" and final["url"].endswith("/analisar/10")
    assert final["resultado"] == "Banido" and final["comentario"] == "Celso - Ban no 222, C3 no 111, alerta no 444"
    motor = core.GargaEnforcer(fila_eventos=None, evento_login=None, **etapas[-1])
    assert [a for a, _, _ in motor._montar_plano()] == ["444"]                             # o plano de alerta segue igual
    passo = motor._passo_resultado_final()
    assert passo[0][0] == "10" and passo[0][1][0]["tipo"] == "resultado_report" and passo[0][2] is core.INFO_RESULTADO
    assert core.GargaEnforcer(fila_eventos=None, evento_login=None, **etapas[0])._passo_resultado_final() == []


def test_motor_nao_grava_o_resultado_se_um_passo_anterior_falhou():
    eventos = queue.Queue()
    cfg = dict(ap.montar_configs(_payload())[0], resultado_final={
        "report_id": "10", "url": "https://cx.gamersclub.com.br/admin/toxicidade/analisar/10", "resultado": "Banido",
        "comentario": "Celso - Ban no 1"})
    motor = core.GargaEnforcer(fila_eventos=eventos, evento_login=None, **cfg)
    motor._falhas = 1
    motor._com_sessao = lambda *a, **k: pytest.fail("não deveria tentar gravar o resultado")
    motor._executar_plano(None, motor._passo_resultado_final())
    assert eventos.get_nowait() == ("alvo", "10", "ignorado", "não gravado: houve falha antes")


@pytest.mark.parametrize("url", ["http://cx.gamersclub.com.br/admin/toxicidade/analisar/10",
                                 "https://exemplo.invalid/admin/toxicidade/analisar/10",
                                 "https://cx.gamersclub.com.br/admin/toxicidade/analisar/99"])
def test_endereco_do_report_invalido_e_barrado(url):
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_configs(_payload(nome="Celso", url_report=url))


def test_escolher_opcao_do_dropdown_nunca_chuta():
    opcoes = ["Selecione", "Inválido", "Insuficiente", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Banido"]
    assert core.escolher_opcao_resultado(opcoes, "Cartão 2") == "Cartão 2"
    assert core.escolher_opcao_resultado(opcoes, "cartao 3") == "Cartão 3"       # sem acento nem caixa
    assert core.escolher_opcao_resultado(["Banido (perm.)"], "Banido") == "Banido (perm.)"
    assert core.escolher_opcao_resultado(opcoes, "Cartão 5") is None              # não existe: nada é salvo
    assert core.escolher_opcao_resultado(["Cartão 1", "Cartão 10"], "Cartão") is None   # ambíguo: não escolhe


class _Motor(threading.Thread):
    modos, falhar = [], False

    def __init__(self, fila_eventos, evento_login, **cfg):
        super().__init__(daemon=True)
        self.fila, self.cfg = fila_eventos, cfg
        _Motor.modos.append(cfg["modo"])

    def run(self):
        for jid in self.cfg["smurfs_ids"] or [self.cfg["toxicidade"]["report_id"]]:
            falhou = _Motor.falhar and self.cfg["modo"] == core.MODO_TOXICIDADE
            self.fila.put(("alvo", jid, "falhou" if falhou else "concluido", "x"))
        if self.cfg.get("resultado_final"):      # o motor real grava o resultado como último passo da última etapa
            self.fila.put(("alvo", self.cfg["resultado_final"]["report_id"], "concluido", "x"))
        self.fila.put(("fim_ban", 1, 0, "Vários", []))


def _rodar(payload):
    import time
    _Motor.modos, vistos, pronto = [], [], threading.Event()
    ap.executar(payload, lambda ev: (vistos.append(ev), ev[0] in ("fim_ban", "erro") and pronto.set()), enforcer_cls=_Motor)
    assert pronto.wait(5)
    time.sleep(0.2)
    return vistos


def test_ordem_das_etapas_punicao_alerta_e_por_fim_o_resultado_com_um_so_fim():
    _Motor.falhar = False
    vistos = _rodar(_payload(nome="Celso"))
    assert _Motor.modos == [core.MODO_TOXICIDADE, core.MODO_ALERTA]
    assert [e[0] for e in vistos].count("fim_ban") == 1 and vistos[-1][0] == "fim_ban"
    assert [e[1] for e in vistos if e[0] == "alvo"] == ["111", "222", "444", "10"]
    assert vistos[-2] == ("alvo", "10", "concluido", "x")                 # o resultado é o último passo, antes do fim


def test_punicao_que_falhou_nao_deixa_gravar_o_resultado_no_report():
    _Motor.falhar = True
    try:
        vistos = _rodar(_payload(nome="Celso"))
    finally:
        _Motor.falhar = False
    assert ("alvo", "10", "concluido", "x") not in vistos        # o resultado nem foi tentado
    assert ("alvo", "10", "ignorado", "não gravado: houve falha antes") in vistos
    assert vistos[-1][0] == "fim_ban"                            # a tela é avisada do fim e deixa o staff conferir


# ---- punição repetida no mesmo report ----
def test_registro_guarda_o_que_foi_aplicado_e_sobrevive_a_arquivo_ruim(tmp_path, monkeypatch):
    from modulos.toxi import punicoes_aplicadas as pa
    arquivo = tmp_path / "p.json"
    monkeypatch.setattr(pa, "_caminho", lambda: str(arquivo))
    assert pa.consultar(10) == {}
    pa.registrar(10, "111", "C2", quem="Celso")
    assert pa.consultar("10")["111"]["acao"] == "C2" and pa.consultar(10)["111"]["quem"] == "Celso"
    assert pa.consultar(11) == {}
    arquivo.write_text("{ isto não é json", encoding="utf-8")
    assert pa.consultar(10) == {}                       # arquivo ilegível: não trava, começa vazio
    pa.registrar(10, "222", "Ban")                      # e volta a gravar normalmente
    assert list(pa.consultar(10)) == ["222"]


def test_o_que_o_motor_concluiu_fica_registrado_e_o_que_falhou_nao():
    from modulos.toxi import punicoes_aplicadas as pa
    _Motor.falhar = True
    try:
        _rodar(_payload(nome="Celso"))
    finally:
        _Motor.falhar = False
    feitos = pa.consultar(10)
    assert "111" not in feitos and "222" not in feitos      # a punição falhou: nada registrado
    assert feitos["444"]["acao"] == "Alerta"                # o alerta concluiu
    # falhou = dúvida (G3): a repetição só passa depois que o staff conferiu no site
    with pytest.raises(ap.ErroAplicacao, match="sem resultado confirmado"):
        _rodar(_payload(nome="Celso"))
    for pendente in classico.incertas(10):                  # conferido, uma a uma: não foi aplicada
        classico.resolver(10, pendente["id"], False)
    _rodar(_payload(nome="Celso"))
    assert pa.consultar(10)["111"]["acao"] == "C3" and pa.consultar(10)["222"]["acao"] == "Ban"


def test_quem_ja_recebeu_neste_report_nao_e_punido_de_novo_mas_o_resultado_ainda_e_gravado():
    from modulos.toxi import punicoes_aplicadas as pa
    pa.registrar(10, "111", "C2", quem="Celso")
    p = _payload(nome="Celso")
    assert list(ap.repetidos(p)) == ["111"]
    marcado = ap.marcar_ja_aplicados(p)
    assert [j.get("ja_aplicado") for j in marcado["jogadores"]] == [True, None, None, None]
    assert ap.jogadores_aplicaveis(marcado) == [("222", "ban")]                        # o 111 saiu das etapas
    etapas = ap.montar_configs(marcado)
    assert etapas[0]["smurfs_ids"] == ["222"]
    # o resultado/comentário continuam contando o report inteiro
    assert etapas[-1]["resultado_final"]["comentario"] == "Celso - Ban no 222, C3 no 111, alerta no 444"
    # repetir de propósito: ninguém é marcado
    assert ap.jogadores_aplicaveis(ap.marcar_ja_aplicados(p, repetir=True)) == [("111", "3"), ("222", "ban")]


def test_se_todos_ja_receberam_so_o_resultado_do_report_e_gravado():
    from modulos.toxi import punicoes_aplicadas as pa
    for jid, acao in (("111", "C3"), ("222", "Ban"), ("444", "Alerta")):
        pa.registrar(10, jid, acao)
    etapas = ap.montar_configs(ap.marcar_ja_aplicados(_payload(nome="Celso")))
    assert [e["modo"] for e in etapas] == [core.MODO_RESULTADO]
    assert etapas[0]["toxicidade"]["resultado"] == "Banido"
    with pytest.raises(ap.ErroAplicacao):          # sem nome não há resultado a gravar e nada mais a fazer
        ap.montar_configs(ap.marcar_ja_aplicados(_payload()))


def test_log_do_garga_mostra_o_fim_e_aguenta_arquivo_ausente(tmp_path):
    arquivo = tmp_path / "garga_system.log"
    assert core.ultimas_linhas_do_log(5, str(arquivo)) == ""
    arquivo.write_text("\n".join(f"linha {i}" for i in range(1, 11)), encoding="utf-8")
    assert core.ultimas_linhas_do_log(3, str(arquivo)).splitlines() == ["linha 8", "linha 9", "linha 10"]


# ---- diálogo da tela ----
@pytest.fixture
def toxi(monkeypatch):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    pagina = PaginaFalsa()
    t = visoes.construir(pagina)
    t.pagina = pagina
    t.iniciar_triagem(None)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    t.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    p = t.paineis[10]
    p.definir_acao("24467", "2")
    p.definir_acao("235312", "ban")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5")
    return t


def _botao(dlg, texto):
    return next(b for b in dlg.actions if getattr(b, "text", "") == texto)


def _executar_falso(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ap, "executar", lambda payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff="":
                        chamadas.append((payload, ao_evento)))
    return chamadas


def test_concluir_aplica_direto_sem_perguntar(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    assert len(chamadas) == 1 and [j["acao"] for j in chamadas[0][0]["jogadores"]] == [2, "ban"]
    dlg = toxi.pagina.abertos[-1]
    assert not _achar(dlg.content, ft.Checkbox) and dlg.actions == []      # só o andamento: nada para marcar ou confirmar
    assert 10 not in toxi.analisados   # só conta como analisado quando terminar com sucesso


def test_duplo_clique_em_concluir_nao_aplica_duas_vezes(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    toxi.paineis[10].simular(None)
    assert len(chamadas) == 1


def test_erro_ao_iniciar_aparece_na_tela_e_libera_concluir_de_novo(toxi, monkeypatch):
    def falha(*a, **k):
        raise ap.ErroAplicacao("ID de admin inválido")

    monkeypatch.setattr(ap, "executar", falha)
    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    assert "ID de admin inválido" in " ".join(getattr(c, "value", "") or "" for c in _achar(dlg.content, ft.Text))
    assert [b.text for b in dlg.actions] == ["Ver logs", "Fechar"]
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    assert len(chamadas) == 1


def test_sucesso_marca_analisado_e_falha_nao(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    cb = chamadas[-1][1]
    cb(("alvo", "24467", "concluido", "Feito"))
    cb(("alvo", "235312", "falhou", "Erro, ver logs"))
    cb(("fim_ban", 0, 0, "Vários", []))
    assert 10 not in toxi.analisados                      # um falhou: continua pendente para conferência
    assert [b.text for b in dlg.actions] == ["Ver logs", "Fechar"]       # falhou: dá para abrir o log pela tela
    # segunda análise: tudo certo
    toxi.paineis[10].simular(None)
    cb = chamadas[-1][1]
    cb(("alvo", "24467", "concluido", "Feito"))
    cb(("alvo", "235312", "concluido", "Feito"))
    cb(("fim_ban", 2, 0, "Vários", []))
    assert 10 not in toxi.analisados                      # punições feitas, mas o resultado do report ainda não foi salvo
    cb(("alvo", "10", "concluido", "Feito"))
    cb(("fim_ban", 2, 0, "Vários", []))
    assert 10 in toxi.analisados


def test_alerta_conclui_quando_o_alerta_foi_enviado(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    p = toxi.paineis[10]
    p.definir_acao("24467", "alerta")
    p.definir_acao("235312", "alerta")
    concluir_todos(p)                # só alerta: link de prova e descrição não são exigidos
    assert not p.btn_final.disabled
    p.simular(None)
    dlg = toxi.pagina.abertos[-1]
    cb = chamadas[-1][1]
    cb(("alvo", "24467", "concluido", "Feito"))
    cb(("alvo", "235312", "concluido", "Feito"))
    cb(("alvo", "10", "concluido", "Feito"))               # resultado e comentário gravados no report
    textos = " ".join(getattr(c, "value", "") or "" for c in _achar(dlg.content, ft.Text))
    assert "alerta enviado ✅" in textos and "salvos na GC ✅" in textos
    cb(("fim_ban", 0, 0, "Vários", []))
    assert 10 in toxi.analisados


def test_concluir_de_novo_nunca_repete_quem_ja_recebeu(toxi, monkeypatch):
    from modulos.toxi import punicoes_aplicadas as pa
    pa.registrar(10, "24467", "C2", quem="Celso")
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    assert [j.get("ja_aplicado") for j in chamadas[0][0]["jogadores"]] == [True, None]
    textos = " ".join(getattr(c, "value", "") or "" for c in _achar(toxi.pagina.abertos[-1].content, ft.Text))
    assert "24467: já recebeu C2 neste report" in textos and "Não será punido de novo" in textos


def test_todos_ja_receberam_grava_so_o_resultado_que_faltou(toxi, monkeypatch):
    from modulos.toxi import punicoes_aplicadas as pa
    pa.registrar(10, "24467", "C2", quem="Celso")
    pa.registrar(10, "235312", "Ban", quem="Celso")
    chamadas = _executar_falso(monkeypatch)
    toxi.paineis[10].simular(None)
    assert all(j.get("ja_aplicado") for j in chamadas[0][0]["jogadores"])
    cb = chamadas[-1][1]
    cb(("alvo", "10", "concluido", "Feito"))
    cb(("fim_ban", 0, 0, "Vários", []))
    assert 10 in toxi.analisados


def test_todos_em_nada_sem_marcar_o_report_nao_conclui(toxi, monkeypatch):
    monkeypatch.setattr(ap, "executar", lambda *a, **k: pytest.fail("não deveria aplicar"))
    p = toxi.paineis[10]
    p.definir_acao("24467", "nada")
    p.definir_acao("235312", "nada")
    concluir_todos(p)
    p.simular(None)
    assert 10 not in toxi.analisados


def test_invalido_grava_so_o_resultado_e_conclui(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    p = toxi.paineis[10]
    p.definir_acao("24467", "nada")
    p.definir_acao("235312", "nada")
    concluir_todos(p)
    p.seg_resultado._clicou("Insuficiente")
    p.simular(None)
    assert chamadas[-1][0]["resultado_sem_punicao"] == "Insuficiente"
    cb = chamadas[-1][1]
    cb(("alvo", "10", "concluido", "Feito"))
    cb(("fim_ban", 0, 0, "Vários", []))
    assert 10 in toxi.analisados


# ---- nick em tempo real: busca na chegada do report; falha vai para o log ----
class ServicoFalso:
    def __init__(self, resposta=None):
        self.pedidos, self.resposta, self.encerrado = [], resposta, 0

    def pedir_antecedentes(self, jid, entregar):
        self.pedidos_ant = getattr(self, "pedidos_ant", []) + [jid]

    def pedir(self, jid, entregar):
        self.pedidos.append(jid)
        if self.resposta is not None:
            entregar(self.resposta(jid))

    def encerrar(self, esperar=0):
        self.encerrado += 1


def _toxi_com_servico(monkeypatch, servico):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    monkeypatch.setattr(visoes.leitor_nick, "servico", servico)
    t = visoes.construir(PaginaFalsa())
    t.iniciar_triagem(None)
    return t


def test_nick_e_pedido_na_chegada_do_report_sem_clicar_em_nada(monkeypatch):
    servico = ServicoFalso()
    t = _toxi_com_servico(monkeypatch, servico)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS, perfil_reportante="55")))
    assert _esperar(lambda: "55" in servico.pedidos)               # o reportante é pedido já na chegada (sem clique)
    t.fila_eventos.put(("resultado", 10, "Para analisar", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    assert servico.pedidos.count("55") >= 1 and "24467" not in servico.pedidos   # reportados já vinham com nick


def test_falha_na_leitura_do_nick_aparece_no_log_com_o_motivo(monkeypatch):
    servico = ServicoFalso(lambda jid: {"erro": "LeituraIndisponivel", "detalhe": "sessão expirada"})
    t = _toxi_com_servico(monkeypatch, servico)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS, perfil_reportante="55")))
    t.fila_eventos.put(("resultado", 10, "Para analisar", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    assert _esperar(lambda: any("sessão expirada" in getattr(c, "value", "") for c in t.txt_logs.controls))


def test_aplicar_punicao_solta_o_navegador_do_nick_antes(monkeypatch):
    from modulos.toxi import leitor_nick
    soltou = []
    monkeypatch.setattr(leitor_nick.servico, "encerrar", lambda esperar=0: soltou.append(True))

    class Motor(threading.Thread):
        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila = fila_eventos

        def run(self):
            self.fila.put(("fim_ban", 0, 0, "Vários", []))

    ap.executar(_payload(), lambda ev: None, enforcer_cls=Motor)
    assert soltou == [True]


# ---- serviço de nick (navegador falso) ----
class _Pagina:
    pass


def _servico(nicks, ocioso=5.0, falha=None):
    from modulos.toxi.leitor_nick import ServicoNick
    registro = {"abertos": 0, "fechados": 0, "lidos": []}

    def abrir():
        registro["abertos"] += 1
        return type("S", (), {"pagina": _Pagina(), "fechar": lambda self: registro.__setitem__("fechados", registro["fechados"] + 1)})()

    def ler(sessao, jid):
        registro["lidos"].append(jid)
        if falha and falha(jid):
            raise RuntimeError("rede")
        return nicks.get(jid)

    return ServicoNick(abrir=abrir, ler=ler, ocioso=ocioso), registro


def _pedir(servico, jid):
    chegou = {}
    ev = threading.Event()
    servico.pedir(jid, lambda info: (chegou.update(info), ev.set()))
    return chegou, ev


def test_servico_reusa_um_navegador_cacheia_e_so_le_uma_vez():
    s, reg = _servico({"1": "Alfa", "2": "Beta"})
    a, ea = _pedir(s, "1")
    b, eb = _pedir(s, "2")
    assert ea.wait(3) and eb.wait(3)
    assert a == {"nick": "Alfa"} and b == {"nick": "Beta"} and reg["abertos"] == 1   # um navegador para todos
    c, ec = _pedir(s, "1")                                                           # cache: resposta imediata
    assert ec.is_set() and c == {"nick": "Alfa"} and reg["lidos"].count("1") == 1
    s.encerrar()
    assert reg["fechados"] == 1


def test_servico_atende_o_pedido_mais_recente_primeiro():
    import time
    s, reg = _servico({str(i): f"N{i}" for i in range(1, 6)})
    gate = threading.Event()
    original = s._ler

    def lento(sessao, jid):
        if jid == "1":
            gate.wait(2)          # segura o primeiro enquanto os outros entram na fila
        return original(sessao, jid)

    s._ler = lento
    _, e1 = _pedir(s, "1")
    time.sleep(0.2)
    esperas = [_pedir(s, str(i))[1] for i in (2, 3, 4, 5)]
    gate.set()
    assert e1.wait(3) and all(e.wait(3) for e in esperas)
    assert reg["lidos"] == ["1", "5", "4", "3", "2"]     # depois do primeiro, o mais recente passa na frente
    s.encerrar()


def test_servico_falha_nao_entra_no_cache_e_a_proxima_tentativa_funciona():
    estado = {"falhar": True}
    s, reg = _servico({"1": "Alfa"}, falha=lambda jid: estado["falhar"])
    r, e = _pedir(s, "1")
    assert e.wait(3) and r["erro"] == "RuntimeError" and "rede" in r["detalhe"] and s.em_cache("1") is None
    estado["falhar"] = False
    r2, e2 = _pedir(s, "1")
    assert e2.wait(3) and r2 == {"nick": "Alfa"} and reg["abertos"] == 2    # erro de navegador: fechou e reabriu
    s.encerrar()


def test_servico_fecha_o_navegador_sozinho_quando_fica_ocioso():
    import time
    s, reg = _servico({"1": "Alfa"}, ocioso=0.3)
    _, e = _pedir(s, "1")
    assert e.wait(3)
    for _ in range(30):
        if reg["fechados"] == 1:
            break
        time.sleep(0.1)
    assert reg["fechados"] == 1                      # devolveu o lock do Garga
    r, e2 = _pedir(s, "9")                           # um pedido novo reabre sem problema
    assert e2.wait(3) and reg["abertos"] == 2
    s.encerrar()


def test_servico_encerrar_avisa_quem_estava_esperando():
    s, reg = _servico({"1": "Alfa", "2": "Beta"})
    gate = threading.Event()
    original = s._ler
    s._ler = lambda sessao, jid: (gate.wait(2), original(sessao, jid))[1]
    r1, e1 = _pedir(s, "1")
    r2, e2 = _pedir(s, "2")
    threading.Timer(0.2, gate.set).start()
    s.encerrar()
    assert e1.wait(3) and e2.wait(3)
    assert sorted([r1.get("erro", "ok"), r2.get("erro", "ok")]) == ["Encerrado", "ok"]   # um terminou, o que esperava foi avisado
    assert reg["fechados"] == 1


def test_modo_fantasma_das_configuracoes_chega_ao_motor(monkeypatch):
    recebidos = []
    monkeypatch.setattr(ap, "executar", lambda payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff="":
                        recebidos.append(invisivel))
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario",
                        lambda: {"nome": "Celso", "inicial": "Celso", "modo_fantasma": False})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    t = visoes.construir(PaginaFalsa())
    t.iniciar_triagem(None)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    t.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    p = t.paineis[10]
    p.definir_acao("24467", "2")
    p.definir_acao("235312", "ban")
    concluir_todos(p, prova="https://youtu.be/x", motivo="5")
    p.simular(None)
    assert recebidos == [False]


def test_config_leva_o_modo_fantasma_ao_enforcer():
    assert ap.montar_config(_payload(), invisivel=True)["invisivel"] is True
    assert ap.montar_config(_payload())["invisivel"] is False
    assert "--window-position=-32000,-32000" in core._args_navegador(True)   # fantasma = janela fora da tela


def test_navegacao_do_motor_nao_espera_o_load_completo_nem_2_5s_fixos():
    import inspect
    fonte = inspect.getsource(core.GargaEnforcer._ir_para)
    assert 'wait_until="domcontentloaded"' in fonte and "ESPERA_ESTABILIZAR_INICIAL" in fonte
    assert core.ESPERA_ESTABILIZAR_INICIAL < 2500
    # o envio do ban/punição continua com a espera de 2 s depois do clique (não aborta o POST)
    assert "wait_for_timeout(2000)" in inspect.getsource(core.GargaEnforcer._aplicar_ban)
    assert "wait_for_timeout(2000)" in inspect.getsource(core._submeter_punicao)


# --- Aegis: validação de IDs e do link da prova ---
def _payload_ok(**extra):
    base = {"jogadores": [{"id": "123456", "acao": 1}], "prova": "https://exemplo.invalid/p", "motivo_id": "1"}
    base.update(extra)
    return base


def test_id_com_barra_ou_texto_e_recusado():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    for ruim in ("12/../x", "12?x=1", "abc", ""):
        p = _payload_ok(jogadores=[{"id": ruim, "acao": "ban"}])
        with pytest.raises(ap.ErroAplicacao):
            ap.montar_config(p)


def test_prova_so_http_https():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    for ruim in ("javascript:alert(1)", "file:///c:/x", "texto solto", "http://"):
        with pytest.raises(ap.ErroAplicacao):
            ap.montar_config(_payload_ok(prova=ruim, jogadores=[{"id": "123456", "acao": "ban"}]))
    assert ap.montar_config(_payload_ok(jogadores=[{"id": "123456", "acao": "ban"}]))["prova"].startswith("https://")


def test_partida_e_reportante_so_numeros():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_config(_payload_ok(jogadores=[{"id": "123456", "acao": "ban"}], partida="9/../1"))


def test_jogadores_com_motivo_prova_ou_descricao_diferentes_rodam_em_etapas_separadas():
    jogadores = [
        {"id": "111", "acao": 2, "motivo_id": "5", "nova_prova": "https://youtu.be/a", "observacao": "xingou"},
        {"id": "222", "acao": 3, "motivo_id": "2", "nova_prova": "https://youtu.be/b", "observacao": "racismo"},
        {"id": "333", "acao": 1, "motivo_id": "5", "nova_prova": "https://youtu.be/a", "observacao": "xingou"},
        {"id": "444", "acao": "ban", "motivo_id": "", "nova_prova": "https://youtu.be/b", "observacao": "racismo"},
    ]
    etapas = ap.montar_configs(_payload(jogadores=jogadores))
    assert [e["smurfs_ids"] for e in etapas] == [["111", "333"], ["222", "444"]]        # iguais vão juntos; o ban entra com quem tem a mesma prova
    assert [e["prova"] for e in etapas] == ["https://youtu.be/a", "https://youtu.be/b"]
    assert [e["toxicidade"]["motivo_id"] for e in etapas] == ["5", "2"]
    assert [e["toxicidade"]["descricao"] for e in etapas] == ["xingou", "racismo"]
    assert etapas[1]["nivel_por_alvo"] == {"222": "3", "444": "ban"}
    uma = ap.montar_configs(_payload(jogadores=[dict(j, motivo_id="5", nova_prova="https://youtu.be/a", observacao="x") for j in jogadores[:3]]))
    assert len(uma) == 1 and uma[0]["smurfs_ids"] == ["111", "222", "333"]               # tudo igual: uma etapa só, como sempre


def test_prova_aceita_varios_links_separados_por_espaco_ou_quebra():
    links = "https://i.imgur.com/AscCmom.png  https://i.imgur.com/Outra.png\nhttps://drive.google.com/file/d/1rskzgpvfl4nc6pto80k2c371yw0qvs4r/view?usp=drive_link"
    cfg = ap.montar_config(_payload(prova=links))
    assert cfg["prova"] == "https://i.imgur.com/AscCmom.png https://i.imgur.com/Outra.png https://drive.google.com/file/d/1rskzgpvfl4nc6pto80k2c371yw0qvs4r/view?usp=drive_link"


@pytest.mark.parametrize("prova", ["print sem link", "https://i.imgur.com/a.png olha isso", "ftp://x.com/a.png"])
def test_prova_com_texto_ou_link_invalido_continua_recusada(prova):
    with pytest.raises(ap.ErroAplicacao, match="http"):
        ap.montar_config(_payload(prova=prova))


# ---- antijogo: oferece devolver os pontos da partida ----
def _toxi_com_ctx(monkeypatch, motivo, tipo="MAU USO CHAT"):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    destinos = []
    pagina = PaginaFalsa()
    t = visoes.construir(pagina, SimpleNamespace(navegar=destinos.append))
    t.pagina, t.destinos = pagina, destinos
    t.iniciar_triagem(None)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS, id_partida="28066362", tipo_report=tipo)))
    t.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    p = t.paineis[10]
    p.definir_acao("24467", "2")
    p.definir_acao("235312", "ban")
    concluir_todos(p, prova="https://youtu.be/x", motivo=motivo)
    return t


def _aplicar_tudo(t, monkeypatch):
    eventos = {}
    monkeypatch.setattr(ap, "executar", lambda payload, ao_evento, **k: eventos.setdefault("cb", ao_evento))
    t.paineis[10].simular(None)
    dlg = t.pagina.abertos[-1]
    cb = eventos["cb"]
    for jid in ("24467", "235312", "10"):      # os dois jogadores e o resultado gravado no report
        cb(("alvo", jid, "concluido", "Feito"))
    cb(("fim_ban", 0, 0, "Vários", []))
    return dlg


def test_antijogo_oferece_devolver_pontos_e_abre_a_partida_com_os_nomes(monkeypatch):
    t = _toxi_com_ctx(monkeypatch, motivo="4")
    dlg = _aplicar_tudo(t, monkeypatch)
    assert [b.text for b in dlg.actions] == ["Agora não", "Devolver pontos da partida"]
    pedidos = []
    t.rp.abrir_partida = lambda pid, nomes: pedidos.append((pid, nomes))
    _botao(dlg, "Devolver pontos da partida").on_click(None)
    assert t.destinos == ["toxi.rp_partida"]
    assert pedidos and pedidos[0][0] == "28066362" and "24467" in pedidos[0][1]


def test_outro_motivo_nao_oferece_e_fecha_sozinho(monkeypatch):
    t = _toxi_com_ctx(monkeypatch, motivo="5")
    dlg = _aplicar_tudo(t, monkeypatch)
    assert "Devolver pontos da partida" not in [getattr(b, "text", "") for b in dlg.actions]


def test_excecao_no_motor_vira_erro_na_tela_e_nao_prende_o_report():
    """Antes: o motor que estoura ao ser criado matava a thread calada; o diálogo ficava sem botões e o report preso
    em 'aplicando'."""
    class Quebra:
        def __init__(self, **cfg):
            raise RuntimeError("motor quebrou")

    vistos, pronto = [], threading.Event()
    ap.executar(_payload(), lambda ev: (vistos.append(ev), pronto.set()), enforcer_cls=Quebra)
    assert pronto.wait(5)
    assert vistos[0][0] == "erro" and "RuntimeError" in vistos[0][1] and "motor quebrou" not in vistos[0][1]


def test_todos_ja_receberam_e_sem_resultado_a_gravar_conclui_sem_chamar_o_motor(toxi, monkeypatch):
    """Antes: o Concluir dava erro ('nada a aplicar') e o report nunca saía da lista."""
    from modulos.toxi import punicoes_aplicadas as pa
    pa.registrar(10, "24467", "C2", quem="Celso")
    pa.registrar(10, "235312", "Ban", quem="Celso")
    monkeypatch.setattr(ap, "resultado_do_report", lambda p: None)
    monkeypatch.setattr(ap, "executar", lambda *a, **k: pytest.fail("não deveria abrir o motor"))
    abertos = len(toxi.pagina.abertos)
    toxi.paineis[10].simular(None)
    assert 10 in toxi.analisados and len(toxi.pagina.abertos) == abertos
    toxi.paineis[10].simular(None)                  # e não fica preso em "aplicando"


def test_todos_ja_receberam_mas_o_resultado_deu_erro_nao_marca_analisado(toxi, monkeypatch):
    from modulos.toxi import punicoes_aplicadas as pa
    pa.registrar(10, "24467", "C2", quem="Celso")
    pa.registrar(10, "235312", "Ban", quem="Celso")

    def erro(p):
        raise ap.ErroAplicacao("comentário sem motivo")
    monkeypatch.setattr(ap, "resultado_do_report", erro)
    monkeypatch.setattr(ap, "executar", lambda *a, **k: (_ for _ in ()).throw(ap.ErroAplicacao("comentário sem motivo")))
    toxi.paineis[10].simular(None)
    assert 10 not in toxi.analisados
    textos = " ".join(getattr(c, "value", "") or "" for c in _achar(toxi.pagina.abertos[-1].content, ft.Text))
    assert "comentário sem motivo" in textos
