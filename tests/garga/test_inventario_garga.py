"""Inventário antes do app único (Fase 0, tarefa 3): itens do Garga que ainda não tinham teste CONTRA AMOSTRA REAL.

As amostras são as de `tests/fixtures/gc_real/` (páginas e JSON como a GC entrega, só com dados pessoais trocados;
ver o LEIAME dela). O Edge é aberto sem janela, sem perfil, sem rede e sem login: só recebe o HTML de arquivo.

Itens que JÁ tinham teste (não repetidos aqui):
- 8  (prova de alvo só pelo caminho, com o ID inteiro): tests/garga/test_alvo_certo.py (`test_url_precisa_ter_o_id_inteiro_do_alvo`,
     `test_id_na_query_ou_no_fragmento_nao_prova_o_alvo`, `test_redirecionamento_para_id_parecido_nao_passa`).
- 12 (principal e smurf iguais abortam; Steam do EMAC igual ao pedido): test_alvo_certo.py
     (`test_principal_e_smurf_que_viram_a_mesma_conta_abortam`, `test_painel_que_mostra_outro_steam_aborta`, `test_emac_de_outro_steam_nao_preenche_o_jogador`).
- 19 (relogin não repete ação): test_alvo_certo.py (`test_relogin_no_meio_da_inversao_nao_desbane_de_novo`,
     `test_relogin_depois_do_envio_nao_reenvia_a_mensagem`).
- 20 (duplicatas em smurfs_ids): test_alvo_certo.py (`test_id_repetido_e_punido_uma_vez_so`).
- 11 com dados sintéticos (qtd, mês explícito): test_painel_smurf_partidas.py. Aqui entram as versões com a resposta real.
"""
import json
import os
import re
from datetime import datetime

import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import contas, partidas

AQUI = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.normpath(os.path.join(AQUI, "..", "fixtures", "gc_real"))
GC = "9000000"                  # ID da GC do jogador nas amostras anonimizadas
STEAM = "76561198000000001"     # o Steam64 falso do mesmo jogador
HOJE = datetime(2026, 11, 26)   # dia da captura (datas das amostras deslocadas +6 dias e 7h41): o mês atual era 2026-11 (sem partidas), com 2026-10 e 2026-09 na janela

pytestmark = pytest.mark.skipif(not os.path.isdir(REAL), reason="amostras reais anonimizadas ausentes")


def _ler(nome):
    with open(os.path.join(REAL, nome), encoding="utf-8") as f:
        return f.read()


def _json(nome):
    return json.loads(_ler(nome))


# ------------------------------------------------------------------ partidas: resposta real do lobby-results
class _Resposta:
    def __init__(self, url, corpo, status=200):
        self.url, self.status, self._corpo = url, status, corpo

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        return self._corpo


class _PaginaLobby:
    """`pagina.context.request.get` que serve as respostas REAIS por mês. Sem o mês no endereço, 404 (como a GC)."""

    def __init__(self, por_mes, mes_atual):
        self.por_mes, self.mes_atual, self.pedidos = por_mes, mes_atual, []
        self.context = self
        self.request = self

    def get(self, url, timeout=None):
        self.pedidos.append(url)
        m = re.search(r"/lobby-results/(\d+)(?:/(\d{4}-\d{2}))?$", url)
        if not m or m.group(2) is None:
            return _Resposta(url, None, 404)                    # a GC não responde a rota sem mês
        mes = m.group(2)
        corpo = self.por_mes.get(mes) or {"success": True, "message": None, "filters": [], "lista": []}
        return _Resposta(url, corpo)


def _por_mes_real():
    por_mes = dict(_json("admin_lobby_results_3_meses.json"))      # {"2026-10": resposta, "2026-09": ..., "2025-10": ...}
    por_mes["2026-11"] = _json("admin_lobby_results_mes_vazio.json")    # o mês atual da captura: sem partidas, mas com o filters
    return por_mes


def test_partidas_reais_inicio_e_fim_nao_trocados_e_so_a_janela():
    """Inventário item 11 - `created_at` é o início (minuto) e `created_atp` é o fim (segundo); `lobby-results` dá 404 sem o
    mês; só os meses da janela que o `filters` diz ter partida são pedidos. Sem isso (início e fim trocados, rota sem mês
    ou todos os meses do `filters`) a duração sairia negativa, o pedido viria 404 ou iria buscar 2025-10 fora da janela."""
    pg = _PaginaLobby(_por_mes_real(), "2026-11")
    lista = partidas.ler_partidas(pg, GC, meses=3, hoje=HOJE)

    pedidos = [re.search(r"/lobby-results/\d+/(\d{4}-\d{2})$", u).group(1) for u in pg.pedidos]
    assert pedidos == ["2026-11", "2026-10", "2026-09"]                  # mês atual explícito primeiro; 2025-10 fica fora da janela
    assert len(lista) == 21                                              # 20 em 2026-10 + 1 em 2026-09 (o 'qtd' do filters)
    assert all(set(p) == {"id", "inicio", "fim", "mapa", "placar", "status"} for p in lista)
    assert all(p["id"].isdigit() and p["inicio"].endswith(":00") and p["fim"] for p in lista)   # início só com minuto
    assert any(not p["fim"].endswith(":00") for p in lista)                                     # fim com precisão de segundo
    minutos = [(datetime.fromisoformat(p["fim"]) - datetime.fromisoformat(p["inicio"])).total_seconds() / 60 for p in lista]
    assert all(10 <= m <= 120 for m in minutos), minutos                  # partida real: de ~22 a ~68 min; troca daria negativo
    assert lista == sorted(lista, key=lambda p: (p["inicio"], p["id"]))
    texto = json.dumps(lista)
    assert "Capitao" not in texto and "Time A" not in texto               # nada de terceiros (capitães e times) sai daqui


def test_partidas_reais_lista_cortada_nao_vira_resposta_parcial():
    """Inventário item 11 - lista parcial falha pelo `qtd`. O `filters` real traz o `qtd` do mês (20 em 2026-10); se a
    resposta vier com menos partidas, a leitura falha em vez de devolver 19 e dizer 'não se cruzam' sem ter olhado tudo.
    Sem a conferência, a lista cortada seria aceita como completa."""
    por_mes = _por_mes_real()
    filtros = {f["dateValue"]: f["qtd"] for f in por_mes["2026-11"]["filters"]}
    assert filtros["2026-10"] == "20" and len(por_mes["2026-10"]["lista"]) == 20      # o campo existe na resposta real
    por_mes["2026-10"] = {**por_mes["2026-10"], "lista": por_mes["2026-10"]["lista"][:-1]}
    with pytest.raises(partidas.Falha, match="lista_incompleta"):
        partidas.ler_partidas(_PaginaLobby(por_mes, "2026-11"), GC, meses=3, hoje=HOJE)


# ------------------------------------------------------------------ admin do membro: o HTML real, num Edge limpo
@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        b = pw.chromium.launch(channel="msedge", headless=True)
    except Exception:
        pw.stop()
        pytest.skip("Edge não disponível para testar os JS")
    yield b
    b.close()
    pw.stop()


def _pagina(navegador, html):
    pg = navegador.new_page()
    pg.set_content(html)
    return pg


def _com_link_antes(html, steam):
    """Põe um link de Steam de OUTRA conta antes de tudo na página (como uma observação ou lista faria)."""
    link = f'<a href="https://steamcommunity.com/profiles/{steam}">outra conta</a>'
    return re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + link, html, count=1)


def test_steam_do_membro_real_so_do_campo_de_dados_e_nao_do_primeiro_link(navegador):
    """Inventário item 12 - o Steam64 do membro vem só do campo de dados do admin (`p.form-control-static`), não do primeiro
    link Steam da página, que pode ser de uma observação ou lista de OUTRA conta. Sem a restrição ao campo, o link posto
    antes tomaria o lugar e a ficha seria da conta errada."""
    html = _ler("admin_membro_inicial.html")
    assert _pagina(navegador, html).evaluate(contas.JS_STEAMS_DO_MEMBRO) == [STEAM]
    intruso = "76561198000000009"
    sujo = _com_link_antes(html, intruso)
    assert intruso in sujo
    pg = _pagina(navegador, sujo)
    assert pg.evaluate("() => document.querySelector('a[href*=\"steamcommunity.com/profiles/\"]').href").endswith(intruso)
    assert pg.evaluate(contas.JS_STEAMS_DO_MEMBRO) == [STEAM]            # o link intruso é o PRIMEIRO da página, e não vale


class _AdminRealEPerfil:
    """Página para `resolver_steam`: o campo de dados do admin é lido no HTML REAL (Edge); o perfil público responde o que
    o teste mandar (outra página, que o resolver abre depois de `_abrir`)."""

    def __init__(self, admin_real, perfil):
        self.admin_real, self.perfil = admin_real, perfil

    def evaluate(self, js, arg=None):
        if js is contas.JS_STEAMS_DO_MEMBRO:
            return self.admin_real.evaluate(js)
        if js is contas.JS_PERFIL_PUBLICO:
            return self.perfil if not hasattr(self.perfil, "evaluate") else self.perfil.evaluate(js)
        raise AssertionError("JS inesperado")


def _com_segunda_conta_no_campo(html):
    return re.sub(r'(<p class="form-control-static">)', lambda m: '<p class="form-control-static">'
                  '<a href="https://steamcommunity.com/profiles/76561198000000002">segunda</a></p>' + m.group(1), html, count=1)


def test_resolver_steam_no_admin_real_unico_vale_e_ambiguo_sem_prova_nao_escolhe(navegador, monkeypatch):
    """Inventário item 12 - `resolver_steam` devolve o Steam do campo de dados do admin quando há exatamente um; com dois e
    sem prova no perfil público, falha `steam_ambiguo` em vez de escolher o primeiro. Sem isso, um cadastro com duas contas
    viraria a primeira que aparecesse. O campo é lido no HTML real do admin (a navegação é trocada por nada)."""
    monkeypatch.setattr(contas, "_abrir", lambda pagina, url, alvo: None)
    html = _ler("admin_membro_inicial.html")
    sem_prova = {"steam": "", "lobby": None}
    assert contas.resolver_steam(_AdminRealEPerfil(_pagina(navegador, html), sem_prova), GC) == STEAM
    dois = _com_segunda_conta_no_campo(html)
    assert "76561198000000002" in dois
    with pytest.raises(contas.Falha, match="steam_ambiguo"):
        contas.resolver_steam(_AdminRealEPerfil(_pagina(navegador, dois), sem_prova), GC)


_PERFIL_COM_LINK_SOLTO = ('<html><body><a href="https://steamcommunity.com/profiles/76561198000000009">amigo</a></body></html>')
_PERFIL_DO_DONO = ('<html><body><a href="https://steamcommunity.com/profiles/76561198000000009">amigo</a>'
                   '<a class="steam-link" href="https://steamcommunity.com/profiles/76561198000000001">dono</a></body></html>')


def test_resolver_steam_ambiguo_nao_aceita_primeiro_link_solto_do_perfil_publico(navegador, monkeypatch):
    """Inventário item 12 (bug achado na Fase 0, corrigido) - com o admin ambíguo e um perfil sem `a.steam-link` mas com
    um link de OUTRA conta primeiro, o resolver falha `steam_ambiguo`. Antes, o perfil público devolvia esse link solto
    (Steam errado, sem conferência) em vez de falhar."""
    monkeypatch.setattr(contas, "_abrir", lambda pagina, url, alvo: None)
    dois = _com_segunda_conta_no_campo(_ler("admin_membro_inicial.html"))
    perfil = _pagina(navegador, _PERFIL_COM_LINK_SOLTO)
    with pytest.raises(contas.Falha, match="steam_ambiguo"):
        contas.resolver_steam(_AdminRealEPerfil(_pagina(navegador, dois), perfil), GC)


def test_resolver_steam_ambiguo_nem_o_link_do_dono_do_perfil_desempata(navegador, monkeypatch):
    """Inventário item 12 - na dúvida entre 2 Steams do admin, o resolver falha fechado MESMO que o perfil público mostre
    o link do dono com um deles. Sem o `steam_ambiguo` propagando (como o `login`), o perfil público escolheria sozinho
    entre as duas contas."""
    monkeypatch.setattr(contas, "_abrir", lambda pagina, url, alvo: None)
    dois = _com_segunda_conta_no_campo(_ler("admin_membro_inicial.html"))
    perfil = _pagina(navegador, _PERFIL_DO_DONO)
    with pytest.raises(contas.Falha, match="steam_ambiguo"):
        contas.resolver_steam(_AdminRealEPerfil(_pagina(navegador, dois), perfil), GC)


def test_resolver_steam_sem_steam_no_admin_usa_so_o_link_do_dono_nunca_o_solto(navegador, monkeypatch):
    """Inventário item 12 - sem Steam no admin, o reserva é o perfil público, mas só o link do dono (`a.steam-link`). Um
    link solto de outra conta (amigo, lista) não vale: falha `steam_nao_encontrado`. Sem o `steam` estrito no JS, o
    primeiro link da página viraria o Steam da conta."""
    monkeypatch.setattr(contas, "_abrir", lambda pagina, url, alvo: None)
    sem_steam = _pagina(navegador, "<html><body><p>cadastro sem campo de Steam</p></body></html>")
    with pytest.raises(contas.Falha, match="steam_nao_encontrado"):
        contas.resolver_steam(_AdminRealEPerfil(sem_steam, _pagina(navegador, _PERFIL_COM_LINK_SOLTO)), GC)
    outra = _pagina(navegador, "<html><body><p>cadastro sem campo de Steam</p></body></html>")
    assert contas.resolver_steam(_AdminRealEPerfil(outra, _pagina(navegador, _PERFIL_DO_DONO)), GC) == STEAM


def test_cadastro_do_admin_e_lido_antes_de_abrir_as_abas(navegador, monkeypatch):
    """Inventário item 11 - no HTML real, depois de abrir as abas de leitura o cadastro (Perfil) fica oculto: o mesmo JS que
    dá 'Conta criada em' e horas na página inicial devolve vazio com as abas abertas. `_ler_admin` precisa ler o cadastro
    ANTES de clicar nas abas; se alguém inverter a ordem, a ficha perde criação e horas sem erro nenhum."""
    inicial = _pagina(navegador, _ler("admin_membro_inicial.html")).evaluate(contas.JS_ADMIN_CONTA)
    abertas = _pagina(navegador, _ler("admin_membro_abas_abertas.html")).evaluate(contas.JS_ADMIN_CONTA)
    assert inicial["membro_desde"] and inicial["horas_steam"]
    assert abertas["membro_desde"] == "" and abertas["horas_steam"] == ""       # o fato do site que a ordem protege

    class Falsa:
        def __init__(self):
            self.clicou = False

        def evaluate(self, js, arg=None):
            if "a.click()" in js:
                self.clicou = True
                return None
            if js is contas.JS_ADMIN_CONTA:
                return abertas if self.clicou else inicial
            if js is contas.JS_PERIODOS:
                return ["10/2026 - 20 partidas jogadas"]
            raise AssertionError("JS inesperado")

        def wait_for_timeout(self, ms):
            pass

    monkeypatch.setattr(contas, "_abrir", lambda pagina, url, alvo: None)
    monkeypatch.setattr(contas, "_esperar_linhas", lambda pagina, seletor: [])
    erros = {}
    admin = contas._ler_admin(Falsa(), STEAM, GC, erros)
    assert admin["membro_desde"] == inicial["membro_desde"] and admin["horas_steam"] == inicial["horas_steam"]
    assert erros == {} and admin["partidas_por_mes"] == [{"mes": "10/2026", "partidas": 20}]


# ------------------------------------------------------------------ ban e punições: amostras reais (anonimizadas) com histórico
def _admin_lido(navegador, nome):
    """Lê a página do membro (com as abas abertas) com os JS e leitores de verdade; devolve (ban, punições, observações)."""
    pg = _pagina(navegador, _ler(nome))
    dados = pg.evaluate(contas.JS_ADMIN_CONTA)
    assert pg.evaluate(contas.JS_STEAMS_DO_MEMBRO) == [STEAM]
    pun = pg.evaluate(contas._LINHAS, contas.SEL_PUNICOES)
    obs = pg.evaluate(contas._LINHAS, contas.SEL_OBS)
    return (contas.ban_do_admin(dados), contas.punicoes_das_linhas(pun or []), contas.observacoes_das_linhas(obs or []))


def test_ban_por_toxicidade_com_punicoes_na_conta(navegador):
    """Amostra real: banido por toxicidade E com 2 punições (as duas com o ID de quem aplicou e a partida). O leitor tem de
    ver o ban pelo alerta do topo e as 2 linhas da tabela, sem confundir a linha "Detalhes" com punição."""
    ban, pun, obs = _admin_lido(navegador, "admin_membro_ban_e_cartao.html")
    assert ban == {"banido": True, "ja_foi_banido": True, "motivo_ban": "Comportamento Tóxico", "motivo_tipo": "Toxicidade"}
    assert [(p["motivo"], p["nivel"], p["rep"]) for p in pun] == [("Mau uso do chat (voice)", "5", "15"),
                                                                   ("Discurso de ódio", "3", "30")]
    assert all(p["id"].isdigit() and p["por"].isdigit() and p["partida"].isdigit() for p in pun)
    assert len(obs) == 1 and obs[0]["data"]


def test_so_banido_por_toxicidade_sem_punicao_na_tabela(navegador):
    """Amostra real: banido por toxicidade e a tabela de punições vazia. O ban vem só do alerta, e a lista vazia não é erro."""
    ban, pun, _ = _admin_lido(navegador, "admin_membro_so_ban.html")
    assert ban["banido"] is True and ban["motivo_tipo"] == "Toxicidade"
    assert pun == []


def test_so_punido_nao_vira_banido(navegador):
    """Amostra real: punido (antijogo) mas NÃO banido. Uma punição na tabela não pode acender o ban."""
    ban, pun, _ = _admin_lido(navegador, "admin_membro_so_punido.html")
    assert ban == {"banido": False, "ja_foi_banido": False, "motivo_ban": "", "motivo_tipo": ""}
    assert [(p["motivo"], p["nivel"]) for p in pun] == [("Antijogo", "1")]


def test_ban_nao_aparece_se_o_alerta_some(navegador):
    """O ban só existe no alerta do topo. Sem ele (tirado da amostra), o leitor tem de dizer 'não banido': prova de que o
    teste do ban lê mesmo o alerta e não outra coisa da página."""
    html = re.sub(r'<div[^>]*class="[^"]*\balert\b[^"]*"[^>]*>.*?BANIDO.*?</div>', "", _ler("admin_membro_so_ban.html"),
                  count=1, flags=re.S)
    assert "BANIDO" not in html
    pg = _pagina(navegador, html)
    assert contas.ban_do_admin(pg.evaluate(contas.JS_ADMIN_CONTA))["banido"] is False


# ------------------------------------------------------------------ checagem automática de privacidade das amostras
_MARCAS = ("logitech", "razer", "steelseries", "wooting", "hyperx", "redragon", "corsair", "zowie", "glorious", "artisan", "tcl ",
           "kz ", "akko", "keychron", "rog ", "benq", "viewsonic", "aoc ", "xiaomi")
_FALSO_7 = re.compile(r"^(9000|9100|5000|3000)\d{3}$")


def _arquivos_reais():
    return sorted(n for n in os.listdir(REAL) if n.endswith((".html", ".json")))


def _achados_de_privacidade():
    """Procura nas amostras de gc_real (todas): número de 7+ dígitos que não seja falso (9000xxx, 9100xxx, 5000xxx, 3000xxx),
    link de partida/jogador/Steam com ID real, e-mail e IP fora da faixa falsa, e marca de periférico. Se uma amostra nova
    vier com dado real, o teste abaixo a reprova."""
    achados = []
    for nome in _arquivos_reais():
        t = _ler(nome)
        tl = t.lower()
        for x in set(re.findall(r"(?<![\d.])\d{7,}(?![\d.])", t)):
            if not (_FALSO_7.match(x) or x == "1000001" or x.startswith("7656119800") or re.fullmatch(r"0{6,}\d*", x)):
                achados.append((nome, "numero 7+ digitos", x[:3] + "…"))
        for x in re.findall(r"/lobby/match/(\w+)", t):
            if not re.fullmatch(r"5000\d{3}", x):
                achados.append((nome, "link de partida real", x[:3] + "…"))
        for x in re.findall(r"/player/(\w+)", t):
            if not re.fullmatch(r"(9000|9100)\d{3}", x):
                achados.append((nome, "link de jogador real", x[:3] + "…"))
        for x in re.findall(r"steamcommunity\.com/profiles/(\w+)", t):
            if not x.startswith("7656119800"):
                achados.append((nome, "link Steam real", x[:3] + "…"))
        for x in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t):
            if not x.endswith("@exemplo.test"):
                achados.append((nome, "e-mail real", x[:2] + "…"))
        for x in re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", t):
            if not x.startswith("203.0.113.") and all(int(p) <= 255 for p in x.split(".")) and not x.startswith(("0.", "127.", "255.")):
                achados.append((nome, "IP fora da faixa falsa", x[:3] + "…"))
        for m in _MARCAS:
            if m in tl:
                achados.append((nome, "marca de periférico", m))
    return achados


def test_amostras_reais_sem_dado_pessoal_nem_id_real():
    assert _achados_de_privacidade() == []


def test_checagem_de_privacidade_pega_dado_real(monkeypatch):
    """A checagem acima não pode ser cega: com uma amostra que traga ID de partida real, marca de mouse, e-mail e Steam
    reais, ela tem de reprovar."""
    sujo = ('<a href="/lobby/match/28123456">x</a> Logitech G Pro maria@gmail.com '
            '<a href="https://steamcommunity.com/profiles/76561198123456789">s</a> 28123456')
    monkeypatch.setattr(os, "listdir", lambda _: ["sujo.html"])
    monkeypatch.setitem(globals(), "_ler", lambda nome: sujo)
    texto = str(_achados_de_privacidade())
    for tipo in ("numero 7+ digitos", "link de partida real", "link Steam real", "e-mail real", "marca de periférico"):
        assert tipo in texto


# ------------------------------------------------------------------ caso 186184 no Playwright (motor do Garga): cada ação real
# Pedido do Cyber: a proteção "só age na página do alvo; na dúvida, para sem gravar" precisa de teste em CADA caminho de ação real.
# Já cobertos em tests/garga/test_alvo_certo.py:
#   - gravar o resultado no CX: `GargaEnforcer._salvar_resultado` (test_resultado_nao_grava_na_pagina_de_outro_report,
#     test_resultado_nao_grava_se_a_pagina_nao_mostra_o_numero, test_resultado_nao_clica_em_salvar_se_a_pagina_mudou_depois_de_preencher,
#     test_confirmacao_nao_vale_na_pagina_de_outro_report): o cabeçalho "ANALISANDO REPORT ID n" tem de ser o pedido;
#   - o ID inteiro na URL: `core._url_e_do_alvo` / `GargaEnforcer._ir_para`;
#   - o Steam que o EMAC mostra: `_resolver_ids_steam`;
#   - marcar Sim/Não no EMAC: test_painel_smurf_agilidade.py (`categorizar.marcar_na_pagina`: linha única com os dois Steam e botão exato).
# Aqui entram os caminhos que só tinham a prova indireta: banir, desbanir, alertar (mensagem), observação e punir (cartão).
class _PaginaQueCaiEmOutroJogador:
    """Página que, apesar do pedido, termina no perfil de OUTRO jogador (ID que começa igual). Anota tudo que o robô tentar
    fazer nela (localizar, clicar, preencher, executar script): o esperado é não anotar nada."""

    def __init__(self, url):
        self.url, self.tentativas = url, []

    def goto(self, *a, **k):
        pass

    def wait_for_timeout(self, ms):
        pass

    def __getattr__(self, nome):
        def anota(*a, **k):
            self.tentativas.append(nome)
            return self
        return anota


_ACOES_REAIS = [
    ("desbanir", {"tipo": "desbanir"}),
    ("ban", {"tipo": "ban", "motivo": "x", "nota": "x"}),
    ("mensagem", {"tipo": "mensagem", "assunto": "x", "texto": "x"}),
    ("observacao", {"tipo": "observacao", "texto": "x"}),
    ("punicao", {"tipo": "cartao", "motivo": "x", "nota": "x", "nivel": "2"}),
]


def _motor_inventario():
    import queue
    import threading
    return core.GargaEnforcer(modo=core.MODO_SMURF, main_id="9000000", smurfs_ids=[], obs_principal="", obs_smurfs="",
                              admin_id="1", nivel_punicao="2 (x)", main_inativa=False, fila_eventos=queue.Queue(),
                              evento_login=threading.Event(), invisivel=False)


def _executa(monkeypatch, acao, protecao=True):
    m = _motor_inventario()
    pg = _PaginaQueCaiEmOutroJogador("https://gamersclub.com.br/player/90000009")      # alvo é 9000000: ID parecido, outra pessoa
    monkeypatch.setattr(m, "_pagina", lambda: pg)
    monkeypatch.setattr(core, "_estado_sync", lambda p: ("jogador", "perfil", ""))
    if not protecao:
        monkeypatch.setattr(core, "_url_e_do_alvo", lambda *a, **k: True)
    info = {"registro": "Smurf", "status": "Banida", "historico": False, "conta": "smurf", "acao": acao["tipo"]}
    try:
        resultado = m._executar_alvo("9000000", [acao], info, 1, 1)
    except Exception as e:
        resultado = ("excecao", type(e).__name__)
    return pg, resultado


@pytest.mark.parametrize("nome,acao", _ACOES_REAIS)
def test_acao_real_nao_toca_na_pagina_de_outro_jogador(monkeypatch, nome, acao):
    """Caso 186184 no motor Playwright: o robô é mandado ao jogador 9000000 e a página termina no 90000009. Em NENHUM caminho de
    ação real (banir, desbanir, alertar, observação, punir) ele pode localizar, clicar ou preencher algo, nem dar a ação por feita."""
    pg, resultado = _executa(monkeypatch, acao)
    assert pg.tentativas == [], (nome, pg.tentativas)
    assert resultado is not None and resultado[0] == "falhou"      # parou: não registrou, não contou como feito


@pytest.mark.parametrize("nome,acao", _ACOES_REAIS)
def test_sensor_da_pagina_pega_a_acao_se_a_prova_de_alvo_for_tirada(monkeypatch, nome, acao):
    """Prova de que o teste acima não é cego: sem `_url_e_do_alvo` (a proteção), o mesmo cenário faz o robô mexer na página."""
    pg, _ = _executa(monkeypatch, acao, protecao=False)
    assert pg.tentativas, nome


# ------------------------------------------------------------------ placar_corrigir: toda correção fica em auditoria_equipe
def _sql_placar_corrigir():
    base = os.path.normpath(os.path.join(AQUI, "..", "..", "docs", "core", "migrations", "0005_placar_corrigir.sql"))
    with open(base, encoding="utf-8") as f:
        sql = f.read()
    i = sql.index("create or replace function public.placar_corrigir")
    return sql[i:sql.index("end $$;", i)]


def _auditoria_ok(corpo):
    """A função lê o valor ANTIGO (com trava de linha), grava o novo e só então registra em auditoria_equipe, antes do retorno."""
    try:
        i_le = corpo.index("for update")
        i_grava = corpo.index("insert into public.placar_dia")
        i_aud = corpo.index("insert into public.auditoria_equipe")
        i_ok = corpo.rindex("'ok', true")
    except ValueError:
        return False
    registro = corpo[i_aud:i_ok]
    return (i_le < i_grava < i_aud < i_ok and "'placar_corrigir'" in registro
            and all(f"'{k}'" in registro for k in ("gcid", "nome", "dia", "de", "para", "diminuiu"))
            and "p_codigo" not in registro)


def test_placar_corrigir_grava_auditoria_com_quem_gcid_de_para_e_quando():
    corpo = _sql_placar_corrigir()
    assert _auditoria_ok(corpo)
    assert "alter table" not in corpo.lower() and "drop " not in corpo.lower()


def test_checagem_da_auditoria_reprova_a_funcao_sem_o_registro():
    corpo = _sql_placar_corrigir()
    sem = corpo[:corpo.index("insert into public.auditoria_equipe")] + corpo[corpo.rindex("return jsonb_build_object('ok', true"):]
    assert not _auditoria_ok(sem)
    assert not _auditoria_ok(corpo.replace("for update", ""))
    assert not _auditoria_ok(corpo.replace("'diminuiu'", "'x'"))


def test_cliente_nao_manda_o_valor_antigo_nem_o_codigo_na_correcao():
    """O 'de' vem do servidor (o que estava na linha), não de quem corrige: o cliente manda só o dia e o novo valor."""
    from toxigarga_core.history.equipe import ClienteEquipe
    chamadas = []
    cli = ClienteEquipe.__new__(ClienteEquipe)
    cli._rpc = lambda nome, admin=True, **k: chamadas.append((nome, k)) or {"smurfs": 1, "principais": 2}
    assert cli.placar_corrigir("2026-11-22", 1, 2) == {"smurfs": 1, "principais": 2}
    assert chamadas == [("placar_corrigir", {"p_dia": "2026-11-22", "p_smurfs": 1, "p_principais": 2})]
