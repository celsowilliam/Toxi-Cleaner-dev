"""Limpar Toxi no app = `BotWorker.run` do antigo. Navegador, leitura e cliques são FALSOS; a trava e o registro são os
reais (numa pasta temporária). Nenhum teste fala com a GC ou com a nuvem."""
import re
import types

import pytest

import modulos.toxi.bot as pacote
from app_unico.limpar_toxi_job import Job
from modulos.toxi import limpar_app
from modulos.toxi.bot import actions
from modulos.toxi.toxi_flet import BotWorker
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes
from toxigarga_core.history import conexao

CONFIG = {"whitelist_dominios": [], "blacklist_padroes": [], "arquivo_log_csv": "logs/x.csv", "url_pendentes": "u"}


class ReportTrocado(Exception):
    pass


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    """`mundo.status[numero]` = o que a prova diz; `mundo.gravar` = o que o clique faz."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(conexao, "cliente_equipe", lambda: None)
    m = types.SimpleNamespace(numeros=["102", "101"], status={}, cliques=[], vistos=[], gravar=lambda n, clicou: clicou())

    def ler(driver, report_id=None):
        if m.status.get(report_id) == "falha":
            raise RuntimeError("página quebrada")
        return {"texto_provas": "st=" + m.status.get(report_id, "invalido"), "resumo_desc": "Ofensas"}

    scraper = types.SimpleNamespace(
        ReportTrocado=ReportTrocado, PADRAO_SILENCIOSO=re.compile("nunca_bate"), limpar_memoria_duplicados=lambda: None,
        esta_logado=lambda *a, **k: True, ir_para_pendentes=lambda *a: None, abrir_report_por_id=lambda *a: None,
        listar_reports_do_dia=lambda d, data: (list(m.numeros), {}), ler_report_atual=ler, texto_corpo=lambda d: "corpo")
    monkeypatch.setattr(pacote, "scraper", scraper)
    monkeypatch.setattr(pacote, "browser", types.SimpleNamespace(
        abrir_navegador=lambda *a, **k: types.SimpleNamespace(quit=lambda: None), ULTIMO_ERRO=""))
    monkeypatch.setattr(pacote, "evidence", types.SimpleNamespace(
        classificar_provas=lambda t, w, b: {"status": t.split("st=")[-1], "categoria": "Sem provas", "links": []},
        extrair_links=lambda t: []))
    pacote.evidence.classificar_links = pacote.evidence.classificar_provas

    def marcar(driver, config, inicial, auto, callback=None, dup=False, hack=False, motivo=None, report_id=None,
               _ao_clicar=lambda: None, exigir_notificacao=False, notificar=False):
        m.gravar(report_id, lambda: (m.cliques.append(report_id), _ao_clicar()))

    monkeypatch.setattr(actions, "_marcar_como_invalido", marcar)
    monkeypatch.setattr(actions, "motivo_do_comentario", lambda *a, **k: "motivo")
    monkeypatch.setattr(BotWorker, "_avaliar_drive", lambda self, t, r, n, com_print=False: r)
    monkeypatch.setattr(BotWorker, "emitir_resultado", lambda self, n, status, *a, **k: m.vistos.append((n, status)))
    return m


def rodar(dono="ambos"):
    reg = RegistroAcoes()
    reg.definir_dono(limpar_app.RESULTADO, dono)
    motor = limpar_app.MotorLimparApp(CONFIG, "PA", "edge", reg)
    job = Job(motor)
    job.iniciar("04/12/2026", None)
    job._thread.join(10)
    return job.estado(), reg


@pytest.mark.parametrize("dono", ["ambos", "novo"])
def test_como_no_antigo_revisao_valido_e_erro_nao_param_a_rodada(mundo, dono):
    mundo.numeros = ["104", "103", "102", "101"]
    mundo.status = {"101": "revisao", "102": "valido", "103": "falha"}
    estado, _ = rodar(dono)
    assert estado["estado"] == "terminou" and estado["feitos"] == 4 and mundo.cliques == ["104"]
    assert [n for n, _ in mundo.vistos] == ["101", "102", "103", "104"]        # todos viram card, em ordem crescente


def test_falha_depois_do_clique_para_e_nao_toca_o_seguinte(mundo):
    def falha(numero, clicar):
        clicar()
        raise RuntimeError("caiu")

    mundo.gravar = falha
    estado, _ = rodar()
    assert estado["estado"] == "incerta" and mundo.cliques == ["101"] and estado["ultimo_dia_gravado"] is None


def test_falha_antes_do_clique_segue_para_o_proximo(mundo):
    def falha(numero, clicar):
        if numero == "101":
            raise RuntimeError("não achei o campo")
        clicar()

    mundo.gravar = falha
    estado, _ = rodar()
    assert estado["estado"] == "terminou" and mundo.cliques == ["102"]


def test_o_que_o_app_ja_marcou_nao_e_clicado_de_novo(mundo):
    reg = RegistroAcoes()
    reg.concluir(reg.reservar(limpar_app.RESULTADO, "101", ["0"], espaco="gc"), True)
    estado, _ = rodar()
    assert mundo.cliques == ["102"] and estado["estado"] == "terminou"


def test_fora_do_app_a_trava_continua_recusando_o_dono_novo(mundo):
    rodar("novo")
    with pytest.raises(classico.Recusado):
        classico.Trava("900", ["0"], tipo=limpar_app.RESULTADO).reservar()


def test_sem_conexao_da_equipe_o_ultimo_dia_nao_e_gravado(mundo):
    estado, _ = rodar()
    assert estado["ultimo_dia_gravado"] is False


def test_saida_cp1252_do_pythonw_nao_derruba_o_invalido_silencioso(mundo, monkeypatch):
    """06/12: no app a saída é `nul` em cp1252 e o print com emoji, antes do Salvar, cancelava todo hack/smurf."""
    import io
    import sys

    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))

    def gravar(numero, clicar):
        print("\U0001F916 [Invalidação Silenciosa]")
        clicar()

    mundo.gravar = gravar
    rodar()
    assert mundo.cliques == ["101", "102"]


def test_cancelado_nao_conta_como_invalido_nem_como_valido():
    from app_unico.secoes.toxicidade_dia import api as dia
    r = dia._reporte({"id": "1", "grupo": "outros", "resultado": "Cancelado", "motivo": "RuntimeError: x"})
    assert (r["situacao"], r["categoria"], r["motivo"]) == ("Cancelado 🛑", "erro", "RuntimeError: x")


@pytest.mark.parametrize("equipe,prefs,esperado", [("Celso Ferreira", {}, "Celso"), ("", {"inicial": "Celso"}, "Celso"),
                                                    ("", {}, "CE")])
def test_assina_como_o_antigo(monkeypatch, equipe, prefs, esperado):
    from app_unico.secoes.limpar_toxi import api
    monkeypatch.setattr(conexao, "config_equipe", lambda: types.SimpleNamespace(nome=equipe), raising=False)
    assert api._assinatura(prefs, "CE") == esperado


def test_pausar_espera_antes_do_proximo_report_e_retomar_segue(mundo):
    import time

    reg = RegistroAcoes()
    reg.definir_dono(limpar_app.RESULTADO, "ambos")
    job = Job(limpar_app.MotorLimparApp(CONFIG, "PA", "edge", reg))
    mundo.gravar = lambda numero, clicar: (job.pausar() if numero == "101" else None, clicar())
    job.iniciar("04/12/2026", None)
    time.sleep(1.5)
    assert job.estado()["estado"] == "pausado" and job.rodando() and mundo.cliques == ["101"]   # o atual termina
    assert job.estado()["reports"] == ["101"]
    job.retomar()
    job._thread.join(10)
    assert job.estado()["estado"] == "terminou" and mundo.cliques == ["101", "102"]


def test_parar_pausado_nao_toca_o_proximo(mundo):
    import time

    reg = RegistroAcoes()
    reg.definir_dono(limpar_app.RESULTADO, "ambos")
    job = Job(limpar_app.MotorLimparApp(CONFIG, "PA", "edge", reg))
    mundo.gravar = lambda numero, clicar: (job.pausar(), clicar())
    job.iniciar("04/12/2026", None)
    time.sleep(1.5)
    job.parar()
    job._thread.join(10)
    assert job.estado()["estado"] == "parou" and mundo.cliques == ["101"]


@pytest.fixture
def sem_pausa(monkeypatch):
    monkeypatch.setattr(limpar_app.MotorLimparApp, "PAUSA_REPETIR", 0)


def _cards(monkeypatch):
    """Usa o emitir_resultado do app (converte em revisão) e anota o que chega no histórico."""
    cards = []
    monkeypatch.setattr(BotWorker, "emitir_resultado",
                        lambda self, n, status, provas, resumo, *a, **k: cards.append((n, status, resumo)))
    return cards


def test_falha_antes_do_clique_repete_ate_dar_certo(mundo, sem_pausa):
    mundo.numeros, vezes = ["101"], []

    def instavel(numero, clicar):
        vezes.append(1)
        if len(vezes) < 3:
            raise TimeoutError("demorou")
        clicar()

    mundo.gravar = instavel
    rodar()
    assert len(vezes) == 3 and mundo.cliques == ["101"]


def test_tres_falhas_ficam_como_falha_e_nao_viram_revisao(mundo, sem_pausa, monkeypatch):
    mundo.numeros, vezes, cards = ["101"], [], _cards(monkeypatch)

    def sempre(numero, clicar):
        vezes.append(1)
        raise TimeoutError("https://x/9999999999")

    mundo.gravar = sempre
    rodar()
    assert len(vezes) == 3 and mundo.cliques == []
    (n, status, motivo), = cards
    assert status == "Cancelado 🛑" and "O site demorou demais" in motivo and "Nada foi gravado" in motivo
    assert "http" not in motivo


def test_depois_do_clique_nunca_repete(mundo, sem_pausa, monkeypatch):
    cards = _cards(monkeypatch)

    def caiu(numero, clicar):
        clicar()
        raise RuntimeError("A GC não gravou o resultado do report (Salvar não confirmado)")

    mundo.gravar = caiu
    estado, _ = rodar()
    assert mundo.cliques == ["101"] and estado["estado"] == "incerta"
    assert "Não sei se gravou" in cards[0][2] and "não repita" in cards[0][2]


def test_leitura_instavel_repete_e_erro_ao_ler_o_corpo_nao_derruba_a_rodada(mundo, sem_pausa, monkeypatch):
    cards, vezes = _cards(monkeypatch), []

    def corpo(driver):
        vezes.append(1)
        raise TimeoutError("sem corpo")

    pacote.scraper.texto_corpo = corpo
    estado, _ = rodar()
    assert estado["estado"] == "terminou" and len(vezes) == 6 and mundo.cliques == []
    assert [c[1] for c in cards] == ["Erro de leitura ❌"] * 2 and "Ao ler o report" in cards[0][2]


def test_listagem_instavel_repete(mundo, sem_pausa):
    vezes, boa = [], pacote.scraper.listar_reports_do_dia

    def instavel(d, data):
        vezes.append(1)
        if len(vezes) == 1:
            raise RuntimeError("Não encontrei nenhuma <table> na página de pendentes.")
        return boa(d, data)

    pacote.scraper.listar_reports_do_dia = instavel
    estado, _ = rodar()
    assert estado["estado"] == "terminou" and mundo.cliques == ["101", "102"]


def test_ja_resolvido_no_site_nao_repete(mundo, sem_pausa):
    from toxigarga_core.acoes import resolvido
    mundo.numeros, vezes = ["101"], []

    def resolvido_por_outro(numero, clicar):
        vezes.append(1)
        raise resolvido.NaoPendente(resolvido.RESOLVIDO)

    mundo.gravar = resolvido_por_outro
    rodar()
    assert len(vezes) == 1


@pytest.mark.parametrize("tentou, esperado", [(False, "Nada foi gravado"), (True, "Não sei se gravou")])
def test_queda_da_rodada_sem_card_so_jura_se_nao_tentou_gravar(monkeypatch, tentou, esperado):
    def cai(self):
        self._tentou_gravar, self._fim, self._erro_da_rodada = tentou, "erro", TimeoutError("x")

    monkeypatch.setattr(limpar_app.MotorLimparApp, "run", cai)
    motor = limpar_app.MotorLimparApp(CONFIG, "PA", "edge", RegistroAcoes())
    assert esperado in motor.executar("04/12/2026", None, lambda n: None)["motivo"]


def test_a_gravacao_marca_que_tentou(mundo):
    reg = RegistroAcoes()
    reg.definir_dono(limpar_app.RESULTADO, "ambos")
    motor = limpar_app.MotorLimparApp(CONFIG, "PA", "edge", reg)
    motor.executar("04/12/2026", None, lambda n: None)
    assert mundo.cliques and motor._tentou_gravar


def test_o_porque_da_revisao_vai_para_o_arquivo_do_report():
    """Sem isto a etiqueta em Reports por semana ficaria sem motivo."""
    from modulos.toxi.bot import arquivo_reports

    assert arquivo_reports.montar_registro("1", "Revisão manual", "Revisão manual", "", [], "", "", {
        "porque_revisao": "Link do Drive não pôde ser verificado automaticamente."})["porque_revisao"].startswith("Link do Drive")
    assert arquivo_reports.montar_registro("1", "Válido", "Válido", "", [], "", "")["porque_revisao"] == ""


@pytest.mark.parametrize("status", ["invalido", "ambiguo", "valido"])
def test_o_robo_do_app_so_confere_o_drive_de_prova_valida(mundo, monkeypatch, status):
    """Um link perigoso disfarçado de Drive deixa o report "invalido": o robô não pode abri-lo."""
    from modulos.toxi.toxi_flet import BotWorker
    vistos = []
    monkeypatch.setattr(BotWorker, "_avaliar_drive", lambda self, t, r, n, com_print=False: vistos.append(n) or r)
    mundo.numeros, mundo.status = ["101"], {"101": status}
    rodar("ambos")
    assert vistos == (["101"] if status == "valido" else [])

