"""Motor real do Limpar Toxi (modulos/toxi/limpar_app.py) com driver, scraper, ações e registro FALSOS.

Nenhum teste aqui abre navegador, fala com a GC ou com a nuvem. Cada teste diz qual proteção ele cobre; sem essa proteção
o teste falha (ver a docstring de cada um).
"""
import re
import types

import pytest

from app_unico.limpar_toxi_job import Job
from modulos.toxi import limpar_app
from modulos.toxi.toxi_flet import BotWorker
from toxigarga_core.acoes.registro import RegistroIndisponivel, Reserva
from toxigarga_core.history import conexao

CONFIG = {"whitelist_dominios": [], "blacklist_padroes": [], "arquivo_log_csv": "logs/x.csv", "url_pendentes": "u"}


class ReportTrocado(Exception):
    pass


class SemNumeroDoReport(Exception):
    pass


class Scraper:
    ReportTrocado = ReportTrocado
    PADRAO_SILENCIOSO = re.compile(r"nunca_bate")

    def __init__(self, numeros=("102", "101")):
        self.numeros = list(numeros)
        self.abertos = []

    def esta_logado(self, driver, config, timeout=6):
        return True

    def ir_para_pendentes(self, driver, config):
        pass

    def listar_reports_do_dia(self, driver, data):
        return list(self.numeros), {}

    def abrir_report_por_id(self, driver, config, numero):
        self.abertos.append(numero)

    def ler_report_atual(self, driver, report_id=None):
        return {"texto_provas": "st=valido", "resumo_desc": "Ofensas", "descricao_completa": ""}

    def texto_corpo(self, driver):
        return "corpo"

    def consultar_ia_report(self, texto):
        return {"decisao": "INDISPONIVEL"}

    def classificar_silencioso(self, *a):
        return "Hack"


class Evidence:
    """Status vem do texto de prova: 'st=<status>' (o leitor de Scraper põe isso)."""

    def classificar_provas(self, texto, whitelist, blacklist):
        return {"status": texto.split("st=")[-1], "categoria": "Sem provas", "links": []}


class Actions:
    SemNumeroDoReport = SemNumeroDoReport

    def __init__(self, comportamento):
        self.comportamento = comportamento
        self.chamadas = []

    def motivo_do_comentario(self, categoria, config, id_original=None, link_print=None):
        return "motivo"

    def _marcar_como_invalido(self, driver, config, inicial, auto, callback_aguardar_manual=None, eh_duplicado=False,
                              eh_hack=False, motivo=None, report_id=None, _ao_clicar=lambda: None):
        self.chamadas.append(report_id)
        return self.comportamento(_ao_clicar, callback_aguardar_manual)


def gravar_ok(clicar, manual):
    clicar()                                   # 1º clique que grava
    return None


def falha_antes_do_clique(clicar, manual):
    raise RuntimeError("erro antes de qualquer clique")


def falha_depois_do_clique(clicar, manual):
    clicar()
    raise RuntimeError("Salvar não confirmado")


def pede_ok_manual(clicar, manual):
    clicar()                                   # no modo manual o clique vem antes do modal
    if not manual():                           # OK manual recusado/pendente: não grava
        raise RuntimeError("Validação manual cancelada pela staff")


class Registro:
    def __init__(self, dono="novo", reserva_ok=True, estado_recusado="feito", indisponivel=False):
        self._dono, self._reserva_ok, self._estado = dono, reserva_ok, estado_recusado
        self._indisponivel = indisponivel
        self.reservas, self.concluidas, self.incertas = [], [], []

    def dono(self, tipo):
        if self._indisponivel:
            raise RegistroIndisponivel("x")
        return self._dono

    def reservar(self, tipo, report, steams, chave_alternativa=None, espaco="steam", letras=None, origem="novo"):
        self.reservas.append((tipo, report, list(steams), espaco, origem))
        if not self._reserva_ok:
            return Reserva(False, self._estado, 1, "", 0.0)
        return Reserva(True, "reservada", len(self.reservas), "tok", 0.0)

    def concluir(self, reserva, ok):
        self.concluidas.append(ok)

    def marcar_incerta(self, reserva):
        self.incertas.append(True)


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setattr(BotWorker, "_pasta_logs", staticmethod(lambda c: str(tmp_path)))

    def criar(comportamento=gravar_ok, registro=None, scraper=None):
        acoes = Actions(comportamento)
        mods = types.SimpleNamespace(actions=acoes, browser=_Navegador(), evidence=Evidence(),
                                     scraper=scraper or Scraper())
        reg = registro or Registro()
        motor = limpar_app.MotorLimparApp(CONFIG, "PA", "edge", reg, modulos=mods)
        return motor, acoes, reg

    return criar


class _Navegador:
    def abrir_navegador(self, navegador, config, headless=False):
        return _Driver()


class _Driver:
    def quit(self):
        pass


def _motor_com_status(ambiente, status, **kw):
    motor, acoes, reg = ambiente(**kw)
    motor._m.scraper.ler_report_atual = lambda driver, report_id=None: {
        "texto_provas": "st=" + status, "resumo_desc": "Ofensas", "descricao_completa": ""}
    return motor, acoes, reg


def test_valido_nao_escreve_nem_reserva(ambiente):
    """Protege: só 'invalido' escreve. Sem a checagem de status, um válido seria gravado."""
    motor, acoes, reg = _motor_com_status(ambiente, "valido")
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r == {"ok": True, "duvida": False, "motivo": None, "gravou": False}
    assert reg.reservas == [] and acoes.chamadas == []


def test_invalido_reserva_antes_do_clique_e_conclui(ambiente):
    """Protege: a reserva vem ANTES do clique e é concluída com sucesso. Sem reserva, o teste de 'reservas' falha."""
    motor, acoes, reg = _motor_com_status(ambiente, "invalido")
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["ok"] is True and r["gravou"] is True
    assert reg.reservas == [("toxi.resultado", "101", ["0"], "gc", "novo")]      # a chave que o Clássico também usa
    assert reg.concluidas == [True] and reg.incertas == []


def test_reserva_recusada_nao_clica(ambiente):
    """Protege: reserva recusada (já feito/em andamento/incerto) = nenhum clique na GC."""
    motor, acoes, reg = _motor_com_status(ambiente, "invalido", registro=Registro(reserva_ok=False, estado_recusado="feito"))
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["ok"] is False and r["duvida"] is True and r["motivo"] == "reserva_feito" and r["gravou"] is False
    assert acoes.chamadas == []


def test_dono_classico_nao_escreve(ambiente):
    """Protege: o Clássico é dono deste PC para toxi.resultado: o app não escreve."""
    motor, acoes, reg = _motor_com_status(ambiente, "invalido", registro=Registro(dono="classico"))
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["motivo"] == "dono_classico" and acoes.chamadas == [] and reg.reservas == []


def test_registro_indisponivel_nao_clica(ambiente):
    """Protege: falha de leitura do registro = nada é executado (falha fechada)."""
    motor, acoes, reg = _motor_com_status(ambiente, "invalido", registro=Registro(indisponivel=True))
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["motivo"] == "registro_indisponivel" and acoes.chamadas == []


def test_falha_antes_do_clique_e_nao_aplicada(ambiente):
    """Protege: erro sem clique gravador libera a reserva como 'falhou' (não vira incerta à toa)."""
    motor, acoes, reg = ambiente(comportamento=falha_antes_do_clique)
    motor._m.scraper.ler_report_atual = lambda driver, report_id=None: {
        "texto_provas": "st=invalido", "resumo_desc": "Ofensas", "descricao_completa": ""}
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r == {"ok": False, "duvida": True, "motivo": "erro_antes_da_gravacao", "gravou": False}
    assert reg.concluidas == [False] and reg.incertas == []


def test_falha_depois_do_clique_e_incerta(ambiente):
    """Protege: depois do 1º clique a falha é INCERTA (conferir no site), nunca 'não aplicada'."""
    motor, acoes, reg = ambiente(comportamento=falha_depois_do_clique)
    motor._m.scraper.ler_report_atual = lambda driver, report_id=None: {
        "texto_provas": "st=invalido", "resumo_desc": "Ofensas", "descricao_completa": ""}
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r == {"ok": False, "duvida": True, "motivo": "incerta", "gravou": True}
    assert reg.incertas == [True] and reg.concluidas == []


def test_ok_manual_nao_grava_e_nao_conclui_como_feito(ambiente):
    """Protege: pedido de OK manual nunca vira gravação 'feita'; a staff confere e o report não é contado como feito."""
    motor, acoes, reg = ambiente(comportamento=pede_ok_manual)
    motor._m.scraper.ler_report_atual = lambda driver, report_id=None: {
        "texto_provas": "st=invalido", "resumo_desc": "Ofensas", "descricao_completa": ""}
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["ok"] is False and r["duvida"] is True
    assert reg.concluidas == [] and reg.incertas == [True]


def test_revisao_para_antes_de_escrever(ambiente):
    """Protege: revisão manual é dúvida: para e não toca na GC nem reserva."""
    motor, acoes, reg = _motor_com_status(ambiente, "revisao")
    r = motor.resolver(motor.casos("01/12/2026")[0])
    assert r["duvida"] is True and r["motivo"] == "revisao" and acoes.chamadas == [] and reg.reservas == []


def test_job_para_na_primeira_duvida_e_nao_toca_o_segundo(ambiente, monkeypatch, tmp_path):
    """Protege: dúvida = parar. Sem a parada, o report seguinte seria gravado."""
    monkeypatch.setattr(Scraper, "ler_report_atual", lambda self, driver, report_id=None: {
        "texto_provas": "st=" + ("revisao" if report_id == "101" else "invalido"), "resumo_desc": "Ofensas",
        "descricao_completa": ""})
    motor, acoes, reg = ambiente(scraper=Scraper(numeros=("101", "102")))
    job = Job(motor)
    job.iniciar("01/12/2026", None)
    job._thread.join(10)
    assert job.estado()["estado"] == "parou"
    assert acoes.chamadas == []                 # o 1º é revisão (para) e o 2º nunca foi tocado


def test_job_incerta_nao_repete(ambiente, monkeypatch):
    """Protege: falha depois do clique não é repetida sozinha: o Job para em 'incerta' com 1 chamada só."""
    monkeypatch.setattr(Scraper, "ler_report_atual", lambda self, driver, report_id=None: {
        "texto_provas": "st=invalido", "resumo_desc": "Ofensas", "descricao_completa": ""})
    motor, acoes, reg = ambiente(comportamento=falha_depois_do_clique, scraper=Scraper(numeros=("101", "102")))
    job = Job(motor)
    job.iniciar("01/12/2026", None)
    job._thread.join(10)
    assert job.estado()["estado"] == "incerta"
    assert acoes.chamadas == ["101"]


def test_ultimo_dia_so_grava_se_terminou(ambiente, monkeypatch):
    """Protege: 'último dia limpo na nuvem' só quando a fila acabou sem parar."""
    gravados = []
    monkeypatch.setattr(conexao, "cliente_equipe", lambda: None)            # sem nuvem: não grava de verdade
    motor, acoes, reg = _motor_com_status(ambiente, "valido")
    motor.gravar_ultimo_dia = lambda data: gravados.append(data) or True
    job = Job(motor)
    job.iniciar("01/12/2026", None)
    job._thread.join(10)
    assert job.estado()["estado"] == "terminou" and gravados == ["01/12/2026"]

    gravados.clear()
    motor2, acoes2, reg2 = _motor_com_status(ambiente, "revisao")
    motor2.gravar_ultimo_dia = lambda data: gravados.append(data) or True
    job2 = Job(motor2)
    job2.iniciar("01/12/2026", None)
    job2._thread.join(10)
    assert job2.estado()["estado"] == "parou" and gravados == []


def test_gravar_ultimo_dia_sem_conexao_da_equipe_e_falso(ambiente, monkeypatch):
    """Protege: PC sem conexão com a equipe não diz que gravou."""
    monkeypatch.setattr(conexao, "cliente_equipe", lambda: None)
    motor, acoes, reg = ambiente()
    assert motor.gravar_ultimo_dia("01/12/2026") is False


def test_fechar_fecha_o_navegador(ambiente):
    """Protege: o navegador do motor não fica aberto depois da limpeza."""
    motor, acoes, reg = ambiente()
    motor._driver = _Driver()
    motor.fechar()
    assert motor._driver is None
