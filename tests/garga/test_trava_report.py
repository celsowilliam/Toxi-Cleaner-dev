"""Trava "report já resolvido" ligada ao motor: antes de CADA clique que grava o report é relido numa aba separada.
Simulador em memória: nada abre navegador nem toca a GC. Os textos do report são sintéticos."""
import contextlib
import queue
import threading

import playwright.sync_api
import pytest

from modulos.garga import core
from modulos.toxi import aplicar_punicoes as ap
from toxigarga_core.acoes import classico, resolvido
from toxigarga_core.acoes.registro import RegistroAcoes

REPORT = "186184"
URL = f"https://cx.gamersclub.com.br/admin/toxicidade/analisar/{REPORT}"
GRAVAM = ("button.addPunishment", "form#formBanir", ".enviar-mensagem-btn", "button.addOBS", "Salvar")
CARTAO, BAN, SALVAR = "button.addPunishment", "form#formBanir button[type='submit']", "Salvar"
MENSAGEM, OBS = "#enviarMensagem .enviar-mensagem-btn", "button.addOBS"


def texto_do_report(numero=REPORT, resolvido_por_outro=False):
    bloco = ["Resultado do Report:", "Comentários da Staff:", "Resultado:", "Banido"] if resolvido_por_outro else []
    return "\n".join([f"ANALISANDO REPORT ID: {numero}", "Provas", *bloco, "Resultado da analise:", "",
                      "Comentários da Staff:", "", "Salvar"])


class Site:
    """A página do alvo e, ao mesmo tempo, o contexto que abre a aba de conferência."""

    def __init__(self):
        self.url = "about:blank"
        self.trilha = []                    # "confere" (aba fechada) e "grava:<controle>", na ordem
        self.abertas = []                   # URLs abertas em aba separada
        self.fechadas = 0
        self.obs = self.comentario = ""
        self.resultado = "—"
        self.resolve_apos = None            # outro staff resolve o report depois de N gravações nossas
        self.na_aba = None                  # troca o texto lido na aba (ou levanta)
        self.url_da_aba = None              # redirecionamento da aba
        self.ao_conferir = lambda: None
        self.sem_select = False

    # contexto
    def new_page(self):
        return Aba(self)

    @property
    def gravou(self):
        return [t[6:] for t in self.trilha if t.startswith("grava:")]

    # página do alvo
    def goto(self, url, **k): self.url = url
    def wait_for_timeout(self, ms): pass
    def wait_for_selector(self, *a, **k): pass
    def title(self): return "gc"
    def is_closed(self): return False

    def evaluate(self, js, arg=None):
        if arg and arg[0] == core.SELETOR_OBS_TEXTO:
            self.obs = arg[1]
        if arg and arg[0] == "select#punishmentLevel":
            self.nivel = arg[1]
        if js == core.JS_LISTAR_PUNICOES:       # a lista do admin ganha uma linha a cada cartão enviado
            return [[str(i), getattr(self, "nivel", "")] for i, g in enumerate(self.gravou) if "addPunishment" in g]
        return True

    def inner_text(self, seletor, timeout=0):
        return f"ANALISANDO REPORT ID {REPORT} Resultado do Report {self.resultado} {self.comentario} Resultado da análise"

    def locator(self, seletor): return Loc(self, seletor)
    def get_by_role(self, papel, name="", **k): return Loc(self, name)


class Aba:
    def __init__(self, site):
        self.site, self.url = site, "about:blank"

    def goto(self, url, **k):
        self.site.abertas.append(url)
        self.url = self.site.url_da_aba or url

    def wait_for_timeout(self, ms): pass

    def locator(self, seletor):
        assert seletor == "#reportResult"
        return type("Select", (), {"count": lambda _: 0 if self.site.sem_select else 1})()

    def inner_text(self, seletor, timeout=0):
        if self.site.na_aba is not None:
            return self.site.na_aba()
        outro = self.site.resolve_apos is not None and len(self.site.gravou) >= self.site.resolve_apos
        return texto_do_report(resolvido_por_outro=outro)

    def close(self):
        self.site.fechadas += 1
        self.site.trilha.append("confere")
        self.site.ao_conferir()


class Loc:
    def __init__(self, site, nome):
        self.site, self.nome = site, nome

    first = property(lambda self: self)

    def count(self): return 0 if "Desbanir" in self.nome else 1
    def locator(self, seletor): return Loc(self.site, f"{self.nome} {seletor}")
    def wait_for(self, **k): pass
    def scroll_into_view_if_needed(self): pass
    def all_inner_texts(self): return ["Cartão 1", "Banido", "Alerta"]
    def input_value(self): return self.site.comentario
    def inner_text(self, timeout=0): return self.site.obs if self.nome == core.SELETOR_OBS_LISTA else ""
    def select_option(self, label=None): self.site.resultado = label
    def fill(self, texto): self.site.comentario = texto

    def evaluate(self, js):
        if js == "node => node.click()":
            return self._gravar()
        if "options" in js:
            return self.site.resultado
        return []

    def click(self, trial=False, timeout=0, no_wait_after=False):
        if not trial:
            self._gravar()

    def _gravar(self):
        if any(g in self.nome for g in GRAVAM):
            self.site.trilha.append(f"grava:{self.nome}")


RESULTADO = {"report_id": REPORT, "url": URL, "resultado": "Cartão 1", "comentario": "Celso - toxicidade"}


@pytest.fixture(autouse=True)
def site(monkeypatch, tmp_path):
    s = Site()
    monkeypatch.setattr(core, "update_local_score", lambda *a: (0, 0))
    monkeypatch.setattr(core.GargaEnforcer, "_historico_nuvem", lambda *a, **k: None)
    monkeypatch.setattr(core, "preparar_e_capturar_modal", lambda *a, **k: None)
    monkeypatch.setattr(core, "_enviar_drive", lambda caminho: "https://drive/print")
    monkeypatch.setattr(core, "PRINTS_DIR", str(tmp_path))
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: contextlib.nullcontext())
    monkeypatch.setattr(core, "_tentar_reservar_navegador", lambda f: True)
    monkeypatch.setattr(core, "_liberar_navegador", lambda: None)
    monkeypatch.setattr(core, "_fechar", lambda c: None)
    monkeypatch.setattr(core.GargaEnforcer, "_abrir", lambda self, p, **k: s)
    monkeypatch.setattr(core.GargaEnforcer, "_pagina", lambda self: s)
    return s


def _motor(modo, alvos=("111", "222"), **k):
    base = dict(modo=modo, main_id="", smurfs_ids=list(alvos), obs_principal="", obs_smurfs="", admin_id="1",
                nivel_punicao="1 (x)", main_inativa=False, fila_eventos=queue.Queue(), evento_login=threading.Event(),
                invisivel=False, contexto={"origem": "analise", "report_id": REPORT}, report_url=URL)
    if modo == core.MODO_TOXICIDADE:
        base.update(nivel_por_alvo={"111": "1", "222": core.NIVEL_BAN}, prova="http://p", resultado_final=RESULTADO,
                    toxicidade={"descricao": "d", "motivo_id": "3", "reportante_id": "9", "partida_id": "5"})
    if modo == core.MODO_ALERTA:
        base.update(toxicidade={"nome": "x", "obs": "x", "assunto": "A", "texto": "T"})
    if modo == core.MODO_RESULTADO:
        base.update(smurfs_ids=[], toxicidade=RESULTADO, report_url="")
    base.update(k)
    return core.GargaEnforcer(**base)


def _rodar(motor):
    motor.run()
    return list(motor.fila.queue)


def _de(eventos, tipo):
    return [e for e in eventos if e[0] == tipo]


def _parou_sem(eventos, motivo):
    assert [e[1] for e in _de(eventos, "erro")] == [resolvido.MENSAGENS[motivo]]
    assert not _de(eventos, "fim_ban")
    assert not any(e[2] in ("falhou", "concluido") and e[1] == _de(eventos, "alvo")[-1][1] for e in _de(eventos, "alvo"))


# ------------------------------------------------------------------ caminho feliz
@pytest.mark.parametrize("modo,gravacoes", [
    (core.MODO_TOXICIDADE, [CARTAO, BAN, SALVAR]),
    (core.MODO_ALERTA, [MENSAGEM, OBS, MENSAGEM, OBS]),
    (core.MODO_RESULTADO, [SALVAR]),
])
def test_cada_gravacao_tem_a_sua_conferencia_imediatamente_antes(site, modo, gravacoes):
    eventos = _rodar(_motor(modo))
    assert _de(eventos, "fim_ban") and not _de(eventos, "erro")
    assert site.trilha == [x for g in gravacoes for x in ("confere", f"grava:{g}")]
    assert site.abertas == [URL] * len(gravacoes) and site.fechadas == len(gravacoes)
    if modo == core.MODO_ALERTA:
        assert "/admins/membros/view/222" in site.url      # a conferência não leva a página do alvo para o report


# ------------------------------------------------------------------ resolvido ou dúvida: nada clicado
def _ilegivel():
    raise RuntimeError("sem texto")


@pytest.mark.parametrize("na_aba,motivo", [
    (lambda: texto_do_report(resolvido_por_outro=True), resolvido.RESOLVIDO),
    (_ilegivel, resolvido.DUVIDA),
    (lambda: texto_do_report(numero="186196"), resolvido.DUVIDA),             # outro cabeçalho
    (lambda: "Entrar\nFaça login", resolvido.DUVIDA),
    (lambda: " ".join(texto_do_report().split()), resolvido.DUVIDA),          # sem as quebras de linha não dá para ler
])
@pytest.mark.parametrize("modo", [core.MODO_TOXICIDADE, core.MODO_ALERTA, core.MODO_RESULTADO])
def test_resolvido_ou_duvida_antes_do_primeiro_clique_para_tudo(site, modo, na_aba, motivo):
    site.na_aba = na_aba
    motor = _motor(modo)
    eventos = _rodar(motor)
    assert site.gravou == [] and len(site.abertas) == 1 and site.fechadas == 1
    _parou_sem(eventos, motivo)
    alvo = REPORT if modo == core.MODO_RESULTADO else "111"
    assert _de(eventos, "intocada") == [("intocada", alvo)]
    assert [e[2] for e in _de(eventos, "alvo")] == ["executando", "ignorado"]     # o segundo alvo nem começa


def test_aba_redirecionada_para_outro_host_e_duvida(site):
    site.url_da_aba = f"https://outro.gamersclub.com.br/admin/toxicidade/analisar/{REPORT}"
    eventos = _rodar(_motor(core.MODO_TOXICIDADE))
    assert site.gravou == []
    _parou_sem(eventos, resolvido.DUVIDA)


def test_aba_que_nao_abre_e_duvida(site, monkeypatch):
    monkeypatch.setattr(Aba, "goto", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("target closed")))
    eventos = _rodar(_motor(core.MODO_TOXICIDADE))
    assert site.gravou == [] and site.fechadas == 1
    _parou_sem(eventos, resolvido.DUVIDA)


@pytest.mark.parametrize("troca", [
    dict(report_url=""),
    dict(report_url=URL.replace("cx.", "beta.")),
    dict(report_url=URL.replace("https:", "http:")),
    dict(report_url=URL.replace("cx.gamersclub.com.br", "cx.gamersclub.com.br.outro.com")),
    dict(report_url=URL.replace("cx.gamersclub.com.br", "x@cx.gamersclub.com.br")),
    dict(report_url=URL.replace(REPORT, "186196")),
    dict(contexto={"origem": "analise", "report_id": ""}),
    dict(contexto={"origem": "analise"}),
    dict(contexto={"origem": "analise", "report_id": "186196"}),            # número diverge do endereço
])
def test_sem_url_ou_numero_confiavel_nada_e_aberto_nem_clicado(site, troca):
    eventos = _rodar(_motor(core.MODO_ALERTA, **troca))
    assert site.gravou == [] and site.abertas == []
    _parou_sem(eventos, resolvido.DUVIDA)


def test_pagina_do_alvo_trocada_durante_a_conferencia_nao_grava(site):
    site.ao_conferir = lambda: setattr(site, "url", "https://beta.gamersclub.com.br/historico")
    eventos = _rodar(_motor(core.MODO_TOXICIDADE))
    assert site.gravou == [] and _de(eventos, "intocada") == [("intocada", "111")]
    assert "página do jogador mudou" in _de(eventos, "erro")[0][1]


def test_report_trocado_na_pagina_principal_durante_a_conferencia_nao_salva(site, monkeypatch):
    site.ao_conferir = lambda: monkeypatch.setattr(site, "inner_text", lambda *a, **k: "ANALISANDO REPORT ID 186196")
    eventos = _rodar(_motor(core.MODO_RESULTADO))
    assert site.gravou == [] and not _de(eventos, "erro")
    assert [e[2] for e in _de(eventos, "alvo")] == ["executando", "falhou"]


# ------------------------------------------------------------------ resolvido no meio do caminho
def test_resolvido_entre_letras_para_na_segunda(site):
    site.resolve_apos = 1
    eventos = _rodar(_motor(core.MODO_TOXICIDADE))
    assert site.gravou == [CARTAO]
    _parou_sem(eventos, resolvido.RESOLVIDO)
    assert _de(eventos, "intocada") == [("intocada", "222")]
    assert ("alvo", "111", "concluido", "Feito") in eventos


def test_resolvido_antes_do_resultado_nao_salva(site):
    site.resolve_apos = 2
    eventos = _rodar(_motor(core.MODO_TOXICIDADE))
    assert site.gravou == [CARTAO, BAN]
    _parou_sem(eventos, resolvido.RESOLVIDO)
    assert _de(eventos, "intocada") == [("intocada", REPORT)]


def test_resolvido_entre_a_mensagem_e_a_observacao_deixa_a_conta_incerta(site):
    site.resolve_apos = 1
    eventos = _rodar(_motor(core.MODO_ALERTA))
    assert site.gravou == [MENSAGEM] and _de(eventos, "intocada") == []
    assert [e[2] for e in _de(eventos, "alvo")] == ["executando", "interrompido"]
    assert [e[1] for e in _de(eventos, "erro")] == [resolvido.MENSAGENS[resolvido.RESOLVIDO]]


# ------------------------------------------------------------------ fora de report: como antes
def test_garga_manual_sem_report_nao_abre_aba(site):
    eventos = _rodar(_motor(core.MODO_ALERTA, alvos=("111",), contexto={}, report_url=""))
    assert site.gravou == [MENSAGEM, OBS] and site.abertas == [] and _de(eventos, "fim_ban")


def test_smurf_nao_abre_aba(site):
    eventos = _rodar(_motor(core.MODO_SMURF, alvos=("111",), contexto={}, report_url=""))
    assert site.gravou == [BAN] and site.abertas == [] and _de(eventos, "fim_ban")


# ------------------------------------------------------------------ aplicação da Análise: registro compartilhado
def _payload(**k):
    base = {"report_id": REPORT, "partida": "28066362", "motivo": "ANTIJOGO", "prova": "https://youtu.be/x",
            "descricao": "xingou", "motivo_id": "4", "reportante_id": "", "aplicavel": True, "nome": "Celso",
            "jogadores": [{"id": "111", "acao": 1}, {"id": "222", "acao": "ban"}]}
    base.update(k)
    return base


def _aplicar(payload):
    vistos = []
    aplicacao = ap.executar(payload, vistos.append, invisivel=False)
    aplicacao.thread.join(20)
    assert not aplicacao.thread.is_alive()
    return vistos


def _estado(conta):
    return RegistroAcoes().estado_de("toxi.punir", REPORT, [conta])


def test_todas_as_etapas_da_analise_levam_o_endereco_do_report():
    etapas = ap.montar_configs(_payload(alertar_reportante=True, reportante_id="555",
                                        jogadores=[{"id": "111", "acao": 1}, {"id": "222", "acao": "alerta"}]))
    assert len(etapas) >= 2 and [e["report_url"] for e in etapas] == [URL] * len(etapas)
    for etapa in etapas:
        motor = core.GargaEnforcer(fila_eventos=queue.Queue(), evento_login=None, **etapa)
        assert motor._ligada_a_report() and motor._dados_do_report() == (REPORT, URL)


@pytest.mark.parametrize("apos,esperado", [
    (0, ("falhou", "falhou", "falhou")),
    (1, ("feito", "falhou", "falhou")),
    (2, ("feito", "feito", "falhou")),
])
def test_registro_so_fica_feito_no_que_gravou_e_nada_vira_incerto_sem_clique(site, apos, esperado):
    site.resolve_apos = apos
    vistos = _aplicar(_payload())
    assert len(site.gravou) == apos
    assert (_estado("111"), _estado("222"), _estado(classico.CONTA_REPORT)) == esperado     # "falhou" = liberada
    assert not any(e[0] == "intocada" for e in vistos) and vistos[-1][0] == "erro"


def test_conta_ja_tocada_fica_incerta_e_as_outras_sao_liberadas(site):
    site.resolve_apos = 1
    _aplicar(_payload(jogadores=[{"id": "111", "acao": "alerta"}, {"id": "222", "acao": "alerta"}]))
    assert site.gravou == [MENSAGEM]
    assert (_estado("111"), _estado("222"), _estado(classico.CONTA_REPORT)) == ("incerto", "falhou", "falhou")


def test_sem_o_select_na_aba_nao_grava(site):
    """O texto parece pendente, mas a página não terminou de carregar: sem o select, é dúvida."""
    site.sem_select = True
    _parou_sem(_rodar(_motor(core.MODO_TOXICIDADE)), resolvido.DUVIDA)
    assert site.gravou == []
