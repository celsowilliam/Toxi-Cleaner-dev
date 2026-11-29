"""G3: a trava do Clássico ligada à aplicação das punições (`aplicar_punicoes.executar`), contra o registro de verdade
(em pasta temporária, pelo conftest). Motor falso: nunca abre navegador."""
import threading

import pytest

from modulos.toxi import aplicar_punicoes as ap
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes

TIPO = "toxi.punir"
REPORT = "10"


def _payload(**k):
    base = {"report_id": 10, "partida": "28066362", "motivo": "ANTIJOGO", "prova": "https://youtu.be/x",
            "descricao": "xingou", "motivo_id": "4", "reportante_id": "", "aplicavel": True, "nome": "Celso",
            "jogadores": [{"id": "111", "acao": 3}, {"id": "222", "acao": "ban"}, {"id": "333", "acao": "nada"}]}
    base.update(k)
    return base


def _ok(cfg, fila):
    for jid in cfg["smurfs_ids"]:
        fila.put(("alvo", jid, "executando", ""))
        fila.put(("alvo", jid, "concluido", "Feito"))
    if cfg.get("resultado_final"):
        r = cfg["resultado_final"]["report_id"]
        fila.put(("alvo", r, "executando", ""))
        fila.put(("alvo", r, "concluido", "Feito"))
    fila.put(("fim_ban", 1, 0, "Vários", []))


class Motor(threading.Thread):
    roteiro, criados = _ok, []

    def __init__(self, fila_eventos, evento_login, **cfg):
        super().__init__(daemon=True)
        self.fila, self.cfg = fila_eventos, cfg
        Motor.criados.append(cfg)

    def run(self):
        Motor.roteiro(self.cfg, self.fila)


def rodar(payload, roteiro=_ok):
    """Roda a aplicação até o fim (inclusive o `finally` do orquestrador). Devolve os eventos."""
    Motor.roteiro, Motor.criados = roteiro, []
    vistos = []
    aplicacao = ap.executar(payload, vistos.append, enforcer_cls=Motor)
    aplicacao.thread.join(5)
    assert not aplicacao.thread.is_alive()
    return vistos


def estado(conta, report=REPORT):
    return RegistroAcoes().estado_de(TIPO, report, [conta])


def _outro_gc(conta, estado_desejado, origem="novo"):
    """Põe uma ação de OUTRO dono (app novo) no registro, no estado pedido."""
    reg = RegistroAcoes()
    r = reg.reservar(TIPO, REPORT, [conta], espaco="gc", origem=origem)
    assert r.ok
    if estado_desejado == "feito":
        reg.concluir(r, True)
    elif estado_desejado == "incerto":
        reg.marcar_incerta(r)
    return r


def test_tudo_que_foi_aplicado_fica_feito_no_registro_inclusive_o_resultado():
    rodar(_payload())
    assert estado("111") == "feito" and estado("222") == "feito" and estado(classico.CONTA_REPORT) == "feito"


def test_repetir_o_proprio_feito_continua_permitido_como_hoje():
    rodar(_payload())
    assert len(Motor.criados) == 1
    rodar(_payload())                                   # o Clássico pode repetir o que ele mesmo já fez
    assert len(Motor.criados) == 1 and estado("111") == "feito"


@pytest.mark.parametrize("como,msg", [("incerto", "sem resultado confirmado"),
                                      ("feito", "app novo"),
                                      ("em_andamento", "em andamento")])
def test_app_novo_ou_duvida_barra_a_aplicacao_inteira_antes_de_abrir_o_navegador(como, msg):
    if como == "em_andamento":
        reg = RegistroAcoes()
        reg.reservar(TIPO, REPORT, ["222"], espaco="gc", origem="novo")
    else:
        _outro_gc("222", como)
    with pytest.raises(ap.ErroAplicacao, match=msg):
        rodar(_payload())
    assert Motor.criados == []                          # nenhum motor (nenhum navegador) foi iniciado
    assert estado("111") == "falhou"                    # a 111, que tinha sido reservada, foi liberada (tudo ou nada)


def test_registro_que_nao_le_barra_a_aplicacao(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "")              # sem pasta local o registro não abre: o caminho real de falha
    with pytest.raises(ap.ErroAplicacao, match="Não consegui ler"):
        rodar(_payload())
    assert Motor.criados == []


def test_erro_depois_de_comecar_a_agir_vira_incerta_e_o_resto_e_liberado():
    def erro_no_meio(cfg, fila):
        fila.put(("alvo", "111", "executando", ""))
        fila.put(("erro", "caiu no meio"))
    vistos = rodar(_payload(), roteiro=erro_no_meio)
    assert vistos[-1] == ("erro", "caiu no meio")
    assert estado("111") == "incerto"                   # começou a agir: pode ter gravado pela metade
    assert estado("222") == "falhou" and estado(classico.CONTA_REPORT) == "falhou"   # nunca tocada: liberada
    assert len(classico.incertas(REPORT)) == 1          # a tela do staff enxerga a pendência


def test_falha_da_punicao_vira_incerta_e_o_resultado_nao_gravado_e_liberado():
    def falha_no_111(cfg, fila):
        fila.put(("alvo", "111", "executando", ""))
        fila.put(("alvo", "111", "falhou", "Botão Salvar não encontrado"))
        fila.put(("alvo", "222", "executando", ""))
        fila.put(("alvo", "222", "concluido", "Feito"))
        fila.put(("fim_ban", 1, 0, "Vários", []))
    rodar(_payload(), roteiro=falha_no_111)
    assert estado("111") == "incerto"
    assert estado("222") == "feito"
    assert estado(classico.CONTA_REPORT) == "falhou"    # o resultado foi pulado pelo motor: não foi tentado, então está livre


def test_report_sem_resultado_nao_reserva_a_conta_do_report():
    rodar(_payload(nome=""))                            # sem nome o comentário não sai: não há resultado a gravar
    assert estado(classico.CONTA_REPORT) is None
    assert estado("111") == "feito"


def test_numero_do_report_igual_a_um_jogador_e_recusado_sem_tocar_em_nada():
    with pytest.raises(ap.ErroAplicacao, match="igual ao ID de um jogador"):
        rodar(_payload(report_id=111))
    assert Motor.criados == [] and RegistroAcoes().estado_de(TIPO, "111", ["111"]) is None
