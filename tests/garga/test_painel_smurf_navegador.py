"""Navegador compartilhado do Painel de Smurf (`navegador.SessaoNavegador`): uma thread dona do Edge, fila por
prioridade, devolução do perfil e prazo de espera. Só importa `navegador` (roda sem o servidor.py)."""
import threading
import time

import pytest

from modulos.garga.painel_smurf import navegador


# ------------------------------------------------------------------ navegador compartilhado
class Abertura:
    def __init__(self):
        self.aberturas, self.fechamentos = 0, 0

    def __call__(self, invisivel):
        self.aberturas += 1
        aberto = navegador.Aberto(ctx=None, invisivel=invisivel)

        def fechar():
            self.fechamentos += 1
        return aberto, fechar


def test_abre_o_navegador_uma_vez_para_varias_leituras():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=5)
    assert [s.executar(lambda a, n=n: n) for n in range(3)] == [0, 1, 2]
    assert ab.aberturas == 1 and ab.fechamentos == 0
    s.encerrar()
    assert ab.fechamentos == 1


def test_parado_fecha_sozinho_e_devolve_o_perfil():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=0.1)
    s.executar(lambda a: None)
    time.sleep(0.4)
    assert ab.fechamentos == 1
    s.executar(lambda a: None)                  # reabre quando precisar de novo
    assert ab.aberturas == 2
    s.encerrar()


def test_trocar_o_modo_fantasma_reabre():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=5)
    s.executar(lambda a: None, invisivel=True)
    assert s.executar(lambda a: a.invisivel, invisivel=False) is False
    assert ab.aberturas == 2 and ab.fechamentos == 1
    s.encerrar()


def test_o_que_o_staff_abriu_passa_na_frente_da_preleitura():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=5)
    ordem, solta = [], threading.Event()
    primeira = threading.Thread(target=lambda: s.executar(lambda a: solta.wait(2)))
    primeira.start()
    time.sleep(0.1)
    ts = [threading.Thread(target=lambda: s.executar(lambda a: ordem.append("fundo"), prioridade=navegador.FUNDO)),
          threading.Thread(target=lambda: s.executar(lambda a: ordem.append("staff"), prioridade=navegador.URGENTE))]
    ts[0].start()
    time.sleep(0.05)
    ts[1].start()
    time.sleep(0.05)
    assert s.tem_urgente()
    solta.set()
    for t in [primeira, *ts]:
        t.join(2)
    assert ordem == ["staff", "fundo"]
    s.encerrar()


def test_outra_parte_do_app_toma_o_perfil_e_quem_esperava_recebe_erro():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=5)
    solta, erros = threading.Event(), []
    t1 = threading.Thread(target=lambda: s.executar(lambda a: solta.wait(2)))
    t1.start()
    time.sleep(0.1)

    def esperando():
        try:
            s.executar(lambda a: "não devia rodar")
        except navegador.SessaoEncerrada as e:
            erros.append(e)
    t2 = threading.Thread(target=esperando)
    t2.start()
    time.sleep(0.05)
    threading.Timer(0.1, solta.set).start()
    s.encerrar()                                # o Scanner pediu: termina a atual, fecha e recusa a que esperava
    t1.join(2), t2.join(2)
    assert ab.fechamentos == 1 and len(erros) == 1


def test_a_propria_sessao_reservando_o_perfil_nao_se_derruba():
    s = navegador.SessaoNavegador(ocioso=5)

    def abrir(invisivel):
        s.encerrar()                            # core._tentar_reservar_navegador chama os liberadores (este incluso)
        return navegador.Aberto(None, invisivel), lambda: None
    s._abrir = abrir
    assert s.executar(lambda a: "leu") == "leu"
    s.encerrar()


def test_erro_de_navegador_fechado_reabre_na_proxima():
    ab = Abertura()
    s = navegador.SessaoNavegador(abrir=ab, ocioso=5)

    class NavegadorFechado(Exception):
        pass

    def quebra(a):
        raise NavegadorFechado()
    with pytest.raises(NavegadorFechado):
        s.executar(quebra)
    s.executar(lambda a: None)
    assert ab.aberturas == 2 and ab.fechamentos == 1
    s.encerrar()


def test_perfil_ocupado_vira_mensagem_e_nao_trava():
    def abrir(invisivel):
        raise navegador.NavegadorOcupado("Scanner em andamento.")
    s = navegador.SessaoNavegador(abrir=abrir, ocioso=5)
    with pytest.raises(navegador.NavegadorOcupado, match="Scanner"):
        s.executar(lambda a: None)
    s.encerrar()


def test_liberador_registrado_no_core():
    from modulos.garga import core
    assert navegador.sessao.encerrar in core.LIBERADORES_NAVEGADOR


# ------------------------------------------------------------------ prazo (ressalva do Cyber): falha fechada
def test_tarefa_que_esperou_alem_do_prazo_na_fila_nunca_roda():
    """Sem prazo, quem pediu ficava preso para sempre atrás de uma tarefa travada; e uma marcação no EMAC que desistiu
    na fila não pode rodar minutos depois, sem ninguém esperando o resultado."""
    s = navegador.SessaoNavegador(abrir=Abertura(), ocioso=5, prazo=0.2)
    solta = threading.Event()
    rodou = []
    erros = []

    def lenta():
        try:
            s.executar(lambda a: solta.wait(5))
        except navegador.TempoEsgotado as e:       # ela também passa do prazo (curto no teste): erro, não "ok"
            erros.append(e)
    t = threading.Thread(target=lenta)
    t.start()
    time.sleep(0.05)
    with pytest.raises(navegador.TempoEsgotado, match="nada foi feito"):
        s.executar(lambda a: rodou.append("marcar"))
    solta.set()
    t.join(5)
    s.executar(lambda a: None)                    # a sessão segue funcionando depois
    assert rodou == [] and len(erros) == 1
    s.encerrar()


def test_tarefa_que_passou_do_prazo_rodando_avisa_para_conferir():
    """Rodando, não dá para parar o Playwright no meio: quem pediu recebe erro (falha fechada, nada de "ok") e a
    mensagem manda conferir no EMAC antes de repetir. TempoEsgotado é SessaoEncerrada: os leitores já tratam."""
    s = navegador.SessaoNavegador(abrir=Abertura(), ocioso=5, prazo=0.1)
    solta = threading.Event()
    with pytest.raises(navegador.SessaoEncerrada, match="Confira no EMAC"):
        s.executar(lambda a: solta.wait(5) or "ok")
    solta.set()
    s.encerrar()


def test_prazo_padrao_cobre_a_espera_do_login_do_emac():
    from modulos.garga.painel_smurf import coletor
    assert navegador.PRAZO_TAREFA_SEG > coletor.ESPERA_LOGIN_S
    assert navegador.SessaoNavegador()._prazo == navegador.PRAZO_TAREFA_SEG
