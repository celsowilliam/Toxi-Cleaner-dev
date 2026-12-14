"""`garga.punir` e `smurf.punir` pelo app: rascunho, fluxo de dois passos, registro, Guarda e o motor DE VERDADE com
navegador falso. IDs falsos; nada na GC, no EMAC ou no Drive."""
import contextlib
import time
from types import SimpleNamespace

import playwright.sync_api
import pytest

from app_unico import caminho_garga as cg
from app_unico import caminho_novo
from app_unico.acoes_fluxo import TEXTO_CONFIRMACAO, Fluxo
from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import api as secao
from app_unico.secoes.punir import rascunho
from app_unico.tokens import Tokens
from modulos.garga import core
from toxigarga_core.acoes import classico, donos
from toxigarga_core.acoes.registro import RegistroAcoes
from tests.garga.test_porta_8c import GRAVAM, Site

S, P = "100002", "100001"
BAN, CARTAO, OBS = "form#formBanir button[type='submit']", "button.addPunishment", "button.addOBS"


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    rascunho.limpar()
    site = Site()
    salvos = []
    vivas = {}
    for nome, valor in (("update_local_score", lambda *a: (0, 0)), ("_enviar_drive", lambda c: "https://drive/print"),
                        ("preparar_e_capturar_modal", lambda *a, **k: None), ("PRINTS_DIR", str(tmp_path)),
                        ("_tentar_reservar_navegador", lambda f: True), ("_liberar_navegador", lambda: None),
                        ("_fechar", lambda c: None), ("load_history", lambda: list(salvos)),
                        ("save_history", lambda d: salvos.__setitem__(slice(None), d))):
        monkeypatch.setattr(core, nome, valor)
    monkeypatch.setattr("tests.garga.test_porta_8c.GRAVAM", GRAVAM + ("#unBan",))
    monkeypatch.setattr(core.GargaEnforcer, "_historico_nuvem", lambda *a, **k: None)
    monkeypatch.setattr(core.GargaEnforcer, "_abrir", lambda self, p, **k: site)
    monkeypatch.setattr(core.GargaEnforcer, "_pagina", lambda self: site)
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: contextlib.nullcontext())

    def ler(entradas):
        return {e: {"id": e, "nick": "n" + e, "banido": False, **vivas.get(e, {})} for e in entradas}

    monkeypatch.setattr(cg, "_ler_contas", ler)
    monkeypatch.setattr(cg, "_conferir", lambda ids: ler(ids))
    # o que a ligação (depois do Cyber) vai mudar em `donos.py`
    monkeypatch.setattr(donos, "PODE_SER_DO_APP", donos.PODE_SER_DO_APP | {rascunho.GARGA, rascunho.SMURF})
    registro = RegistroAcoes()
    for tipo in (rascunho.GARGA, rascunho.SMURF):
        registro.definir_dono(tipo, donos.NOVO)
    yield SimpleNamespace(site=site, salvos=salvos, vivas=vivas, registro=registro)
    rascunho.limpar()


def smurf(modalidade="smurf", **k):
    extra = {"nivel": "2"} if modalidade == "smurf" else {}
    extra["motivo_ban"] = core.MOTIVO_SMURF
    return rascunho.criar({"modalidade": modalidade, "admin_id": "42", "principal": P, "smurfs": S, **extra, **k})


def corpo(r, **troca):
    return {"tipo": r.tipo, "caso": r.caso, "decisao": "aplicar", "letras": sorted(r.contas), **troca}


def novo_fluxo():
    tokens = Tokens()
    return Fluxo(tokens, cg.CAMINHOS, RegistroAcoes), tokens


def executar(r, entre=lambda: None):
    fluxo, tokens = novo_fluxo()
    saida = fluxo.preparar(corpo(r))
    ident = tokens.validar(saida["token"], "acao", consumir=True)[1]["pedido"]
    entre()
    return fluxo.confirmar({**corpo(r), "confirmacao": TEXTO_CONFIRMACAO}, ident)


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo
    return e.value.status


def estado(r, modalidade):
    """Estado, no registro, da ação inteira (todas as contas do rascunho numa reserva só)."""
    return RegistroAcoes().estado_de(r.tipo, None, sorted(r.contas.values()),
                                     chave_alternativa=classico.chave_manual(modalidade))


# ------------------------------------------------------------------ desligado sem a chave do PC
@pytest.mark.parametrize("tipo", [rascunho.GARGA, rascunho.SMURF])
def test_sem_o_dono_do_pc_responde_501(mundo, tipo):
    mundo.registro.definir_dono(tipo, donos.CLASSICO)
    r = smurf() if tipo == rascunho.SMURF else rascunho.criar(
        {"modalidade": "compartilhamento", "admin_id": "42", "contas": f"{P} {S}", "nivel": "2"})
    assert recusa("acao_real_desligada", lambda: novo_fluxo()[0].preparar(corpo(r))) == 501
    assert mundo.site.gravou == []


# ------------------------------------------------------------------ caminho feliz
@pytest.mark.parametrize("modalidade,cliques", [("smurf", [BAN, CARTAO]), ("smurf_sem_punicao", [BAN, OBS])])
def test_smurf_grava_so_o_previsto_e_registra(mundo, modalidade, cliques):
    r = smurf(modalidade)
    assert executar(r) == {"executada": True, "estado": "feito"}
    assert [g[0] for g in mundo.site.gravou] == cliques
    assert [x["id"] for x in mundo.salvos] == [S, P]
    foto = secao.rota_andamento({})
    assert foto["estado"] == "feito" and [a["estado"] for a in foto["alvos"]] == ["concluido", "concluido"]
    assert estado(r, modalidade) == "feito"


def test_o_resumo_mostra_nick_id_e_acao_lidos_ao_vivo(mundo):
    r = smurf()
    saida = novo_fluxo()[0].preparar(corpo(r))
    assert saida["resumo"]["modalidade"] == "smurf"
    assert [(x["letra"], x["id"], x["nick"], x["papel"]) for x in saida["resumo"]["linhas"]] == [
        ("A", S, "n" + S, "smurf"), ("B", P, "n" + P, "principal")]


def test_alerta_manual_nao_pede_report(mundo):
    r = rascunho.criar({"modalidade": "alerta", "admin_id": "42", "alerta": "padrao", "assunto": "", "texto": "",
                        "contas": P})
    assert executar(r)["executada"] is True
    assert len(mundo.site.gravou) == 2
    assert secao.rota_andamento({})["alvos"][0]["print"] == "https://drive/print"


# ------------------------------------------------------------------ recusas antes de qualquer clique
@pytest.mark.parametrize("troca,codigo", [
    ({S: {"banido": True}}, "smurf_ja_banida"), ({S: {"id": ""}}, "conta_nao_lida"), ({S: {"id": P}}, "conta_repetida"),
])
def test_conta_ruim_na_leitura_viva_nao_gera_token(mundo, troca, codigo):
    mundo.vivas.update(troca)
    r = smurf()
    recusa(codigo, lambda: novo_fluxo()[0].preparar(corpo(r)))
    assert mundo.site.gravou == []


@pytest.mark.parametrize("troca,codigo", [
    ({"letras": ["A"]}, "letras_invalidas"), ({"letras": ["A", "B", "C"]}, "letras_invalidas"),
    ({"tipo": rascunho.GARGA}, "tipo_diferente"), ({"caso": "c_" + "x" * 24}, "rascunho_vencido"),
    ({"letras": ["A", "Z"]}, "letras_invalidas"), ({"decisao": "ban"}, "decisao_invalida"),
])
def test_pedido_diferente_do_rascunho_e_recusado(mundo, troca, codigo):
    r = smurf()
    recusa(codigo, lambda: novo_fluxo()[0].preparar(corpo(r, **troca)))


@pytest.mark.parametrize("mudanca", [{S: {"banido": True}}, {S: {"nick": "outro"}}, {P: {"id": "999"}}])
def test_conta_que_muda_entre_preparar_e_confirmar_nao_executa(mundo, mudanca):
    r = smurf()
    with pytest.raises(ErroDeRota) as e:
        executar(r, entre=lambda: mundo.vivas.update(mudanca))
    assert e.value.status == 409 and mundo.site.gravou == []


def test_conferencia_na_hora_pega_ban_que_a_ficha_nao_viu(mundo, monkeypatch):
    monkeypatch.setattr(cg, "_conferir", lambda ids: {i: {"id": i, "banido": i == S} for i in ids})
    assert recusa("alvo_nao_conferido", lambda: executar(smurf())) == 409
    assert mundo.site.gravou == []


# ------------------------------------------------------------------ falhas e repetição
def test_falha_antes_do_primeiro_clique_e_nada_aplicado_e_pode_repetir(mundo, monkeypatch):
    monkeypatch.setattr(core, "_tentar_reservar_navegador", lambda f: False)
    r = smurf()
    assert recusa("nada_aplicado", lambda: executar(r)) == 409
    assert estado(r, "smurf") == "falhou"
    monkeypatch.setattr(core, "_tentar_reservar_navegador", lambda f: True)
    assert executar(smurf())["executada"] is True


def test_falha_depois_de_um_clique_fica_incerta_nao_toca_a_principal_e_barra_repetir(mundo):
    mundo.site.falha_clique = True
    mundo.site.falha_ensaio = False
    r = smurf()
    assert recusa("resultado_incerto", lambda: executar(r)) == 502
    assert [g[0] for g in mundo.site.gravou] == [BAN]
    mundo.site.falha_clique = False
    saida = executar(smurf())
    assert saida["executada"] is False and saida["estado"] == "incerto"
    assert [g[0] for g in mundo.site.gravou] == [BAN]


def test_a_mesma_punicao_no_mesmo_dia_nao_repete(mundo):
    assert executar(smurf())["executada"] is True
    saida = executar(smurf())
    assert saida["executada"] is False and saida["estado"] == "feito" and len(mundo.site.gravou) == 2


def test_no_dia_seguinte_a_chave_e_outra():
    hoje = time.mktime((2026, 11, 30, 23, 59, 0, 0, 0, -1))
    assert classico.chave_manual("smurf", hoje) == "garga-smurf-20261130"
    assert classico.chave_manual("smurf", hoje + 120) == "garga-smurf-20261201"


# ------------------------------------------------------------------ Clássico e app no mesmo tipo
def test_com_o_dono_no_app_o_classico_e_recusado(mundo):
    trava = classico.Trava("", [S], tipo=rascunho.SMURF, chave=classico.chave_manual("smurf"))
    with pytest.raises(classico.Recusado):
        trava.reservar()


def test_o_que_o_classico_fez_hoje_o_app_nao_repete(mundo):
    mundo.registro.definir_dono(rascunho.SMURF, donos.CLASSICO)
    trava = classico.Trava("", [S], tipo=rascunho.SMURF, chave=classico.chave_manual("smurf")).reservar()
    trava.feita(S)
    mundo.registro.definir_dono(rascunho.SMURF, donos.NOVO)
    saida = executar(smurf())
    assert saida["executada"] is False and mundo.site.gravou == []


def test_o_fluxo_do_toxi_continua_exigindo_numero_de_report():
    assert caminho_novo.CAMINHO.chave is None and caminho_novo.CAMINHO.letras_validas == "ABCDEF"


@pytest.mark.parametrize("tipo", [rascunho.GARGA, rascunho.SMURF])
def test_do_app_por_padrao_e_501_na_volta_de_emergencia(tipo):
    assert tipo in donos.PODE_SER_DO_APP and donos.DONOS[tipo] == donos.CLASSICO
    f = caminho_novo.montar_fluxo(Tokens())
    assert tipo in f.caminhos and "toxi.devolver_rp" not in f.caminhos
    corpo = {"tipo": tipo, "caso": "c_x", "decisao": "x", "letras": ["A"]}
    assert RegistroAcoes().dono(tipo) == donos.NOVO                                # PC sem configurar nada
    RegistroAcoes().definir_dono(tipo, donos.CLASSICO)
    recusa("acao_real_desligada", lambda: f.preparar(corpo))                       # volta de emergência: 501


def test_duas_contas_com_a_mesma_steam_param(mundo):
    for conta in (S, P):
        mundo.vivas[conta] = {"steam": "76561198000000001"}
    recusa("mesma_steam", lambda: executar(smurf()))
    assert mundo.site.gravou == []


def _dois_alertas():
    return rascunho.criar({"modalidade": "alerta", "admin_id": "42", "alerta": "padrao", "assunto": "", "texto": "",
                           "contas": f"{S} {P}"})


def test_andamento_por_conta_e_resumo_dos_alertas_enviados(mundo):
    r = _dois_alertas()
    assert executar(r) == {"executada": True, "estado": "feito"}
    foto = secao.rota_andamento({})
    assert foto["estado"] == "feito" and foto["caso"] == r.caso
    assert [(a["letra"], a["estado"], a["print"]) for a in foto["alvos"]] == [
        ("A", "concluido", "https://drive/print"), ("B", "concluido", "https://drive/print")]
    nome = foto["alertas"][0]["nome"]
    assert nome and foto["alertas"] == [{"letra": x, "nome": nome, "print": "https://drive/print"} for x in "AB"]


def test_alerta_que_falha_no_segundo_so_lista_o_enviado(mundo, monkeypatch):
    prints = []

    def drive(_):
        prints.append(1)
        if len(prints) == 2:
            raise RuntimeError("x")
        return "https://drive/print"

    monkeypatch.setattr(core, "_enviar_drive", drive)
    r = _dois_alertas()
    recusa("resultado_incerto", lambda: executar(r))
    foto = secao.rota_andamento({})
    assert foto["estado"] == "erro" and foto["caso"] == r.caso
    assert [a["letra"] for a in foto["alertas"]] == ["A"]
    assert foto["alvos"][0]["estado"] == "concluido" and foto["alvos"][1]["estado"] != "concluido"
    assert "print" not in foto["alvos"][1] and foto["alvos"][1]["estado"] not in ("pendente", "executando")


def test_uma_nova_execucao_nao_herda_os_alertas_da_anterior(mundo):
    executar(_dois_alertas())
    secao.iniciar_andamento("c_outro", ["A"])
    assert secao.rota_andamento({})["alertas"] == []


@pytest.mark.parametrize("chave,sem", [("denuncia_ok", True), ("denuncia_ok_smurfs", True), ("denuncia_falsa", False),
                                       ("votekick", False), ("padrao", False)])
def test_so_denuncia_bem_sucedida_dispensa_a_observacao(chave, sem):
    from modulos.garga.alertas import ALERTAS
    nome = next(a["nome"] for a in ALERTAS if a["chave"] == chave)
    assert rascunho.sem_observacao(nome) is sem


def test_ultimos_punidos_vem_do_historico_local_com_nick_e_motivo(monkeypatch):
    from app_unico.secoes.punir import api as punir_api
    from modulos.garga import core
    guardado = []
    monkeypatch.setattr(core, "load_history", lambda: list(guardado))
    from modulos.garga import security
    monkeypatch.setattr(security, "carregar_criptografado", lambda *a: list(guardado))
    monkeypatch.setattr(core, "save_history", lambda d: guardado.__setitem__(slice(None), d))
    cg._consumir(_com(("registro_salvo", "100001", "Smurf", "Banida"), ("registro_salvo", "100002", "Alerta", "Enviado")),
                            {}, {"100001": {"nick": "Falso A", "motivo": "Smurf"}})
    r = punir_api.rota_ultimos({})["ultimos"]
    assert [(x["id"], x["nick"], x["motivo"]) for x in r] == [("100001", "Falso A", "Smurf")]
    guardado[:] = [{"id": str(n), "status": s} for n, s in ((1, "Banida"), (2, "Banida"), (3, "Punida"), (4, "Banida"), (5, "Banida"), (6, "Enviado"))]
    assert [x["id"] for x in punir_api.rota_ultimos({})["ultimos"]] == ["5", "4", "2"]          # só ban, só 3


def _com(*eventos):
    import queue
    fila = queue.Queue()
    for e in eventos:
        fila.put(e)
    return fila


def test_com_o_robo_rodando_a_tela_punir_nao_prepara(mundo, monkeypatch):
    from app_unico.secoes.limpar_toxi import api as limpeza
    r = _dois_alertas()
    monkeypatch.setattr(limpeza, "rodando", lambda: True)
    with pytest.raises(ErroDeRota) as erro:
        cg.montar("garga.punir", r.caso, "aplicar", ("A", "B"))
    assert erro.value.codigo == "outra_acao_em_andamento"


def test_o_que_ja_foi_aplicado_no_jogador_e_so_dele(monkeypatch):
    from modulos.garga import security
    monkeypatch.setattr(security, "carregar_criptografado", lambda *a: [
        {"id": "5", "tipo": "Toxicidade", "status": "Punida", "data": "01/01/2026 10:00:00"},
        {"id": "6", "tipo": "Toxicidade", "status": "Banida", "data": "01/01/2026 11:00:00"}])
    assert secao.rota_jogador({"id": "5"}) == {"aplicados": [{"o_que": "Toxicidade · Punida", "quando": "01/01/2026 10:00"}]}
    with pytest.raises(ErroDeRota):
        secao.rota_jogador({"id": "../5"})


def test_nick_na_hora_so_le_a_conta_pedida(monkeypatch):
    pedidas = []
    monkeypatch.setattr(cg, "_ler_contas", lambda e: pedidas.append(e) or {e[0]: {"id": e[0], "nick": "Falso", "banido": False}})
    monkeypatch.setattr(caminho_novo, "sem_limpeza_rodando", lambda: None)
    monkeypatch.setattr(secao, "LER_NICK", cg.ler_nick)
    assert secao.rota_nick({"conta": "https://gamersclub.com.br/player/100002"}) == {"entrada": "100002", "id": "100002", "nick": "Falso"}
    assert pedidas == [["100002"]]
    monkeypatch.setattr(cg, "_ler_contas", lambda e: {})
    with pytest.raises(ErroDeRota):
        secao.rota_nick({"conta": "100002"})


def test_toxicidade_nunca_toca_no_emac(monkeypatch):
    from modulos.garga import core
    from modulos.garga.painel_smurf import contas
    abertas = []

    def proibido(*_a, **_k):
        raise AssertionError("a toxicidade chamou o EMAC")

    class Pagina:
        url = ""

        def evaluate(self, js, *_):
            return "Falso" if js == cg.JS_NICK_ADMIN else {"steams": ["76561198000000001"]}

    pagina = Pagina()

    def abrir(p, url, alvo):
        abertas.append(url)
        p.url = url

    @contextlib.contextmanager
    def sessao():
        yield SimpleNamespace(pages=[pagina])

    monkeypatch.setattr(cg, "_ler_contas", None)
    monkeypatch.setattr(cg, "_ler_contas_real", proibido)
    for nome in ("resolver_steam", "ler_conta", "_ler_emac"):
        monkeypatch.setattr(contas, nome, proibido)
    monkeypatch.setattr(contas, "_abrir", abrir)
    monkeypatch.setattr(contas, "ban_do_admin", lambda d: {"banido": False})
    monkeypatch.setattr(caminho_novo, "_sessao_leitura", sessao)
    monkeypatch.setattr(caminho_novo, "sem_limpeza_rodando", lambda: None)
    assert cg.ler_nick("100002") == {"entrada": "100002", "id": "100002", "nick": "Falso"}
    assert cg._lendo(None, cg._ler_gc_real, ["100002"])["100002"]["steam"] == "76561198000000001"
    assert abertas and all(u.startswith(core.GC_BASE) and core.EMAC_BASE not in u for u in abertas)
    corpo = {"reportante": "50100", "partida": "", "descricao": "x", "prova": ".report", "motivo_id": core.MOTIVOS_PUNICAO[0][0],
             "jogadores": [{"conta": "76561198000000001", "nivel": "1"}]}
    from app_unico.secoes.punir import rascunho
    with pytest.raises(ErroDeRota):                     # Steam64 faria o motor ir ao EMAC
        rascunho._toxicidade(corpo, {})


def test_alerta_usa_o_leitor_da_gc_e_nao_o_do_emac():
    import inspect
    assert "_leitor_de(r.modalidade, entradas)" in inspect.getsource(cg.montar)
    assert cg._leitor_de("toxicidade", ["76561198000000001"]) is cg._ler_gc_real


@pytest.mark.parametrize("modalidade", ["ban_smurf", "compartilhamento", "toxicidade"])
def test_punir_com_id_da_gc_nunca_abre_o_emac(modalidade):
    assert cg._leitor_de(modalidade, ["100001", "100002"]) is cg._ler_gc_real


def test_so_steam64_precisa_do_emac():
    assert cg._leitor_de("ban_smurf", ["100001", "76561198000000001"]) is cg._ler_contas_real
