"""B4: leitura ao vivo do report e o caminho `toxi.resultado`, com o motor DE VERDADE e navegador falso. IDs falsos;
nada na GC."""
import ast
import contextlib
import json
import os

import playwright.sync_api
import pytest

from app_unico import caminho_novo
from app_unico import caminho_resultado as cr
from app_unico import leitura_report as lr
from app_unico.acoes_fluxo import TEXTO_CONFIRMACAO, Fluxo
from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as casos
from app_unico.secoes.report_vivo import api as vivo
from app_unico.tokens import Tokens
from modulos.garga import core
from toxigarga_core.acoes import classico, donos
from toxigarga_core.acoes.registro import RegistroAcoes
from tests.garga import test_porta_8c as porta_testes
from tests.garga.test_porta_8c import REPORT, Site

DADOS = {"staff": "Celso", "obs": "sem prova"}
JOGADORES = [{"id": "111", "nick": "um"}, {"id": "222", "nick": "dois"}]


def item(numero=REPORT, grupo="aprovados", jogadores=JOGADORES, data="29/11/2026"):
    return {"id": numero, "grupo": grupo, "data_report": data,
            "registro": {"jogadores": [dict(j) for j in jogadores]}}


def pagina(numero=REPORT, situacao="pendente", jogadores=JOGADORES, **dados):
    base = {"jogadores": [dict(j) for j in jogadores], "perfil_reportante": "999", "nick_reportante": "",
            "tipo_report": "Chat", "modo_jogo": "5v5", "id_partida": "5", "descricao": "d",
            "provas": "gamersclub.com.br/highlight/1", "email_reportante": "x@exemplo.test"}
    return lr.Pagina(numero, situacao, {**base, **dados})


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    estado = {"itens": [item()], "pagina": pagina(), "lidas": []}
    casos.definir_fontes(itens=lambda: estado["itens"])

    def ler(numero):
        estado["lidas"].append(numero)
        return estado["pagina"]

    monkeypatch.setattr(lr, "_leitor", ler)
    site = Site()
    for nome, valor in (("_tentar_reservar_navegador", lambda f: True), ("_liberar_navegador", lambda: None),
                        ("_fechar", lambda c: None), ("load_history", lambda: []), ("save_history", lambda d: None),
                        ("update_local_score", lambda *a: (0, 0))):
        monkeypatch.setattr(core, nome, valor)
    monkeypatch.setattr(core.GargaEnforcer, "_historico_nuvem", lambda *a, **k: None)
    monkeypatch.setattr(core.GargaEnforcer, "_abrir", lambda self, p, **k: site)
    monkeypatch.setattr(core.GargaEnforcer, "_pagina", lambda self: site)
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: contextlib.nullcontext())
    monkeypatch.setattr(caminho_novo, "_admin", lambda: "42")
    RegistroAcoes().definir_dono(cr.TIPO, donos.NOVO)
    estado["site"] = site
    yield estado
    casos.definir_fontes(itens=None)


def corpo(**troca):
    return {"tipo": cr.TIPO, "caso": casos._caso_id(REPORT), "decisao": "invalido", "letras": ["A", "B"],
            "dados": dict(DADOS), **troca}


def executar(entre=lambda: None, fluxo=None, **troca):
    tokens = Tokens() if fluxo is None else fluxo.tokens
    fluxo = fluxo or Fluxo(tokens, cr.CAMINHOS, RegistroAcoes)
    c = corpo(**troca)
    saida = fluxo.preparar(c)
    if saida.get("bloqueado"):
        return saida
    ident = tokens.validar(saida["token"], "acao", consumir=True)[1]["pedido"]
    entre()
    return fluxo.confirmar({**c, "confirmacao": TEXTO_CONFIRMACAO}, ident)


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo
    return e.value.status


# ----------------------------------------------------------------- leitura (rotas)
def test_pendentes_do_dia_so_traz_o_que_a_limpeza_nao_encerra(mundo):
    mundo["itens"] = [item("30", "revisao"), item("10", "aprovados"), item("20", "invalidos"), item("40", "hack"),
                      item("50", "aprovados", data="28/11/2026")]
    r = vivo.pendentes({"data": "29/11/2026"})
    assert [(x["numero"], x["grupo"]) for x in r["reports"]] == [("10", "aprovados"), ("30", "revisao")]
    assert all(x["caso"] == casos._caso_id(x["numero"]) for x in r["reports"]) and mundo["lidas"] == []


@pytest.mark.parametrize("data", ["", "2026-11-29", "31/02/2026", None, "29/11/26"])
def test_pendentes_recusa_data_ruim(mundo, data):
    recusa("data_invalida", lambda: vivo.pendentes({"data": data}))


def test_ler_devolve_a_pagina_de_agora_sem_o_email(mundo):
    r = vivo.ler({"caso": casos._caso_id(REPORT)})
    assert r["numero"] == REPORT and r["situacao"] == "pendente" and mundo["lidas"] == [REPORT]
    assert r["jogadores"] == [{"letra": "A", "id": "111", "nick": "um"}, {"letra": "B", "id": "222", "nick": "dois"}]
    assert r["links"] == ["https://gamersclub.com.br/highlight/1"] and "exemplo.test" not in json.dumps(r)


@pytest.mark.parametrize("lida,codigo", [
    (pagina(numero="186195"), "report_nao_confere"),
    (pagina(numero=""), "report_nao_confere"),
    (pagina(jogadores=[]), "caso_nao_consegui_ler"),
    (pagina(jogadores=[{"id": str(n), "nick": ""} for n in range(7)]), "caso_nao_consegui_ler"),
])
def test_ler_pagina_errada_nao_mostra_nada(mundo, lida, codigo):
    mundo["pagina"] = lida
    recusa(codigo, lambda: vivo.ler({"caso": casos._caso_id(REPORT)}))


def test_ler_nao_aceita_numero_nem_caso_ja_encerrado(mundo):
    recusa("campos_invalidos", lambda: vivo.ler({"numero": REPORT}))
    recusa("caso_invalido", lambda: vivo.ler({"caso": REPORT}))
    mundo["itens"] = [item(grupo="invalidos")]
    recusa("caso_nao_encontrado", lambda: vivo.ler({"caso": casos._caso_id(REPORT)}))
    assert mundo["lidas"] == []


def test_a_leitura_ao_vivo_vem_ligada_e_a_chave_desliga_sem_abrir_nada(monkeypatch, mundo):
    assert vivo.LEITURA_AO_VIVO_LIGADA is True
    monkeypatch.setattr(vivo, "LEITURA_AO_VIVO_LIGADA", False)
    monkeypatch.setattr(lr, "ler", lambda numero: pytest.fail("não podia ler"))
    assert recusa("leitura_desligada", lambda: vivo.ler({"caso": casos._caso_id(REPORT)})) == 501


def test_leitura_que_falha_e_503(monkeypatch, mundo):
    def falha(numero):
        raise lr.LeituraIndisponivel("x")

    monkeypatch.setattr(lr, "_leitor", falha)
    assert recusa("leitura_indisponivel", lambda: vivo.ler({"caso": casos._caso_id(REPORT)})) == 503


class _Aberta:
    def __init__(self, textos, select=True):
        self.textos, self.select = list(textos), select

    def locator(self, _):
        return type("L", (), {"count": lambda s: int(self.select)})()

    def inner_text(self, *_a, **_k):
        return self.textos.pop(0) if len(self.textos) > 1 else self.textos[0]

    def wait_for_timeout(self, _):
        pass


PENDENTE = "ANALISANDO REPORT ID: 100\nResultado da analise:\nSalvar"
RESOLVIDO = "ANALISANDO REPORT ID: 100\nResultado do Report\nResultado: Banido\nResultado da analise:"


@pytest.mark.parametrize("textos,select,esperado", [
    ([PENDENTE], True, "pendente"), ([RESOLVIDO], True, "resolvido"), ([PENDENTE, RESOLVIDO], True, "resolvido"),
    ([PENDENTE], False, "duvida"), (["ANALISANDO REPORT ID: 101\nResultado da analise:"], True, "duvida"),
])
def test_situacao_da_pagina_aberta(textos, select, esperado):
    assert lr.situacao_de(_Aberta(textos, select), "100") == esperado


def test_a_leitura_ao_vivo_nunca_clica_nem_preenche():
    proibidos = {"click", "dblclick", "fill", "type", "press", "select_option", "check", "set_input_files", "evaluate",
                 "dispatch_event", "tap"}
    base = os.path.dirname(lr.__file__)
    for arquivo in (lr.__file__, os.path.join(base, "secoes", "report_vivo", "api.py")):
        arvore = ast.parse(open(arquivo, encoding="utf-8").read())
        usados = {n.func.attr for n in ast.walk(arvore) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        assert not usados & proibidos
    arvore = ast.parse(open(lr.__file__, encoding="utf-8").read())
    do_core = {n.attr for n in ast.walk(arvore)
               if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "core"}
    assert do_core <= {"SESSAO_PATH", "_lock_navegador", "_args_navegador", "_fechar", "_pagina_em_login",
                       "numero_do_report", "HOST_DO_REPORT", "esperar_login_na_janela"}


def test_o_endereco_e_o_mesmo_do_motor():
    from modulos.toxi import aplicar_punicoes
    assert lr.url_do_report("100") == aplicar_punicoes.URL_REPORT_PADRAO.format(id="100")


class _Navegada(_Aberta):
    url = ""

    def goto(self, url, **_k):
        self.url = url


def test_o_leitor_real_abre_so_o_report_pedido_e_devolve_o_que_leu(monkeypatch):
    texto = ("ANALISANDO REPORT ID 100\nPerfil do Reportante\n999\nJogadores reportados\nJogador: 111 - um\n"
             "Resultado da analise:\nSalvar")
    aberta = _Navegada([texto])

    @contextlib.contextmanager
    def sessao():
        yield type("C", (), {"pages": [aberta]})()

    monkeypatch.setattr(lr, "_sessao", sessao)
    monkeypatch.setattr(core, "_pagina_em_login", lambda p: False)
    lida = lr._ler_no_navegador("100")
    assert aberta.url.endswith("/analisar/100") and lida.numero == "100" and lida.situacao == "pendente"
    assert lida.dados["jogadores"] == [{"id": "111", "nick": "um"}]


# ----------------------------------------------------------------- caminho toxi.resultado
def test_ligado_no_app_e_a_volta_ao_antigo_responde_501():
    from toxigarga_core.acoes import registro as reg
    assert cr.TIPO in donos.PODE_SER_DO_APP and cr.TIPO in caminho_novo.montar_fluxo(Tokens()).caminhos
    assert '"toxi.resultado"' in open(reg.__file__, encoding="utf-8").read().split("DO_APP_POR_PADRAO = ")[1][:200]
    RegistroAcoes().definir_dono(cr.TIPO, donos.CLASSICO)
    recusa("acao_real_desligada", lambda: caminho_novo.montar_fluxo(Tokens()).preparar(corpo()))


def test_sem_o_dono_do_pc_responde_501(mundo):
    RegistroAcoes().definir_dono(cr.TIPO, donos.CLASSICO)
    recusa("acao_real_desligada", executar)
    assert mundo["site"].gravou == []


@pytest.mark.parametrize("decisao,texto", [("invalido", "Inválido"), ("insuficiente", "Insuficiente")])
def test_grava_so_o_resultado_uma_vez(mundo, monkeypatch, decisao, texto):
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, desejada: desejada)
    assert executar(decisao=decisao)["executada"] is True
    site = mundo["site"]
    assert [g[0] for g in site.gravou] == ["Salvar"] and site.gravou[0][1].endswith("/" + REPORT)
    assert site.resultado == texto and site.comentario == f"Celso - {texto}: sem prova"
    assert executar(decisao=decisao)["executada"] is False and len(site.gravou) == 1


def test_o_resumo_mostra_comentario_e_jogadores_lidos_agora(mundo):
    resumo = Fluxo(Tokens(), cr.CAMINHOS, RegistroAcoes).preparar(corpo())["resumo"]
    assert resumo["numero"] == REPORT and resumo["comentario"] == "Celso - Inválido: sem prova"
    assert resumo["letras"][1] == {"letra": "B", "id": "222", "nick": "dois"}


@pytest.mark.parametrize("troca,codigo", [
    ({"dados": {"staff": " ", "obs": ""}}, "staff_vazio"),
    ({"letras": ["A"]}, "letras_invalidas"),
    ({"letras": ["A", "B", "C"]}, "letras_invalidas"),
    ({"decisao": "ban"}, "decisao_invalida"),
    ({"decisao": {"A": "invalido", "B": "invalido"}}, "decisao_invalida"),
])
def test_pedido_ruim_nao_gera_token(mundo, troca, codigo):
    recusa(codigo, lambda: executar(**troca))
    assert mundo["site"].gravou == []


@pytest.mark.parametrize("situacao,codigo", [("resolvido", "report_resolvido"), ("duvida", "report_em_duvida")])
def test_report_resolvido_ou_em_duvida_nao_gera_token(mundo, situacao, codigo):
    mundo["pagina"] = pagina(situacao=situacao)
    recusa(codigo, executar)


def test_jogadores_diferentes_dos_salvos_bloqueia(mundo):
    mundo["pagina"] = pagina(jogadores=[JOGADORES[0], {"id": "333", "nick": "outro"}])
    assert executar()["bloqueado"] is True and mundo["site"].gravou == []


@pytest.mark.parametrize("nova", [pagina(situacao="resolvido"), pagina(numero="186195"),
                                  pagina(jogadores=[JOGADORES[0]])])
def test_pagina_que_muda_entre_os_passos_nao_grava(mundo, nova):
    with pytest.raises(ErroDeRota) as e:
        executar(entre=lambda: mundo.update(pagina=nova))
    assert e.value.status in (400, 409) and mundo["site"].gravou == []


def test_resolvido_na_ultima_conferencia_nao_grava(mundo, monkeypatch):
    real, vezes = cr.ler_alvo, []

    def conferir(pedido):
        mundo["pagina"] = pagina(situacao="resolvido")        # resolveram depois da ficha remontada
        vezes.append(1)
        return real(pedido)

    fluxo = Fluxo(Tokens(), {cr.TIPO: cr.af.Caminho(**{**cr.CAMINHO.__dict__, "ler_alvo": conferir})}, RegistroAcoes)
    recusa("alvo_nao_conferido", lambda: executar(fluxo=fluxo))
    assert vezes and mundo["site"].gravou == []


def test_falha_antes_do_clique_e_nada_aplicado_e_pode_repetir(mundo, monkeypatch):
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda *a: None)
    recusa("nada_aplicado", executar)
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, desejada: desejada)
    assert executar()["executada"] is True


def test_salvar_sem_confirmacao_fica_incerto_e_nao_repete(mundo, monkeypatch):
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, desejada: desejada)
    monkeypatch.setattr(core.GargaEnforcer, "_resultado_gravado", lambda *a: False)
    recusa("resultado_incerto", executar)
    assert executar()["estado"] == "incerto" and len(mundo["site"].gravou) == 1


def test_com_o_dono_no_app_a_limpeza_do_classico_e_recusada(mundo):
    with pytest.raises(classico.Recusado):
        classico.Trava(REPORT, [classico.CONTA_REPORT], tipo=classico.TIPO_RESULTADO).reservar()


def test_o_que_o_classico_gravou_o_app_nao_repete(mundo):
    RegistroAcoes().definir_dono(cr.TIPO, donos.CLASSICO)
    trava = classico.Trava(REPORT, [classico.CONTA_REPORT], tipo=classico.TIPO_RESULTADO).reservar()
    trava.feita(classico.CONTA_REPORT)
    RegistroAcoes().definir_dono(cr.TIPO, donos.NOVO)
    assert executar()["executada"] is False and mundo["site"].gravou == []


def test_resultado_nao_trava_os_jogadores_por_30_minutos(mundo, monkeypatch):
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, desejada: desejada)
    relogio = [cr._agora()]
    monkeypatch.setattr(cr, "_agora", lambda: relogio[0])
    fluxo = Fluxo(Tokens(), cr.CAMINHOS, RegistroAcoes, agora=lambda: relogio[0])
    assert executar(fluxo=fluxo)["executada"] is True
    assert fluxo._punidas == {}


# ----------------------------------------------------------------- decisão 23: notificar antes de salvar
@pytest.mark.parametrize("decisao,dados,esperado", [
    ("invalido", {"provas": ""}, True),                                                      # sem link
    ("invalido", {"provas": "https://gamersclub.com.br/lobby/partida/1"}, True),             # link que não vale
    ("invalido", {"provas": "demo https://youtu.be/x"}, True),                               # mandou demo
    ("invalido", {"provas": "https://youtu.be/x"}, False),                                   # prova de verdade
    ("invalido", {"provas": "", "descricao": "ele usa cheat"}, False),                       # só hack: silencioso
    ("invalido", {"provas": "", "descricao": "cheat e me xingou de lixo"}, True),            # hack e toxicidade
    ("insuficiente", {"provas": ""}, False),
])
def test_quando_notifica(decisao, dados, esperado):
    assert cr.deve_notificar(decisao, {"descricao": "xingou no chat", **dados}) is esperado


def _cliques(site):
    return ["notificar" if "btn-warning" in g[0] else "salvar" for g in site.gravou]


def test_invalido_sem_prova_notifica_antes_de_salvar(mundo, monkeypatch):
    monkeypatch.setattr(porta_testes, "GRAVAM", (*porta_testes.GRAVAM, "btn-warning"))
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, r: r)
    mundo["pagina"] = pagina(provas="")
    executar()
    assert _cliques(mundo["site"]) == ["notificar", "salvar"]


def test_notificar_que_falha_nao_salva(mundo, monkeypatch):
    monkeypatch.setattr(porta_testes, "GRAVAM", (*porta_testes.GRAVAM, "btn-warning"))
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, r: r)
    mundo["pagina"] = pagina(provas="")
    mundo["site"].falha_clique = True
    with contextlib.suppress(ErroDeRota):
        executar()
    assert _cliques(mundo["site"]) == ["notificar"]


def test_sem_o_botao_de_notificar_nada_e_gravado(mundo, monkeypatch):
    monkeypatch.setattr(core.GargaEnforcer, "_botao_notificar", lambda self, p: None)
    monkeypatch.setattr(core, "escolher_opcao_resultado", lambda opcoes, r: r)
    mundo["pagina"] = pagina(provas="")
    with contextlib.suppress(ErroDeRota):
        executar()
    assert mundo["site"].gravou == []


def test_nomes_vem_do_perfil_so_na_tela_e_a_prova_abre_pelo_indice(mundo, monkeypatch):
    sem_nick = [{"id": "111", "nick": ""}, {"id": "222", "nick": ""}]
    mundo["pagina"] = pagina(jogadores=sem_nick)
    mundo["pagina"].dados["provas"] = "https://youtu.be/inventado"
    monkeypatch.setattr(lr, "_nicks", {})
    monkeypatch.setattr(lr, "_leitor_nicks", lambda ids: {i: "Nome" + i for i in ids})
    abertos = []
    monkeypatch.setattr(vivo, "_abrir_url", lambda u: abertos.append(u) or True)
    caso = casos._caso_id(REPORT)
    r = vivo.ler({"caso": caso})
    assert [j["nick"] for j in r["jogadores"]] == ["Nome111", "Nome222"] and r["reportante"]["nick"] == "Nome999"
    assert vivo.ler_pagina(REPORT).dados["jogadores"] == sem_nick          # as travas não veem o nome do perfil
    assert vivo.abrir_prova({"caso": caso, "indice": 0}) == {"aberto": True} and abertos == r["links"][:1]
    for ruim in (1, -1, True, "x"):
        recusa("prova_nao_listada", lambda: vivo.abrir_prova({"caso": caso, "indice": ruim}))


def test_nick_que_falha_nao_derruba_a_leitura(mundo, monkeypatch):
    def falha(ids):
        raise RuntimeError("sem navegador")

    mundo["pagina"] = pagina(jogadores=[{"id": "333", "nick": ""}])
    monkeypatch.setattr(lr, "_nicks", {})
    monkeypatch.setattr(lr, "_leitor_nicks", falha)
    assert vivo.ler({"caso": casos._caso_id(REPORT)})["jogadores"][0]["nick"] == ""


# ----------------------------------------------------------------- guardados neste PC (07/12)
def test_segunda_abertura_vem_do_guardado_cifrado_e_a_acao_rele_o_site(mundo):
    from app_unico import guardados
    caso = casos._caso_id(REPORT)
    mundo["pagina"] = pagina(report_id_pagina=REPORT, descricao="segredo do relato")
    primeira = vivo.ler({"caso": caso})
    lidas = len(mundo["lidas"])
    assert vivo.ler({"caso": caso})["descricao"] == "segredo do relato" == primeira["descricao"] and len(mundo["lidas"]) == lidas
    bruto = open(os.path.join(guardados._pasta, "reports_lidos.bin"), "rb").read()
    assert b"segredo" not in bruto and b"exemplo.test" not in bruto
    assert "email_reportante" not in guardados.ler(REPORT)[0]
    mundo["pagina"] = pagina(situacao="resolvido")          # o site mudou: o guardado não autoriza nada
    recusa("report_resolvido", lambda: executar())
    assert mundo["site"].gravou == []


def test_guardado_vence_em_40_dias_e_pagina_de_outro_report_nao_entra(mundo, monkeypatch):
    from app_unico import guardados
    guardados.guardar("1", {"jogadores": [{"id": "9"}], "report_id_pagina": "2"})
    assert guardados.ler("1") is None
    guardados.guardar("1", {"jogadores": [{"id": "9"}], "report_id_pagina": "1"})
    assert guardados.ler("1")
    agora = guardados._agora()
    monkeypatch.setattr(guardados, "_agora", lambda: agora + 41 * 86400)
    assert guardados.ler("1") is None
