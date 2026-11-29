"""Passo 8a: preparar/confirmar com executor FALSO. Cada teste cobre uma trava do checklist do Cyber (28/11/2026)."""
import ast
import json
import logging
import os
import sqlite3
import subprocess
import sys
import threading
from types import MappingProxyType

import pytest

from app_unico import acoes_fluxo as af
from app_unico import config
from app_unico.contrato import ErroDeRota
from app_unico.tokens import Tokens
from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import NadaAplicado, RegistroAcoes

CASO, OUTRO = "c_" + "a" * 20, "c_" + "b" * 20
STEAM = "76561190000000001"
TIPO = "toxi.punir"
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Mundo:
    """Ficha, página da GC e executor falsos, com relógio na mão."""

    def __init__(self, tmp_path):
        self.t = 1_000_000.0
        self.lida = self.t
        self.reports = {CASO: "100", OUTRO: "200"}
        self.steams = {CASO: (STEAM,), OUTRO: ("76561190000000002",)}
        self.cabecalho = None                  # None = a página mostra o report certo
        self.chamadas = []
        self.erro = None
        self.banco = str(tmp_path / "registro.db")
        self.tokens = Tokens(agora=lambda: self.t)
        self.fluxo = self.novo()

    def registro(self):
        return RegistroAcoes(self.banco, agora=lambda: self.t)

    def montar(self, caso, decisao, letras):
        return af.Pedido(self.reports[caso], self.steams[caso], {"resumo": "falso"}, self.lida)

    def conferir(self, p):
        pagina = self.cabecalho if self.cabecalho is not None else f"ANALISANDO REPORT ID {p.report}"
        return pagina == f"ANALISANDO REPORT ID {p.report}"

    def executar(self, p):
        self.chamadas.append(p.report)
        if self.erro:
            raise self.erro

    def novo(self, conferir=None, executar=None, registro=None):
        c = af.Caminho(("punir", "advertir"), self.montar, conferir or self.conferir, executar or self.executar)
        return af.Fluxo(self.tokens, {TIPO: c}, registro or self.registro, agora=lambda: self.t)

    def corpo(self, caso=CASO, **extra):
        return {"tipo": TIPO, "caso": caso, "decisao": "punir", "letras": ["A"], **extra}

    def preparar(self, caso=CASO, fluxo=None):
        r = (fluxo or self.fluxo).preparar(self.corpo(caso))
        estado, dados = self.tokens.validar(r["token"], "acao")
        assert estado == "ok"
        return dados["pedido"]

    def confirmar(self, ident, caso=CASO, fluxo=None, **extra):
        corpo = self.corpo(caso, confirmacao=af.TEXTO_CONFIRMACAO)
        corpo.update(extra)
        return (fluxo or self.fluxo).confirmar(corpo, ident)


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, TIPO: donos.NOVO}))
    return Mundo(tmp_path)


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo
    return e.value.status


def test_caminho_feliz_executa_uma_vez(mundo):
    assert mundo.confirmar(mundo.preparar()) == {"executada": True, "estado": "feito"}
    assert mundo.chamadas == ["100"]


# ------------------------------------------------------------------ 1: nada real alcançável
def test_nenhum_tipo_e_do_app_novo_e_a_chave_esta_desligada():
    assert set(donos.DONOS.values()) == {donos.CLASSICO}      # trocar um exige o Clássico consultar `quem_aplica` (8c)
    assert donos.quem_aplica("inventado") == donos.CLASSICO
    assert config.ACOES_REAIS_LIGADAS is False
    with pytest.raises(TypeError):
        donos.DONOS[TIPO] = donos.NOVO


def test_tipo_do_classico_e_501_no_app_novo(tmp_path):
    m = Mundo(tmp_path)
    assert recusa("acao_real_desligada", lambda: m.fluxo.preparar(m.corpo())) == 501


def _importados(caminho):
    arvore = ast.parse(open(caminho, encoding="utf-8").read())
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            yield from (a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom):
            yield no.module or ""
            yield from (f"{no.module or ''}.{a.name}" for a in no.names)


def test_servidor_e_secoes_nao_importam_executor_real():
    sempre = ("aplicar_punicoes", "painel_smurf.punicao", "bot.rp", "rp_worker", "bot.actions")
    achados = []
    for base, _, nomes in os.walk(os.path.join(RAIZ, "app_unico")):
        for nome in (n for n in nomes if n.endswith(".py")):
            caminho = os.path.join(base, nome)
            for m in _importados(caminho):
                proibido = any(p in m for p in sempre)
                # o Scanner (só leitura, passo 4) é o único que usa o motor do Garga
                proibido |= m.endswith("garga.core") and "ferramentas_scanner" not in caminho
                if proibido:
                    achados.append((os.path.relpath(caminho, RAIZ), m))
    assert achados == []


# ------------------------------------------------------------------ 2: só letras
@pytest.mark.parametrize("campo", ["report", "steam", "steams", "id", "alvo"])
def test_campo_com_identificador_e_400(mundo, campo):
    assert recusa("campos_invalidos", lambda: mundo.fluxo.preparar(mundo.corpo(**{campo: STEAM}))) == 400
    ident = mundo.preparar()
    assert recusa("campos_invalidos", lambda: mundo.confirmar(ident, **{campo: STEAM})) == 400
    assert mundo.chamadas == []


@pytest.mark.parametrize("campo,valor,codigo", [
    ("caso", "100", "caso_invalido"), ("caso", STEAM, "caso_invalido"), ("letras", ["G"], "letras_invalidas"),
    ("letras", [STEAM], "letras_invalidas"), ("letras", ["A", "A"], "letras_invalidas"), ("letras", [], "letras_invalidas"),
    ("letras", "A", "letras_invalidas"), ("decisao", "banir_tudo", "decisao_invalida"), ("tipo", ["x"], "acao_real_desligada"),
])
def test_valor_fora_da_lista_recusado(mundo, campo, valor, codigo):
    recusa(codigo, lambda: mundo.fluxo.preparar({**mundo.corpo(), campo: valor}))


# ------------------------------------------------------------------ 3: pedido preso ao token
@pytest.mark.parametrize("troca", [{"caso": OUTRO}, {"decisao": "advertir"}, {"letras": ["B"]}])
def test_pedido_diferente_do_preparado_e_403(mundo, troca):
    ident = mundo.preparar()
    assert recusa("pedido_diferente", lambda: mundo.confirmar(ident, **troca)) == 403
    assert mundo.chamadas == []


def test_token_de_outro_caso_ou_aba_nao_serve_e_o_pedido_morre_na_primeira(mundo):
    a, b = mundo.preparar(), mundo.preparar()
    assert a != b                                              # duas abas, dois pedidos
    outro = mundo.preparar(OUTRO)
    recusa("pedido_diferente", lambda: mundo.confirmar(outro, caso=CASO))
    recusa("campos_invalidos", lambda: mundo.confirmar(a, extra=1))
    recusa("pedido_diferente", lambda: mundo.confirmar(a))     # consumido mesmo tendo falhado
    assert mundo.chamadas == []


def test_pedido_vence_em_120s(mundo):
    ident = mundo.preparar()
    mundo.t += 121
    mundo.lida = mundo.t
    assert recusa("pedido_vencido", lambda: mundo.confirmar(ident)) == 401
    assert mundo.chamadas == []


# ------------------------------------------------------------------ 4: ordem do confirmar
@pytest.mark.parametrize("texto", ["", "entendo que não pode ser desfeita", True])
def test_sem_o_texto_exato_nao_executa(mundo, texto):
    recusa("confirmacao_ausente", lambda: mundo.confirmar(mundo.preparar(), confirmacao=texto))
    assert mundo.chamadas == []


def test_trava_de_15s_vale_para_qualquer_pedido(mundo):
    a, b = mundo.preparar(), mundo.preparar(OUTRO)
    mundo.confirmar(a)
    mundo.t += 14
    recusa("aguarde_15s", lambda: mundo.confirmar(b, caso=OUTRO))
    mundo.t += 1
    assert mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO)["executada"]


def test_ficha_com_mais_de_5_min_ou_sem_hora_para(mundo):
    for lida in (mundo.t - 301, mundo.t + 60, None):
        mundo.lida = lida
        recusa("ficha_velha", lambda: mundo.confirmar(mundo.preparar()))
    assert mundo.chamadas == []
    mundo.lida = mundo.t - 300
    assert mundo.confirmar(mundo.preparar())["executada"]


@pytest.mark.parametrize("mudou", ["report", "steams"])
def test_ficha_que_mudou_entre_preparar_e_confirmar_para(mundo, mudou):
    ident = mundo.preparar()
    getattr(mundo, "reports" if mudou == "report" else "steams")[CASO] = "999" if mudou == "report" else ("1",)
    recusa("ficha_mudou", lambda: mundo.confirmar(ident))
    assert mundo.chamadas == []


def test_sem_ficha_para(mundo):
    ident = mundo.preparar()
    del mundo.reports[CASO]
    recusa("sem_ficha", lambda: mundo.confirmar(ident))
    assert mundo.chamadas == []


def test_conta_punida_ha_menos_de_30_min_para_mesmo_em_outro_report(mundo):
    mundo.confirmar(mundo.preparar())
    mundo.steams[OUTRO] = (STEAM,)
    mundo.t += 29 * 60
    mundo.lida = mundo.t
    recusa("conta_punida_ha_pouco", lambda: mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO))
    mundo.t += 60
    mundo.lida = mundo.t
    assert mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO)["executada"]


# ------------------------------------------------------------------ 5: conferência do alvo (186184)
def test_gc_de_volta_ao_historico_depois_de_salvar_nao_grava_o_segundo(mundo):
    mundo.confirmar(mundo.preparar())
    mundo.t += 16
    mundo.cabecalho = "ANALISANDO REPORT ID 100"       # a página voltou ao report anterior
    recusa("alvo_nao_conferido", lambda: mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO))
    assert mundo.chamadas == ["100"]
    assert mundo.registro().estado_de(TIPO, "200", mundo.steams[OUTRO]) is None      # nem reservou


def _estoura(p):
    raise TimeoutError("página")


@pytest.mark.parametrize("gancho", [None, _estoura, lambda p: False, lambda p: 1, lambda p: "sim", lambda p: None])
def test_gancho_ausente_com_erro_ou_duvidoso_nao_reserva(mundo, gancho):
    f = mundo.novo()
    f.caminhos[TIPO] = af.Caminho(("punir",), mundo.montar, gancho, mundo.executar)
    recusa("alvo_nao_conferido", lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f))
    assert mundo.chamadas == [] and mundo.registro().estado_de(TIPO, "100", (STEAM,)) is None


# ------------------------------------------------------------------ 6 e 7: registro
def test_reserva_acontece_antes_do_executor(mundo):
    vistos = []
    f = mundo.novo(executar=lambda p: vistos.append(mundo.registro().estado_de(TIPO, p.report, p.steams)))
    mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f)
    assert vistos == ["em_andamento"]


def test_segunda_tela_recebe_o_estado_e_a_hora(mundo):
    mundo.confirmar(mundo.preparar())
    outra = mundo.novo()                                  # outro processo/tela: sem a memória dos 30 min
    r = mundo.confirmar(mundo.preparar(fluxo=outra), fluxo=outra)
    assert r["executada"] is False and r["estado"] == "feito" and len(r["hora"]) == 5
    assert mundo.chamadas == ["100"]


def test_duas_threads_so_uma_executa(mundo):
    segurando, solta = threading.Event(), threading.Event()

    def lento(p):
        mundo.chamadas.append(p.report)
        segurando.set()
        solta.wait(5)

    f = mundo.novo(executar=lento)
    a, b = mundo.preparar(fluxo=f), mundo.preparar(fluxo=f)
    t = threading.Thread(target=lambda: mundo.confirmar(a, fluxo=f))
    t.start()
    assert segurando.wait(5)
    mundo.t += 20                                          # nem a trava de 15 s vencida deixa duas ao mesmo tempo
    recusa("outra_acao_em_andamento", lambda: mundo.confirmar(b, fluxo=f))
    solta.set()
    t.join(5)
    assert mundo.chamadas == ["100"]


def test_nada_aplicado_libera_nova_tentativa(mundo):
    mundo.erro = NadaAplicado()
    recusa("nada_aplicado", lambda: mundo.confirmar(mundo.preparar()))
    mundo.erro = None
    mundo.t += 16
    assert mundo.confirmar(mundo.preparar())["executada"]


@pytest.mark.parametrize("erro", [TimeoutError(), ValueError("x")])
def test_erro_no_meio_vira_incerto_e_nunca_repete(mundo, erro):
    mundo.erro = erro
    assert recusa("resultado_incerto", lambda: mundo.confirmar(mundo.preparar())) == 502
    mundo.erro = None
    outra = mundo.novo()
    r = mundo.confirmar(mundo.preparar(fluxo=outra), fluxo=outra)
    assert r["executada"] is False and r["estado"] == "incerto" and mundo.chamadas == ["100"]


def test_registro_falhar_depois_de_agir_e_incerto_nunca_nada_feito(mundo):
    def apaga_a_reserva(p):
        con = sqlite3.connect(mundo.banco)
        con.execute("DELETE FROM acoes")
        con.commit()
        con.close()

    f = mundo.novo(executar=apaga_a_reserva)
    recusa("resultado_incerto", lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f))


def test_processo_morto_no_meio_vira_incerto_e_recusa(mundo):
    codigo = ("import os,sys\nfrom toxigarga_core.acoes.registro import RegistroAcoes\n"
              "r=RegistroAcoes(sys.argv[1], agora=lambda: float(sys.argv[2]))\n"
              "r.executar_uma_vez(sys.argv[3], '100', [sys.argv[4]], lambda: os._exit(7))\n")
    p = subprocess.run([sys.executable, "-c", codigo, mundo.banco, str(mundo.t), TIPO, STEAM], cwd=RAIZ, timeout=60)
    assert p.returncode == 7
    assert mundo.confirmar(mundo.preparar())["estado"] == "em_andamento"       # logo depois: recusa
    mundo.t += 601
    mundo.lida = mundo.t
    assert mundo.confirmar(mundo.preparar())["estado"] == "incerto"
    assert mundo.chamadas == []


# ------------------------------------------------------------------ 8: falha fechada
@pytest.mark.parametrize("estrago", ["pasta", "lixo"])
def test_registro_indisponivel_nao_executa(mundo, estrago):
    if estrago == "pasta":
        os.mkdir(mundo.banco)
    else:
        with open(mundo.banco, "wb") as f:
            f.write(b"isto nao e um banco" * 100)
    assert recusa("registro_indisponivel", lambda: mundo.confirmar(mundo.preparar())) == 503
    assert mundo.chamadas == []


# ------------------------------------------------------------------ 10: log
def test_log_sem_caso_report_steam_nem_token(mundo, caplog):
    caplog.set_level(logging.DEBUG)
    mundo.erro = RuntimeError(f"{STEAM} {CASO} report 100")
    ident = mundo.preparar()
    recusa("resultado_incerto", lambda: mundo.confirmar(ident))
    assert "RuntimeError" in caplog.text
    for proibido in (STEAM, CASO, ident, "report 100"):
        assert proibido not in caplog.text


# ------------------------------------------------------------------ no servidor
def _pela_rede(servidor_fluxo, tmp_path, pedir_acao):
    from app_unico.contrato import Registro
    from app_unico.servidor import Servidor
    import http.client
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    srv = Servidor(porta, Registro(), servidor_fluxo.tokens, fluxo=servidor_fluxo)
    srv.iniciar()

    def pedir(rota, corpo, token):
        c = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
        c.request("POST", rota, json.dumps(corpo), {"Host": f"127.0.0.1:{porta}", "Origin": f"http://127.0.0.1:{porta}",
                                                    "Content-Type": "application/json", "Authorization": "Bearer " + token})
        r = c.getresponse()
        return r.status, json.loads(r.read())

    try:
        sessao = servidor_fluxo.tokens.trocar_chave(servidor_fluxo.tokens.nova_abertura())[0]
        pedir_acao(pedir, sessao)
    finally:
        srv.parar()


def test_servidor_com_a_chave_desligada_nem_chama_o_fluxo(mundo, tmp_path):
    def roteiro(pedir, sessao):
        assert pedir("/api/acao/preparar", mundo.corpo(), sessao)[0] == 501
        token = mundo.tokens.emitir_acao("x")[0]
        assert pedir("/api/acao/confirmar", mundo.corpo(confirmacao=af.TEXTO_CONFIRMACAO), token)[0] == 501

    _pela_rede(mundo.fluxo, tmp_path, roteiro)
    assert mundo.chamadas == [] and mundo.fluxo._pendentes == {}


def test_servidor_ligado_so_no_teste_vai_ate_o_executor_falso(mundo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACOES_REAIS_LIGADAS", True)

    def roteiro(pedir, sessao):
        status, r = pedir("/api/acao/preparar", mundo.corpo(), sessao)
        assert status == 200
        corpo = mundo.corpo(confirmacao=af.TEXTO_CONFIRMACAO)
        assert pedir("/api/acao/confirmar", corpo, sessao)[0] == 403              # `ler` não executa
        assert pedir("/api/acao/confirmar", corpo, r["token"]) == (200, {"executada": True, "estado": "feito"})
        assert pedir("/api/acao/confirmar", corpo, r["token"])[0] == 403          # reuso

    _pela_rede(mundo.fluxo, tmp_path, roteiro)
    assert mundo.chamadas == ["100"]


def test_o_app_de_verdade_sobe_sem_fluxo(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from app_unico.__main__ import montar
    servidor, _ = montar(8779)
    assert servidor.fluxo is None
