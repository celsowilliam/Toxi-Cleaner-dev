"""Passo 8c: com `porta`, nenhum clique que grava sai fora dela; recusa ou falha para o motor sem repetir (186184).
Simulador em memória: nada abre navegador nem toca a GC."""
import ast
import inspect
import queue
import textwrap
import threading

import pytest

from modulos.garga import core

REPORT = "186184"
URL_REPORT = f"https://cx.gamersclub.com.br/admin/toxicidade/analisar/{REPORT}"
HISTORICO = "https://beta.gamersclub.com.br/historico"
GRAVAM = ("button.addPunishment", "form#formBanir", ".enviar-mensagem-btn", "button.addOBS", "Salvar")


class Site:
    """Uma aba: guarda a URL, a porta aberta no momento e cada clique que grava."""

    def __init__(self):
        self.url = "about:blank"
        self.dentro = False
        self.gravou = []            # (controle, url, dentro da porta)
        self.report = REPORT
        self.obs = ""
        self.resultado = "—"
        self.comentario = ""
        self.depois_de_gravar = lambda controle: None
        self.falha_ensaio = False
        self.falha_clique = False
        self.punicoes = []          # lista do admin: [id, nível]
        self.nivel = ""
        self.cartao_nao_entra = False

    # página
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
        if js == core.JS_LISTAR_PUNICOES:
            return list(self.punicoes)
        return True

    def inner_text(self, seletor, timeout=0):
        return (f"ANALISANDO REPORT ID {self.report} Resultado do Report {self.resultado} {self.comentario} "
                "Resultado da análise")

    def locator(self, seletor): return Loc(self, seletor)
    def get_by_role(self, papel, name="", **k): return Loc(self, name)
    def new_page(self): return Aba()                # aba da trava "report já resolvido" (aqui sempre pendente)


class Aba:
    url = "about:blank"

    def goto(self, url, **k): self.url = url
    def wait_for_timeout(self, ms): pass
    def close(self): pass
    def locator(self, seletor): return Loc(None, seletor)       # o select do resultado está na página

    def inner_text(self, seletor, timeout=0):
        return "\n".join([f"ANALISANDO REPORT ID: {REPORT}", "Resultado da analise:", "Salvar"])


class Loc:
    def __init__(self, site, nome):
        self.site, self.nome = site, nome

    first = property(lambda self: self)

    def count(self): return 0 if "Desbanir" in self.nome else 1
    def locator(self, seletor): return Loc(self.site, f"{self.nome} {seletor}")
    def wait_for(self, **k): pass
    def scroll_into_view_if_needed(self): pass
    def all_inner_texts(self): return ["Cartão 1"]
    def input_value(self): return self.site.comentario
    def inner_text(self, timeout=0): return self.site.obs if self.nome == core.SELETOR_OBS_LISTA else ""
    def select_option(self, label=None): self.site.resultado = label
    def fill(self, texto): self.site.comentario = texto

    def evaluate(self, js):
        if js == "node => node.click()":
            return self._gravar()
        if "options" in js:
            return self.site.resultado
        return []                   # partes do controle, para a trava

    def click(self, trial=False, timeout=0, no_wait_after=False):
        if trial:
            if self.site.falha_ensaio:
                raise RuntimeError("coberto")
            return
        self._gravar()
        if self.site.falha_clique:
            raise RuntimeError("tempo esgotado depois de disparar")

    def _gravar(self):
        if any(g in self.nome for g in GRAVAM):
            self.site.gravou.append((self.nome, self.site.url, self.site.dentro))
            if "addPunishment" in self.nome and not self.site.cartao_nao_entra:
                self.site.punicoes.append([str(len(self.site.punicoes) + 1), str(self.site.nivel)])
            self.site.depois_de_gravar(self.nome)


class Porta:
    """Faz o que a `Guarda` faz: confere a página, clica, assenta e confere de novo."""

    def __init__(self, site, recusa=()):
        self.site, self.recusa, self.chamadas, self.lidos = site, set(recusa), [], []

    def _passar(self, quem, esperado, ler, clicar, assentar):
        self.chamadas.append(quem)
        if quem in self.recusa:
            raise RuntimeError("recusada")
        self.lidos.append(ler())
        assert self.lidos[-1] == esperado
        self.site.dentro = True
        try:
            clicar()
        finally:
            self.site.dentro = False
        assentar()
        self.lidos.append(ler())
        assert self.lidos[-1] == esperado

    def conta(self, alvo_id, ler_id_da_pagina, clicar, assentar):
        self._passar(alvo_id, alvo_id, ler_id_da_pagina, clicar, assentar)

    def report(self, ler_numero_do_report, clicar, assentar):
        self._passar("report", REPORT, ler_numero_do_report, clicar, assentar)


RESULTADO = {"report_id": REPORT, "url": URL_REPORT, "resultado": "Cartão 1", "comentario": "Celso - toxicidade"}


@pytest.fixture(autouse=True)
def _isolar(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "update_local_score", lambda *a: (0, 0))
    monkeypatch.setattr(core.GargaEnforcer, "_historico_nuvem", lambda *a, **k: None)
    monkeypatch.setattr(core, "preparar_e_capturar_modal", lambda *a, **k: None)
    monkeypatch.setattr(core, "_enviar_drive", lambda caminho: "https://drive/print")
    monkeypatch.setattr(core, "PRINTS_DIR", str(tmp_path))


def _motor(modo, porta, alvos=("111", "222"), **k):
    base = dict(modo=modo, main_id="", smurfs_ids=list(alvos), obs_principal="", obs_smurfs="", admin_id="1",
                nivel_punicao="1 (x)", main_inativa=False, fila_eventos=queue.Queue(), evento_login=threading.Event(),
                invisivel=False, porta=porta, report_url=URL_REPORT, contexto={"report_id": REPORT})
    if modo not in core.MODOS_COM_PORTA:
        base.update(report_url="", contexto={})
    if modo == core.MODO_TOXICIDADE:
        base.update(nivel_por_alvo={"111": "1", "222": core.NIVEL_BAN}, prova="http://p", resultado_final=RESULTADO,
                    toxicidade={"descricao": "d", "motivo_id": "3", "reportante_id": "9", "partida_id": "5"})
    if modo == core.MODO_ALERTA:
        base.update(toxicidade={"nome": "x", "obs": "x", "assunto": "A", "texto": "T"})
    if modo == core.MODO_RESULTADO:
        base.update(smurfs_ids=[], toxicidade=RESULTADO)
    base.update(k)
    return core.GargaEnforcer(**base)


def _rodar(monkeypatch, motor, site):
    monkeypatch.setattr(motor, "_pagina", lambda: site)
    motor._ctx = site
    motor._executar_plano(None, motor._montar_plano() + motor._passo_resultado_final())


def _controles(site):
    return [g[0] for g in site.gravou]


# ------------------------------------------------------------------ caminho feliz
def test_toxicidade_cartao_ban_e_resultado_passam_pela_porta(monkeypatch):
    site = Site()
    porta = Porta(site)
    _rodar(monkeypatch, _motor(core.MODO_TOXICIDADE, porta), site)
    assert porta.chamadas == ["111", "222", "report"]
    assert _controles(site) == ["button.addPunishment", "form#formBanir button[type='submit']", "Salvar"]
    assert all(dentro for _, _, dentro in site.gravou)


def test_alerta_dois_cliques_na_mesma_passagem(monkeypatch):
    site = Site()
    porta = Porta(site)
    _rodar(monkeypatch, _motor(core.MODO_ALERTA, porta, alvos=("111",)), site)
    assert porta.chamadas == ["111"]
    assert _controles(site) == ["#enviarMensagem .enviar-mensagem-btn", "button.addOBS"]
    assert all(dentro for _, _, dentro in site.gravou)
    assert site.url.endswith("/player/111")


def _clique_que_estoura_depois_de_enviar(monkeypatch):
    """O clique do alerta sai e o Playwright dá TimeoutError mesmo assim (o caso real de 15/12)."""
    original = core._clicar_gravando

    def estoura(loc):
        original(loc)
        if "enviar-mensagem-btn" in loc.nome:
            raise TimeoutError("Locator.click: Timeout 1200ms exceeded.")

    monkeypatch.setattr(core, "_clicar_gravando", estoura)


def test_alerta_com_clique_que_estoura_segue_se_o_site_confirmou(monkeypatch):
    site = Site()
    _clique_que_estoura_depois_de_enviar(monkeypatch)
    monkeypatch.setattr(core, "_site_confirmou", lambda pagina, espera_ms=0: True)
    _rodar(monkeypatch, _motor(core.MODO_ALERTA, Porta(site), alvos=("111",)), site)
    assert _controles(site) == ["#enviarMensagem .enviar-mensagem-btn", "button.addOBS"]      # enviou e registrou o print


def test_alerta_com_clique_que_estoura_e_sem_confirmacao_para_sem_repetir(monkeypatch):
    site = Site()
    _clique_que_estoura_depois_de_enviar(monkeypatch)
    monkeypatch.setattr(core, "_site_confirmou", lambda pagina, espera_ms=0: False)
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, _motor(core.MODO_ALERTA, Porta(site), alvos=("111",)), site)
    assert _controles(site) == ["#enviarMensagem .enviar-mensagem-btn"]                    # um clique só, nada de observação


def test_site_confirmou_nunca_levanta():
    class Pagina:
        def locator(self, s): return self
        def wait_for(self, **k): raise TimeoutError("sem aviso")
    assert core._site_confirmou(Pagina(), 1) is False


def test_resultado_pela_porta(monkeypatch):
    site = Site()
    porta = Porta(site)
    _rodar(monkeypatch, _motor(core.MODO_RESULTADO, porta), site)
    assert porta.chamadas == ["report"] and site.gravou == [("Salvar", URL_REPORT, True)]


@pytest.mark.parametrize("modo", [core.MODO_TOXICIDADE, core.MODO_ALERTA, core.MODO_RESULTADO])
def test_sem_porta_grava_como_antes(monkeypatch, modo):
    site = Site()
    cliques = []
    monkeypatch.setattr(core, "_clicar_gravando", lambda loc: pytest.fail("caminho novo sem porta"))
    original = core._clicar
    monkeypatch.setattr(core, "_clicar", lambda loc: cliques.append(loc.nome) or original(loc))
    motor = _motor(modo, None)
    _rodar(monkeypatch, motor, site)
    assert motor.porta is None and site.gravou and motor._falhas == 0
    assert set(_controles(site)) <= set(cliques)


# ------------------------------------------------------------------ recusa e falha: para tudo
@pytest.mark.parametrize("recusa,gravados", [("111", 0), ("222", 1), ("report", 2)])
def test_recusa_para_o_motor(monkeypatch, recusa, gravados):
    site = Site()
    porta = Porta(site, recusa={recusa})
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, _motor(core.MODO_TOXICIDADE, porta), site)
    assert len(site.gravou) == gravados and porta.chamadas[-1] == recusa


@pytest.mark.parametrize("erro", [core.SessaoExpirada("u"), core.NavegadorFechado(), RuntimeError("x")])
@pytest.mark.parametrize("modo", [core.MODO_TOXICIDADE, core.MODO_ALERTA, core.MODO_RESULTADO])
def test_erro_depois_do_clique_nao_repete_nem_continua(monkeypatch, modo, erro):
    site = Site()
    porta = Porta(site)

    def cai(controle):
        raise erro

    site.depois_de_gravar = cai
    motor = _motor(modo, porta)
    monkeypatch.setattr(motor, "_relogin", lambda *a: pytest.fail("não pode refazer o passo"))
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, motor, site)
    assert len(site.gravou) == 1 and len(porta.chamadas) == 1


def test_sessao_expirada_ao_assentar_nao_refaz(monkeypatch):
    site = Site()
    porta = Porta(site)
    motor = _motor(core.MODO_TOXICIDADE, porta)
    original = motor._ir_para

    def ir(pagina, url):
        if site.gravou:
            raise core.SessaoExpirada(url)
        original(pagina, url)

    monkeypatch.setattr(motor, "_ir_para", ir)
    monkeypatch.setattr(motor, "_relogin", lambda *a: pytest.fail("não pode refazer o passo"))
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, motor, site)
    assert len(site.gravou) == 1


@pytest.mark.parametrize("comportamento", ["nada", "so_clica", "engole", "duas_vezes", "ordem"])
def test_porta_defeituosa_para_o_motor(monkeypatch, comportamento):
    site = Site()

    class Ruim:
        def conta(self, alvo, ler, clicar, assentar):
            if comportamento == "so_clica":
                clicar()
            elif comportamento == "engole":
                site.falha_clique = True
                try:
                    clicar()
                except RuntimeError:
                    pass
                assentar()
            elif comportamento == "duas_vezes":
                clicar()
                try:
                    clicar()
                except RuntimeError:
                    pass
                assentar()
            elif comportamento == "ordem":
                assentar()
                clicar()

    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, _motor(core.MODO_TOXICIDADE, Ruim()), site)
    assert len(site.gravou) <= 1


@pytest.mark.parametrize("modo", [core.MODO_TOXICIDADE, core.MODO_ALERTA])
def test_pagina_trocada_antes_do_clique_nao_grava(monkeypatch, modo):
    site = Site()

    class SemConferir:                       # mesmo uma porta que não confere: o motor relê antes de clicar
        def conta(self, alvo, ler, clicar, assentar):
            site.url = HISTORICO
            clicar()
            assentar()

    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, _motor(modo, SemConferir()), site)
    assert site.gravou == []


def test_report_trocado_antes_do_clique_nao_grava(monkeypatch):
    site = Site()

    class SemConferir:
        def report(self, ler, clicar, assentar):
            site.report = "186196"
            assert ler() == "186196"          # leitura ao vivo, não o número esperado
            clicar()
            assentar()

    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, _motor(core.MODO_RESULTADO, SemConferir()), site)
    assert site.gravou == []


def test_pagina_trocada_entre_mensagem_e_observacao(monkeypatch):
    site = Site()
    monkeypatch.setattr(core, "_enviar_drive", lambda c: "l")
    motor = _motor(core.MODO_ALERTA, Porta(site))
    original = motor._ir_para

    def ir(pagina, url):
        original(pagina, url)
        if "/admins/membros/view/" in url:
            site.url = "https://beta.gamersclub.com.br/admins/membros/view/999"

    monkeypatch.setattr(motor, "_ir_para", ir)
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, motor, site)
    assert _controles(site) == ["#enviarMensagem .enviar-mensagem-btn"]


def test_resultado_nao_confirmado_sobe_como_erro(monkeypatch):
    site = Site()
    motor = _motor(core.MODO_RESULTADO, Porta(site))
    monkeypatch.setattr(motor, "_resultado_gravado", lambda *a: False)
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, motor, site)
    assert len(site.gravou) == 1


# ------------------------------------------------------------------ run(): sobe como erro
def test_run_emite_erro_e_nao_fim(monkeypatch):
    import contextlib
    import playwright.sync_api as api

    site = Site()

    class TargetClosedError(Exception):       # o nome não pode transformar o aviso em "navegador fechado"
        pass

    class Recusa:
        def conta(self, *a):
            raise TargetClosedError("target closed")

    motor = _motor(core.MODO_ALERTA, Recusa())
    monkeypatch.setattr(api, "sync_playwright", lambda: contextlib.nullcontext())
    monkeypatch.setattr(core, "_tentar_reservar_navegador", lambda f: True)
    monkeypatch.setattr(core, "_liberar_navegador", lambda: None)
    monkeypatch.setattr(core, "_fechar", lambda c: None)
    monkeypatch.setattr(motor, "_abrir", lambda p, **k: site)
    monkeypatch.setattr(motor, "_pagina", lambda: site)
    motor.run()
    eventos = list(motor.fila.queue)
    assert [e for e in eventos if e[0] == "erro"][0][1].startswith("Gravação parada")
    assert not any(e[0] == "fim_ban" for e in eventos) and site.gravou == []


# ------------------------------------------------------------------ clique único e leitor
def test_clique_que_falha_depois_de_disparar_nao_repete():
    site = Site()
    site.falha_clique = True
    with pytest.raises(RuntimeError):
        core._clicar_gravando(Loc(site, "Salvar"))
    assert len(site.gravou) == 1


def test_botao_coberto_clica_uma_vez_pelo_js():
    site = Site()
    site.falha_ensaio = True
    core._clicar_gravando(Loc(site, "Salvar"))
    assert len(site.gravou) == 1


@pytest.mark.parametrize("url,esperado", [
    ("https://beta.gamersclub.com.br/player/111", "111"),
    ("https://beta.gamersclub.com.br/admins/membros/view/111/", "111"),
    ("https://gamersclub.com.br/player/111?x=1", "111"),
    (HISTORICO, None),
    ("https://beta.gamersclub.com.br/historico?id=/player/111", None),
    ("https://outro.com/player/111", None),
    ("https://beta.gamersclub.com.br/player/111/historico", None),
])
def test_id_do_perfil_aberto(url, esperado):
    site = Site()
    site.url = url
    assert core._id_do_perfil_aberto(site) == esperado


@pytest.mark.parametrize("modo", ["Modo novo", "", None])
def test_modo_sem_porta_recusa_a_porta(modo):
    with pytest.raises(ValueError):
        _motor(modo, object())


# ------------------------------------------------------------------ estático: nenhum clique novo escapa
def test_estatico_todo_clique_do_motor_esta_classificado():
    """Clique novo no GargaEnforcer quebra aqui: decida se grava (porta) ou só abre algo e atualize a lista."""
    arvore = ast.parse(textwrap.dedent(inspect.getsource(core.GargaEnforcer)))
    achados = []
    for metodo in arvore.body[0].body:
        if not isinstance(metodo, ast.FunctionDef):
            continue
        for n in ast.walk(metodo):
            if isinstance(n, ast.Name) and n.id in ("_clicar", "_clicar_gravando", "_submeter_punicao", "_enviar_cartao"):
                achados.append((metodo.name, n.id))
            if isinstance(n, ast.Attribute) and n.attr in ("click", "dblclick", "press", "tap", "dispatch_event",
                                                           "check", "keyboard", "mouse"):
                achados.append((metodo.name, "." + n.attr))
    assert sorted(achados) == sorted([
        ("_desbanir", "_clicar"),                                   # grava; só sem porta
        ("_desbanir_e_punir", "_clicar_gravando"), ("_desbanir_e_punir", "_enviar_cartao"),   # só dentro da porta
        ("_aplicar_ban", "_clicar"),                                # abre o formulário
        ("_aplicar_ban", "_clicar"), ("_aplicar_ban", "_clicar_gravando"),                  # sem / com porta
        ("_enviar_mensagem", "_clicar"),                            # envelope (abre)
        ("_enviar_mensagem", "_clicar"), ("_enviar_mensagem", "_clicar_gravando"),          # sem / com porta
        ("_registrar_print", "_clicar"),                            # aba de observações (abre)
        ("_registrar_print", "_clicar"), ("_registrar_print", "_clicar_gravando"),          # sem / com porta
        ("_lancar_observacao", "_clicar"),                          # aba de observações (abre)
        ("_lancar_observacao", "_clicar"), ("_lancar_observacao", "_clicar_gravando"),      # sem / com porta
        ("_salvar_resultado", "_clicar"), ("_salvar_resultado", "_clicar_gravando"),        # sem / com porta
        ("_salvar_resultado", "_clicar_gravando"),                  # Notificar report inválido (uma vez, antes do Salvar)
        ("_aplicar_punicao", "_submeter_punicao"), ("_aplicar_punicao", "_enviar_cartao"),
    ])


def test_mensagem_ja_enviada_nao_grava_a_observacao_fora_da_porta(monkeypatch):
    site = Site()
    motor = _motor(core.MODO_ALERTA, Porta(site), alvos=("111",))
    motor._mensagens_enviadas["111"] = "print.png"
    with pytest.raises(core.PortaParou):
        _rodar(monkeypatch, motor, site)
    assert site.gravou == []


def test_mensagens_da_porta_nunca_levam_id_do_jogador():
    """Regra E: o texto do PortaParou vai para o log."""
    import ast
    import inspect
    from modulos.garga import core
    textos = [no for no in ast.walk(ast.parse(inspect.getsource(core)))
              if isinstance(no, ast.Raise) and isinstance(no.exc, ast.Call)
              and getattr(no.exc.func, "id", "") == "PortaParou"]
    usados = {n.id for t in textos for v in ast.walk(t.exc) if isinstance(v, ast.FormattedValue)
              for n in ast.walk(v.value) if isinstance(n, ast.Name)}
    assert textos and usados <= {"quem", "type", "e"}
    assert 'quem = "report" if alvo is None else "jogador"' in inspect.getsource(core)


@pytest.mark.parametrize("com_porta", [True, False])
def test_alerta_sem_observacao_so_manda_a_mensagem(monkeypatch, com_porta):
    site = Site()
    motor = _motor(core.MODO_ALERTA, Porta(site) if com_porta else None, alvos=("111",))
    motor.toxicidade["sem_observacao"] = True
    monkeypatch.setattr(motor, "_registrar_print", lambda *a: pytest.fail("não pode gravar observação"))
    monkeypatch.setattr(core, "_enviar_drive", lambda *a: pytest.fail("não pode subir print"))
    _rodar(monkeypatch, motor, site)
    assert _controles(site) == ["#enviarMensagem .enviar-mensagem-btn"] and motor._mensagens_enviadas == {"111": ""}


@pytest.mark.parametrize("nao_entra", [True, False])
def test_cartao_so_conta_como_aplicado_se_aparecer_na_lista(monkeypatch, nao_entra):
    """O clique sai mas o site não registra: para tudo, sem ban no próximo jogador e sem gravar o Resultado."""
    site = Site()
    site.cartao_nao_entra = nao_entra
    porta = Porta(site)
    motor = _motor(core.MODO_TOXICIDADE, porta)
    if nao_entra:
        with pytest.raises(core.PortaParou):
            _rodar(monkeypatch, motor, site)
        assert porta.chamadas == ["111"] and _controles(site) == ["button.addPunishment"]
    else:
        _rodar(monkeypatch, motor, site)
        assert porta.chamadas == ["111", "222", "report"]


def test_cartao_sem_denunciante_usa_o_admin(monkeypatch):
    motor = _motor(core.MODO_TOXICIDADE, Porta(Site()), alvos=("111",), nivel_por_alvo={"111": "1"},
                   toxicidade={"descricao": "d", "motivo_id": "3", "reportante_id": "", "partida_id": "5"})
    assert motor._montar_plano()[0][1][0]["reporters"] == "1"
