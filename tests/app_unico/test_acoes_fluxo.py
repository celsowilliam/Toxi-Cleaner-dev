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
CONTA_B = "76561190000000003"
TIPO = "toxi.punir"
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Mundo:
    """Ficha, página da GC e executor falsos, com relógio na mão."""

    def __init__(self, tmp_path):
        self.t = 1_000_000.0
        self.lida = self.t
        self.reports = {CASO: "100", OUTRO: "200"}
        self.ids = {CASO: {"A": STEAM, "B": CONTA_B}, OUTRO: {"A": "76561190000000002"}}
        self.resumo = {"resumo": "falso"}
        self.cabecalho = None                  # None = a página mostra o report certo
        self.pagina = {}                       # letra -> conta que a página mostra, quando difere da ficha
        self.chamadas = []                     # report de cada clique que grava
        self.cliques = []                      # (report, letra)
        self.erro = None
        self.banco = str(tmp_path / "registro.db")
        self.tokens = Tokens(agora=lambda: self.t)
        self.fluxo = self.novo()

    def registro(self):
        return RegistroAcoes(self.banco, agora=lambda: self.t)

    def estado(self, report="100", contas=(STEAM,), tipo=TIPO):
        return self.registro().estado_de(tipo, report, contas)

    def montar(self, caso, decisao, letras):
        return af.Pedido(self.reports[caso], {x: self.ids[caso][x] for x in letras}, dict(self.resumo), self.lida)

    def ler_alvo(self, p):
        report = self.cabecalho if self.cabecalho is not None else p.report
        return af.Prova(report, {**p.contas, **self.pagina})

    def clicar(self, p, letra):
        self.chamadas.append(p.report)
        self.cliques.append((p.report, letra))
        if self.erro:
            raise self.erro

    def executar(self, p, guarda):
        if isinstance(self.erro, NadaAplicado):          # caiu antes de qualquer clique
            raise self.erro
        for letra in sorted(p.contas):
            guarda.gravar(letra, lambda letra=letra: self.clicar(p, letra), lambda: None)

    def caminho(self, ler_alvo=None, executar=None, decisoes=("punir", "advertir"), espaco="gc", montar=None, **mais):
        return af.Caminho(decisoes, espaco, montar or self.montar, ler_alvo or self.ler_alvo, executar or self.executar, **mais)

    def novo(self, ler_alvo=None, executar=None, registro=None, tipo=TIPO, **extra):
        return af.Fluxo(self.tokens, {tipo: self.caminho(ler_alvo, executar, **extra)}, registro or self.registro,
                        agora=lambda: self.t)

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
    m = Mundo(tmp_path)
    m.registro().definir_dono(TIPO, donos.NOVO)
    return m


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo
    return e.value.status


def test_caminho_feliz_executa_uma_vez(mundo):
    assert mundo.confirmar(mundo.preparar()) == {"executada": True, "estado": "feito"}
    assert mundo.chamadas == ["100"]


# ------------------------------------------------------------------ 1: nada real alcançável
LIGADOS = frozenset({"toxi.punir", "toxi.resultado", "garga.punir", "smurf.punir", "garga.placar", "garga.planilha", "emac.marcar",
                     "replay.planilha", "replay.drive", "replay.apagar"})


def test_so_os_tipos_ligados_podem_ser_do_app_e_o_padrao_segue_do_classico():
    assert set(donos.DONOS.values()) == {donos.CLASSICO}      # o Clássico consulta o registro do PC, não recusa em todo PC
    assert donos.PODE_SER_DO_APP == LIGADOS                   # toxi.devolver_rp segue fora
    assert donos.quem_aplica("inventado") == donos.CLASSICO
    with pytest.raises(TypeError):
        donos.DONOS[TIPO] = donos.NOVO


def test_tipo_devolvido_ao_classico_e_501_no_app_novo(tmp_path):
    m = Mundo(tmp_path)
    m.registro().definir_dono(TIPO, donos.CLASSICO)                      # a volta de emergência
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
                # os adaptadores de Caminho são os que importam o executor; só `montar_fluxo` os registra
                if caminho.endswith((os.path.join("app_unico", "caminho_novo.py"), os.path.join("app_unico", "caminho_rp.py"))):
                    proibido = False
                # quem importa cada um é conferido no teste "só o main" mais abaixo
                if caminho.endswith((os.path.join("app_unico", "caminho_garga.py"),
                                     os.path.join("app_unico", "caminho_escritas.py"),
                                     os.path.join("app_unico", "caminho_resultado.py"))):
                    proibido = False
                # B4 (leitura ao vivo) e F8 (preferências): usam o `core`, com a lista fechada conferida nos testes deles
                if caminho.endswith((os.path.join("app_unico", "leitura_report.py"),
                                     os.path.join("app_unico", "remocao_teste.py"),
                                     os.path.join("secoes", "config_garga", "api.py"))):
                    proibido &= not m.endswith("garga.core")
                # o formulário de punição usa só listas e validadores (o teste abaixo trava o que ele pode tocar)
                if os.path.join("secoes", "punir") in caminho and not any(p in m for p in sempre[2:]):
                    proibido &= m.rsplit(".", 1)[-1] not in ("core", "punicao")
                if proibido:
                    achados.append((os.path.relpath(caminho, RAIZ), m))
    assert achados == []


def test_o_formulario_de_punicao_so_toca_listas_e_validadores():
    permitido = {"security": {"carregar_criptografado"},
                 "core": {"extrair_id_limpo", "eh_id_steam", "load_local_prefs", "APP_DIR", "LOCAL_PREFS_FILE", "LOCAL_HISTORY_FILE",
                          "LOCAL_DATA_FILE", "LOG_PATH", "GC_BASE", "ultimas_linhas_do_log", "get_planilha_enviado",
                          "NIVEIS_PUNICAO", "NIVEL_BAN", "NIVEL_PADRAO", "MOTIVOS_BAN", "MOTIVO_SMURF", "MOTIVO_TOXICIDADE_BAN",
                          "MOTIVOS_PUNICAO", "MODO_SMURF", "MODO_SMURF_SEM_PUNICAO", "MODO_INVERSAO",
                          "MODO_COMPARTILHAMENTO", "MODO_TOXICIDADE", "MODO_ALERTA"},
                 "punicao": {"montar_pedido", "idade_leitura", "LETRAS", "LEITURA_MAX_SEG"}}
    pasta = os.path.join(RAIZ, "app_unico", "secoes", "punir")
    for nome in (n for n in os.listdir(pasta) if n.endswith(".py")):
        with open(os.path.join(pasta, nome), encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        for no in ast.walk(arvore):
            if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id in permitido:
                assert no.attr in permitido[no.value.id], (nome, no.value.id, no.attr)
            if isinstance(no, ast.ImportFrom) and (no.module or "").endswith((".core", ".punicao")):
                raise AssertionError((nome, "importar o módulo inteiro, para a lista acima valer", no.module))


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
    if mudou == "report":
        mundo.reports[CASO] = "999"
    else:
        mundo.ids[CASO] = {"A": "1"}
    recusa("ficha_mudou", lambda: mundo.confirmar(ident))
    assert mundo.chamadas == []


def test_sem_ficha_para(mundo):
    ident = mundo.preparar()
    del mundo.reports[CASO]
    recusa("sem_ficha", lambda: mundo.confirmar(ident))
    assert mundo.chamadas == []


def test_conta_punida_ha_pouco_so_avisa_e_o_aviso_some_em_30_min(mundo):
    mundo.confirmar(mundo.preparar())
    mundo.ids[OUTRO] = {"A": STEAM}
    mundo.t += 29 * 60
    mundo.lida = mundo.t
    assert mundo.fluxo._recente(mundo.fluxo._montar(*mundo.fluxo._entrada(mundo.corpo(OUTRO)))).startswith("A conta A já recebeu")
    assert mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO)["executada"]       # avisa, não bloqueia
    mundo.t += 31 * 60
    mundo.lida = mundo.t
    assert mundo.fluxo._recente(mundo.fluxo._montar(*mundo.fluxo._entrada(mundo.corpo(OUTRO)))) == ""


# ------------------------------------------------------------------ 5: conferência do alvo (186184)
def test_gc_de_volta_ao_historico_depois_de_salvar_nao_grava_o_segundo(mundo):
    mundo.confirmar(mundo.preparar())
    mundo.t += 16
    mundo.cabecalho = "100"      # a página voltou ao report anterior
    recusa("alvo_nao_conferido", lambda: mundo.confirmar(mundo.preparar(OUTRO), caso=OUTRO))
    assert mundo.chamadas == ["100"]
    assert mundo.estado("200", ("76561190000000002",)) is None                        # nem reservou


def _estoura(p):
    raise TimeoutError("página")


@pytest.mark.parametrize("gancho", [None, _estoura, lambda p: False, lambda p: True, lambda p: "sim", lambda p: None,
                                    lambda p: dict(p.contas), lambda p: af.Prova(p.report, {})])
def test_gancho_ausente_com_erro_ou_duvidoso_nao_reserva(mundo, gancho):
    f = mundo.novo()
    f.caminhos[TIPO] = af.Caminho(("punir",), "gc", mundo.montar, gancho, mundo.executar)
    recusa("alvo_nao_conferido", lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f))
    assert mundo.chamadas == [] and mundo.estado() is None


# ------------------------------------------------------------------ 6 e 7: registro
def test_reserva_acontece_antes_do_executor(mundo):
    vistos = []
    f = mundo.novo(executar=lambda p, g: g.gravar("A", lambda: vistos.append(mundo.estado()), lambda: None))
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

    def lento(p, g):
        g.gravar("A", lambda: (mundo.clicar(p, "A"), segurando.set(), solta.wait(5)), lambda: None)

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
    def apaga_a_reserva(p, g):
        def clique():
            con = sqlite3.connect(mundo.banco)
            con.execute("DELETE FROM acoes")
            con.commit()
            con.close()

        g.gravar("A", clique, lambda: None)

    f = mundo.novo(executar=apaga_a_reserva)
    recusa("resultado_incerto", lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f))


def test_processo_morto_no_meio_vira_incerto_e_recusa(mundo):
    codigo = ("import os,sys\nfrom toxigarga_core.acoes.registro import RegistroAcoes\n"
              "r=RegistroAcoes(sys.argv[1], agora=lambda: float(sys.argv[2]))\n"
              "r.executar_uma_vez(sys.argv[3], '100', [sys.argv[4]], lambda: os._exit(7), espaco='gc')\n")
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
    os.remove(mundo.banco)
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


def test_servidor_com_a_chave_desligada_nem_chama_o_fluxo(mundo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACOES_REAIS_LIGADAS", False)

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


# ================================================================== revisão do Cyber (29/11): G1, G2, G4 e médios
def duas(mundo, fluxo=None):
    """Prepara A e B e devolve a função que confirma."""
    f = fluxo or mundo.fluxo
    r = f.preparar(mundo.corpo(letras=["A", "B"]))
    ident = mundo.tokens.validar(r["token"], "acao")[1]["pedido"]
    return lambda: mundo.confirmar(ident, fluxo=f, letras=["A", "B"])


# ---------------------------------------------------------------- G1: a letra prova o jogador
@pytest.mark.parametrize("pagina", [{"A": "999"}, {"B": "999"}, {"A": CONTA_B, "B": STEAM}])
def test_jogadores_da_pagina_diferentes_do_arquivo_param_sem_reservar(mundo, pagina):
    mundo.pagina = pagina                                      # arquivo com os jogadores de outro report (186184)
    assert recusa("alvo_nao_conferido", duas(mundo)) == 409
    assert mundo.chamadas == [] and mundo.estado(contas=(STEAM, CONTA_B)) is None


def test_leitor_nao_consegue_ajustar_o_alvo_a_pagina(mundo):
    def troca(p):
        p.contas["A"] = "999"
        return af.Prova(p.report, {"A": "999"})

    f = mundo.novo(ler_alvo=troca)
    recusa("alvo_nao_conferido", lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f))
    assert mundo.chamadas == []


@pytest.mark.parametrize("contas", [{}, {"B": STEAM}, {"A": STEAM, "B": CONTA_B}, {"A": ""}, {"A": "nick"}, {"A": None}])
def test_ficha_sem_identificador_de_cada_letra_para(mundo, contas):
    f = mundo.novo(montar=lambda c, d, l: af.Pedido("100", contas, {}, mundo.t))
    assert recusa("conta_sem_identificador", lambda: f.preparar(mundo.corpo())) == 409


def test_duas_letras_com_a_mesma_conta_param(mundo):
    mundo.ids[CASO] = {"A": STEAM, "B": STEAM}
    recusa("conta_sem_identificador", lambda: mundo.fluxo.preparar(mundo.corpo(letras=["A", "B"])))


# ---------------------------------------------------------------- G2: reconfere a cada gravação
def _incerto_sem_repetir(mundo, confirmar, contas=(STEAM, CONTA_B)):
    assert recusa("resultado_incerto", confirmar) == 502
    assert mundo.estado(contas=contas) == "incerto"


def test_pagina_muda_entre_a_primeira_e_a_segunda_conta(mundo):
    def executar(p, g):
        g.gravar("A", lambda: mundo.clicar(p, "A"), lambda: None)
        mundo.cabecalho = "99"                                 # a GC voltou ao histórico
        g.gravar("B", lambda: mundo.clicar(p, "B"), lambda: None)

    f = mundo.novo(executar=executar)
    _incerto_sem_repetir(mundo, duas(mundo, f))
    assert mundo.cliques == [("100", "A")]


def test_confere_de_novo_depois_de_salvar(mundo):
    def executar(p, g):
        for x in "AB":
            g.gravar(x, lambda: mundo.clicar(p, x), lambda: setattr(mundo, "cabecalho", "99"))

    f = mundo.novo(executar=executar)
    _incerto_sem_repetir(mundo, duas(mundo, f))
    assert mundo.cliques == [("100", "A")]


def test_ultima_conta_tambem_e_conferida_depois_de_salvar(mundo):
    f = mundo.novo(executar=lambda p, g: g.gravar("A", lambda: mundo.clicar(p, "A"),
                                                  lambda: mundo.pagina.update(A="999")))
    _incerto_sem_repetir(mundo, lambda: mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f), (STEAM,))


def test_assenta_antes_de_conferir_o_pos_salvar(mundo):
    passos = []

    def ler(p):
        passos.append("conferir")
        return mundo.ler_alvo(p)

    f = mundo.novo(ler_alvo=ler, executar=lambda p, g: g.gravar("A", lambda: passos.append("clicar"),
                                                                lambda: passos.append("assentar")))
    mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f)
    assert passos == ["conferir", "conferir", "clicar", "assentar", "conferir"]


def _engole(mundo, p, g):
    mundo.pagina = {"A": "999"}
    try:
        g.gravar("A", lambda: mundo.clicar(p, "A"), lambda: None)
    except af.AlvoMudou:
        pass
    mundo.pagina = {}


def test_executor_que_engole_a_divergencia_nao_clica_mais_e_fica_incerto(mundo):
    def executar(p, g):
        _engole(mundo, p, g)
        g.gravar("B", lambda: mundo.clicar(p, "B"), lambda: None)

    f = mundo.novo(executar=executar)
    _incerto_sem_repetir(mundo, duas(mundo, f))
    assert mundo.cliques == []


@pytest.mark.parametrize("roteiro", ["engole_e_volta", "pula_uma", "nada", "repete", "nada_aplicado_apos_engolir",
                                     "nada_aplicado_apos_clicar", "assentar_falha", "letra_de_fora"])
def test_execucao_incompleta_ou_fora_da_guarda_nunca_vira_feito(mundo, roteiro):
    def executar(p, g):
        gravar = lambda x, assentar=lambda: None: g.gravar(x, lambda: mundo.clicar(p, x), assentar)
        if roteiro == "engole_e_volta":
            _engole(mundo, p, g)
        elif roteiro == "pula_uma":
            gravar("A")
        elif roteiro == "repete":
            gravar("A"); gravar("B")
            try:
                gravar("A")
            except af.AlvoMudou:
                pass
        elif roteiro == "nada_aplicado_apos_engolir":
            _engole(mundo, p, g)
            raise NadaAplicado()
        elif roteiro == "nada_aplicado_apos_clicar":
            gravar("A")
            raise NadaAplicado()
        elif roteiro == "assentar_falha":
            try:
                gravar("A", _estoura_sem_args)
            except TimeoutError:
                pass
            gravar("B")
        elif roteiro == "letra_de_fora":
            gravar("A"); gravar("B")
            try:
                gravar("C")
            except af.AlvoMudou:
                pass

    f = mundo.novo(executar=executar)
    _incerto_sem_repetir(mundo, duas(mundo, f))
    assert len(mundo.cliques) == len(set(mundo.cliques)) and ("100", "C") not in mundo.cliques      # nunca clica duas vezes


def _estoura_sem_args():
    raise TimeoutError("página")


def test_guarda_leva_a_decisao_ao_executor(mundo):
    vistas = []

    def executar(p, g):
        vistas.append(g.decisao)
        mundo.executar(p, g)

    f = mundo.novo(executar=executar)
    mundo.confirmar(mundo.preparar(fluxo=f), fluxo=f)
    assert vistas == ["punir"]


# ---------------------------------------------------------------- G4: por conta, inclusive reabrindo
def test_punir_a_reabrir_o_app_e_punir_a_mais_b_e_recusado(mundo):
    mundo.confirmar(mundo.preparar())
    mundo.t += 16
    r = duas(mundo, mundo.novo())()                            # app reaberto: sem a memória dos 30 min
    assert r["executada"] is False and r["estado"] == "feito" and mundo.cliques == [("100", "A")]


def test_outro_tipo_de_punicao_no_mesmo_report_e_conta_e_recusado(mundo, monkeypatch):
    mundo.confirmar(mundo.preparar())
    monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, "garga.punir": donos.NOVO}))
    mundo.registro().definir_dono("garga.punir", donos.NOVO)
    outra = mundo.novo(tipo="garga.punir")
    corpo = {**mundo.corpo(), "tipo": "garga.punir"}
    ident = mundo.tokens.validar(outra.preparar(corpo)["token"], "acao")[1]["pedido"]
    r = outra.confirmar({**corpo, "confirmacao": af.TEXTO_CONFIRMACAO}, ident)
    assert r["executada"] is False and mundo.cliques == [("100", "A")]


# ---------------------------------------------------------------- M2, M3, M4
@pytest.mark.parametrize("report", [None, "", "alt:comparar", "10a"])
def test_sem_numero_de_report_nao_existe_acao(mundo, report):
    mundo.reports[CASO] = report
    assert recusa("sem_report", lambda: mundo.fluxo.preparar(mundo.corpo())) == 409


def test_resumo_que_mudou_entre_preparar_e_confirmar_para(mundo):
    ident = mundo.preparar()
    mundo.resumo = {"resumo": "outro motivo"}
    recusa("ficha_mudou", lambda: mundo.confirmar(ident))
    assert mundo.chamadas == []


def test_resumo_que_nao_vira_json_e_sem_ficha(mundo):
    mundo.resumo = {"x": object()}
    recusa("sem_ficha", lambda: mundo.fluxo.preparar(mundo.corpo()))


@pytest.mark.parametrize("decisao", af.NAO_AGEM)
def test_decisao_que_nao_age_nao_entra_em_caminho(mundo, decisao):
    with pytest.raises(ValueError):
        mundo.novo(decisoes=("punir", decisao))
    f = mundo.novo()
    f.caminhos[TIPO] = mundo.caminho(decisoes=(decisao,))     # posto depois de construir
    recusa("decisao_invalida", lambda: f.preparar({**mundo.corpo(), "decisao": decisao}))
    f.caminhos[TIPO] = mundo.caminho(decisoes=(), decisoes_report=(decisao,))
    recusa("decisao_invalida", lambda: f.preparar({**mundo.corpo(), "decisao": decisao}))


# ---------------------------------------------------------------- M1: resolver incerto
def _incerta(mundo):
    mundo.erro = TimeoutError()
    recusa("resultado_incerto", lambda: mundo.confirmar(mundo.preparar()))
    mundo.erro = None
    mundo.t += 16
    return mundo.registro().incertos()[0][0]


def _resolvedor(mundo, **extra):
    return af.Fluxo(mundo.tokens, {}, mundo.registro, agora=lambda: mundo.t, resolver_incertos=True, **extra)


def _resolver(mundo, f, id_, decisao="nao_aplicada", trocar=None, antes=None):
    corpo = {"tipo": af.RESOLVER, "id": id_, "decisao": decisao}
    ident = mundo.tokens.validar(f.preparar(corpo)["token"], "acao")[1]["pedido"]
    if antes:
        antes()
    return f.confirmar({**corpo, "confirmacao": af.TEXTO_CONFIRMACAO, **(trocar or {})}, ident)


def test_resolver_vem_desligado(mundo):
    id_ = _incerta(mundo)
    corpo = {"tipo": af.RESOLVER, "id": id_, "decisao": "nao_aplicada"}
    assert recusa("acao_real_desligada", lambda: mundo.fluxo.preparar(corpo)) == 501
    assert mundo.estado() == "incerto"


@pytest.mark.parametrize("decisao,estado", [("aplicada", "feito"), ("nao_aplicada", "falhou")])
def test_resolver_em_dois_passos(mundo, decisao, estado):
    id_ = _incerta(mundo)
    assert _resolver(mundo, _resolvedor(mundo), id_, decisao) == {"executada": True, "estado": estado}
    assert mundo.estado() == estado


@pytest.mark.parametrize("trocar,codigo", [({"decisao": "aplicada"}, "pedido_diferente"), ({"id": 999}, "nao_esta_incerta"),
                                           ({"confirmacao": "sim"}, "confirmacao_ausente"), ({"steam": "1"}, "campos_invalidos")])
def test_resolver_recusa_pedido_trocado(mundo, trocar, codigo):
    id_ = _incerta(mundo)
    recusa(codigo, lambda: _resolver(mundo, _resolvedor(mundo), id_, trocar=trocar))
    assert mundo.estado() == "incerto"


@pytest.mark.parametrize("corpo,codigo", [({"id": "1"}, "id_invalido"), ({"id": True}, "id_invalido"),
                                          ({"decisao": "talvez"}, "decisao_invalida"), ({"id": 999}, "nao_esta_incerta")])
def test_resolver_recusa_entrada(mundo, corpo, codigo):
    id_ = _incerta(mundo)
    f = _resolvedor(mundo)
    recusa(codigo, lambda: f.preparar({"tipo": af.RESOLVER, "id": id_, "decisao": "nao_aplicada", **corpo}))


def test_resolver_vencido_ou_ja_resolvida_para(mundo):
    id_ = _incerta(mundo)
    f = _resolvedor(mundo)

    def vence():
        mundo.t += 121

    recusa("pedido_vencido", lambda: _resolver(mundo, f, id_, antes=vence))
    recusa("nao_esta_incerta", lambda: _resolver(mundo, f, id_, antes=lambda: mundo.registro().resolver_incerto(id_, True)))
    assert mundo.estado() == "feito"


def test_lista_de_pendencias_so_le_e_nao_mostra_conta(mundo, monkeypatch, tmp_path):
    from app_unico.secoes.acoes_pendentes import api
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert api.lista({}) == {"pendentes": []}
    assert not (tmp_path / "local").exists()                   # não cria nem a pasta
    abertos, conectar = [], sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda alvo, *a, **k: abertos.append(str(alvo)) or conectar(alvo, *a, **k))
    from toxigarga_core.acoes.registro import caminho_padrao
    os.makedirs(os.path.dirname(caminho_padrao()))
    r = RegistroAcoes(agora=lambda: 1000.0)                    # reserva velha, ainda "em_andamento"
    r.reservar(TIPO, "100", (STEAM,), espaco="gc", letras={STEAM: "A"})
    abertos.clear()
    resposta = api.lista({})
    assert len(abertos) == 1 and abertos[0].endswith("?mode=ro")        # abre só para ler
    assert [(x["numero"], x["letras"], x["tipo"]) for x in resposta["pendentes"]] == [("100", ["A"], TIPO)]
    assert set(resposta["pendentes"][0]) == {"id", "tipo", "numero", "letras", "desde"}
    assert STEAM not in json.dumps(resposta)
    con = sqlite3.connect(caminho_padrao())
    assert con.execute("SELECT estado FROM acoes").fetchone()[0] == "em_andamento"      # leitura não mudou o estado
    con.close()
    assert api.ROTAS_AGIR == {}
    recusa("campos_invalidos", lambda: api.lista({"x": 1}))
    with open(caminho_padrao(), "wb") as f:
        f.write(b"lixo" * 500)
    for sobra in ("-wal", "-shm"):
        if os.path.exists(caminho_padrao() + sobra):
            os.remove(caminho_padrao() + sobra)
    assert recusa("registro_indisponivel", lambda: api.lista({})) == 503


# ---------------------------------------------------------------- M5 e M6
def test_pedido_por_secao_fica_desligado_mesmo_com_a_chave_ligada(mundo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACOES_REAIS_LIGADAS", True)
    corpo = {"secao": "ferramentas_replay", "rota": "antigos_apagar", "params": {}}

    def roteiro(pedir, sessao):
        assert pedir("/api/acao/preparar", corpo, sessao) == (501, {"erro": "acao_de_secao_desligada"})
        assert pedir("/api/acao/confirmar", corpo, mundo.tokens.emitir_acao("x")[0])[0] == 501

    _pela_rede(mundo.fluxo, tmp_path, roteiro)


def test_nova_abertura_derruba_o_token_de_acao(mundo):
    token = mundo.fluxo.preparar(mundo.corpo())["token"]
    mundo.tokens.nova_abertura()
    assert mundo.tokens.validar(token, "acao") == ("ausente", None)


# ---------------------------------------------------------------- G1c: montar a partir do Caso aberto
@pytest.fixture
def fonte(monkeypatch):
    from app_unico.secoes.caso_aberto import api
    itens = [{"id": "100", "grupo": "revisao", "registro": {"jogadores": [{"id": "11"}, {"id": ""}, {"id": "33"},
                                                                          {"id": "33"}]}}]
    monkeypatch.setitem(api._fontes, "itens", lambda: itens)
    return itens, api._caso_id("100")


def test_montar_do_caso_usa_o_id_de_cada_letra(fonte):
    from app_unico.acoes_caso import montar_do_caso
    p = montar_do_caso(fonte[1], "punir", ("A",), lida_em=5.0)
    assert (p.report, dict(p.contas), p.ficha_lida_em) == ("100", {"A": "11"}, 5.0)
    assert montar_do_caso(fonte[1], "punir", ("A",)).ficha_lida_em == 0.0      # ficha salva não vale como leitura ao vivo


@pytest.mark.parametrize("letra,codigo", [("B", "jogador_sem_id"), ("E", "letra_invalida"), ("", "letra_invalida"),
                                          ("C", "jogador_repetido")])
def test_montar_do_caso_recusa(fonte, letra, codigo):
    from app_unico.acoes_caso import montar_do_caso
    recusa(codigo, lambda: montar_do_caso(fonte[1], "punir", (letra,)))


def test_montar_do_caso_que_saiu_da_revisao_para(fonte):
    from app_unico.acoes_caso import montar_do_caso
    fonte[0][0]["grupo"] = "punido"
    assert recusa("caso_nao_encontrado", lambda: montar_do_caso(fonte[1], "punir", ("A",))) == 404


def test_ficha_salva_do_caso_e_recusada_por_ficha_velha(mundo, fonte):
    from app_unico.acoes_caso import montar_do_caso
    f = mundo.novo(montar=montar_do_caso)
    corpo = mundo.corpo(fonte[1])
    ident = mundo.tokens.validar(f.preparar(corpo)["token"], "acao")[1]["pedido"]
    recusa("ficha_velha", lambda: f.confirmar({**corpo, "confirmacao": af.TEXTO_CONFIRMACAO}, ident))


# ================================================================== 8c: dono, "Nada" que grava, decisão por letra, Resultado
def test_dono_precisa_estar_virado_no_codigo_e_no_registro(mundo):
    mundo.registro().definir_dono(TIPO, donos.CLASSICO)
    assert recusa("acao_real_desligada", lambda: mundo.fluxo.preparar(mundo.corpo())) == 501
    os.remove(mundo.banco)
    os.mkdir(mundo.banco)
    assert recusa("registro_indisponivel", lambda: mundo.fluxo.preparar(mundo.corpo())) == 503


def _toxi(mundo, executar, **mais):
    mais = {"por_letra": True, "decisoes_report": ("invalido",), "grava_report": True, **mais}
    return mundo.novo(executar=executar, decisoes=("2", "ban"), **mais)


def _ir(mundo, f, decisao, letras=("A", "B"), **extra):
    corpo = {**mundo.corpo(), "decisao": decisao, "letras": list(letras), **extra}
    ident = mundo.tokens.validar(f.preparar(corpo)["token"], "acao")[1]["pedido"]
    return f.confirmar({**corpo, "confirmacao": af.TEXTO_CONFIRMACAO}, ident)


def _completo(mundo):
    def executar(p, g):
        if g.decisao != "invalido":
            for x in sorted(p.contas):
                g.gravar(x, lambda x=x: mundo.clicar(p, x), lambda: None)
        g.gravar_report(lambda: mundo.clicar(p, "report"), lambda: None)

    return executar


def test_decisao_por_letra_grava_cada_conta_e_o_resultado_uma_vez(mundo):
    assert _ir(mundo, _toxi(mundo, _completo(mundo)), {"A": "2", "B": "ban"})["executada"]
    assert mundo.cliques == [("100", "A"), ("100", "B"), ("100", "report")]
    assert mundo.estado(contas=(STEAM, CONTA_B, af.CONTA_REPORT)) == "feito"


@pytest.mark.parametrize("decisao", [{"A": "2"}, {"A": "2", "B": "nada"}, {"A": "2", "B": "invalido"},
                                     {"A": "2", "B": "ban", "C": "2"}, "nada", "sem_decisao", {"A": 2, "B": "ban"}])
def test_decisao_por_letra_invalida(mundo, decisao):
    f = _toxi(mundo, _completo(mundo))
    recusa("decisao_invalida", lambda: f.preparar({**mundo.corpo(), "decisao": decisao, "letras": ["A", "B"]}))


def test_decisao_por_letra_so_onde_o_caminho_aceita_e_trocada_e_403(mundo):
    f = _toxi(mundo, _completo(mundo), por_letra=False)
    recusa("decisao_invalida", lambda: f.preparar({**mundo.corpo(), "decisao": {"A": "2"}}))
    f = _toxi(mundo, _completo(mundo))
    corpo = {**mundo.corpo(), "decisao": {"A": "2"}}
    ident = mundo.tokens.validar(f.preparar(corpo)["token"], "acao")[1]["pedido"]
    recusa("pedido_diferente", lambda: f.confirmar({**corpo, "decisao": {"A": "ban"},
                                                    "confirmacao": af.TEXTO_CONFIRMACAO}, ident))
    assert mundo.cliques == []


def test_invalido_so_grava_o_resultado(mundo):
    assert _ir(mundo, _toxi(mundo, _completo(mundo)), "invalido")["executada"]
    assert mundo.cliques == [("100", "report")]
    mundo.t += 1900
    mundo.lida = mundo.t
    r = _ir(mundo, _toxi(mundo, _completo(mundo)), {"B": "2"}, letras=("B",))      # depois, ninguém é punido nele
    assert r["executada"] is False and len(mundo.cliques) == 1


def test_invalido_nao_pode_clicar_em_conta(mundo):
    def executar(p, g):
        g.gravar("A", lambda: mundo.clicar(p, "A"), lambda: None)
        g.gravar_report(lambda: mundo.clicar(p, "report"), lambda: None)

    recusa("resultado_incerto", lambda: _ir(mundo, _toxi(mundo, executar), "invalido"))
    assert mundo.cliques == []


@pytest.mark.parametrize("roteiro", ["antes_das_letras", "duas_vezes", "sem_resultado", "cabecalho_antes",
                                     "cabecalho_depois", "conta_falhou"])
def test_resultado_so_no_fim_uma_vez_e_com_o_cabecalho(mundo, roteiro):
    def executar(p, g):
        letra = lambda x: g.gravar(x, lambda: mundo.clicar(p, x), lambda: None)
        resultado = lambda assentar=lambda: None: g.gravar_report(lambda: mundo.clicar(p, "report"), assentar)
        if roteiro == "antes_das_letras":
            letra("A"); resultado()
        letra("A")
        if roteiro == "conta_falhou":
            mundo.pagina = {"B": "999"}
            try:
                letra("B")
            except af.AlvoMudou:
                mundo.pagina = {}
        else:
            letra("B")
        if roteiro == "cabecalho_antes":
            mundo.cabecalho = "99"
        if roteiro == "cabecalho_depois":
            resultado(lambda: setattr(mundo, "cabecalho", "99"))
        elif roteiro != "sem_resultado":
            resultado()
        if roteiro == "duas_vezes":
            resultado()

    recusa("resultado_incerto", lambda: _ir(mundo, _toxi(mundo, executar), {"A": "2", "B": "ban"}))
    quantos = mundo.cliques.count(("100", "report"))
    assert quantos == (1 if roteiro in ("duas_vezes", "cabecalho_depois") else 0)


def test_conta_e_conferida_na_pagina_do_jogador(mundo):
    vistos = []

    def ler_conta(p, letra):
        vistos.append(letra)
        return "999" if (letra == "B" and vistos.count("B") == 1) else p.contas[letra]

    f = _toxi(mundo, _completo(mundo), ler_conta=ler_conta)
    recusa("resultado_incerto", lambda: _ir(mundo, f, {"A": "2", "B": "ban"}))
    assert vistos == ["A", "A", "B"] and mundo.cliques == [("100", "A")]


@pytest.mark.parametrize("gancho", [_estoura, lambda p, x: None, lambda p, x: True])
def test_pagina_do_jogador_duvidosa_nao_clica(mundo, gancho):
    f = _toxi(mundo, _completo(mundo), ler_conta=(lambda p, x: gancho(p)) if gancho is _estoura else gancho)
    recusa("resultado_incerto", lambda: _ir(mundo, f, {"A": "2"}, letras=("A",)))
    assert mundo.cliques == []


def test_divergencia_mostra_o_resumo_e_nao_da_token(mundo):
    f = mundo.novo(montar=lambda c, d, l: af.Pedido("100", {"A": STEAM}, {"x": 1}, mundo.t, True))
    assert f.preparar(mundo.corpo()) == {"bloqueado": True, "resumo": {"x": 1}}
    assert f._pendentes == {}


def test_divergencia_que_aparece_no_confirmar_para(mundo):
    estado = {"d": False}
    f = mundo.novo(montar=lambda c, d, l: af.Pedido("100", {"A": STEAM}, {}, mundo.t, estado["d"]))
    ident = mundo.preparar(fluxo=f)
    estado["d"] = True
    recusa("ficha_mudou", lambda: mundo.confirmar(ident, fluxo=f))
    assert mundo.cliques == []


def test_conta_zero_e_reservada_ao_resultado(mundo):
    mundo.ids[CASO] = {"A": "0"}
    recusa("conta_sem_identificador", lambda: mundo.fluxo.preparar(mundo.corpo()))


def test_dados_extras_entram_no_resumo_e_no_hash(mundo):
    f = _toxi(mundo, _completo(mundo), campos=("prova",))
    corpo = {**mundo.corpo(), "decisao": "2", "dados": {"prova": "http://x"}}
    r = f.preparar(corpo)
    assert r["resumo"]["dados"] == {"prova": "http://x"}
    ident = mundo.tokens.validar(r["token"], "acao")[1]["pedido"]
    recusa("pedido_diferente", lambda: f.confirmar({**corpo, "dados": {"prova": "http://y"},
                                                    "confirmacao": af.TEXTO_CONFIRMACAO}, ident))
    assert mundo.cliques == []


@pytest.mark.parametrize("extra", [{}, {"dados": {}}, {"dados": {"prova": 1}}, {"dados": {"prova": "x" * 2001}},
                                   {"dados": {"prova": "x", "steam": "1"}}, {"dados": "x"}])
def test_dados_fora_do_contrato(mundo, extra):
    f = _toxi(mundo, _completo(mundo), campos=("prova",))
    longo = len(str((extra.get("dados") or {"prova": ""}) if isinstance(extra.get("dados"), dict) else "")) > 2000
    recusa("texto_longo_demais" if longo else "dados_invalidos", lambda: f.preparar({**mundo.corpo(), "decisao": "2", **extra}))
    recusa("dados_invalidos", lambda: mundo.fluxo.preparar({**mundo.corpo(), "dados": {"prova": "x"}}))


def test_caminho_sem_campos_recusa_ate_dados_vazio_e_report_nada(mundo):
    recusa("dados_invalidos", lambda: mundo.fluxo.preparar({**mundo.corpo(), "dados": {}}))
    with pytest.raises(ValueError):
        mundo.novo(decisoes_report=("nada",))


@pytest.mark.parametrize("lidas,ok", [(["100", "100"], True), (["99", "100"], False), (["100", "99"], False),
                                      ([None, "100"], False), ([100, 100], False), ([TimeoutError(), "100"], False)])
def test_resultado_conferido_pelo_numero_na_pagina_do_executor(mundo, lidas, ok):
    fila = list(lidas)

    def ler():
        v = fila.pop(0)
        if isinstance(v, Exception):
            raise v
        return v

    f = _toxi(mundo, lambda p, g: g.gravar_report(lambda: mundo.clicar(p, "report"), lambda: None, ler))
    if ok:
        assert _ir(mundo, f, "invalido")["executada"] and fila == []
    else:
        recusa("resultado_incerto", lambda: _ir(mundo, f, "invalido"))
        assert len(mundo.cliques) == (1 if lidas[0] == "100" else 0)


def test_so_o_main_importa_o_caminho_real():
    """A exceção de `caminho_novo.py` no teste de executores vale para uma porta só: `__main__.ligar_acoes`."""
    achados = [os.path.relpath(os.path.join(base, n), RAIZ).replace(os.sep, "/")
               for base, _, nomes in os.walk(os.path.join(RAIZ, "app_unico")) for n in nomes
               if n.endswith(".py") and n != "caminho_novo.py"
               and any("caminho_novo" in m for m in _importados(os.path.join(base, n)))]
    assert sorted(achados) == ["app_unico/__main__.py", "app_unico/caminho_garga.py", "app_unico/caminho_resultado.py"]
    assert [n for base, _, nomes in os.walk(os.path.join(RAIZ, "app_unico")) for n in nomes
            if n.endswith(".py") and any(m.split(".")[-1] == "caminho_resultado"
                                         for m in _importados(os.path.join(base, n)))] == ["caminho_novo.py"]
    for adaptador in ("caminho_garga", "caminho_escritas", "caminho_replay"):          # só a montagem os alcança
        quem = [n for base, _, nomes in os.walk(os.path.join(RAIZ, "app_unico")) for n in nomes
                if n.endswith(".py") and any(m.split(".")[-1] == adaptador
                                             for m in _importados(os.path.join(base, n)))]
        assert quem == ["caminho_novo.py"], adaptador
    codigo = "import sys, app_unico.__main__ as m; m.montar(8779); assert 'app_unico.caminho_novo' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, timeout=120).returncode == 0


def test_a_tela_de_incertas_conhece_todos_os_tipos_do_registro():
    tela = open(os.path.join(RAIZ, "web", "app-unico", "src", "punir", "TelaIncertas.tsx"), encoding="utf-8").read()
    assert [t for t in donos.DONOS if f'"{t}":' not in tela] == []


# ---------------------------------------------------------------- conta extra: o denunciante ("R")
DENUNCIANTE = "76561190000000009"


def _com_extra(mundo, executar=None, letra_extra="R", extra=DENUNCIANTE, **mais):
    def montar(c, d, l):
        contas = {x: mundo.ids[c][x] for x in l}
        return af.Pedido("100", {**contas, "R": extra}, {}, mundo.t)

    return _toxi(mundo, executar or _completo(mundo), montar=montar, letra_extra=letra_extra, **mais)


def test_denunciante_e_conferido_reservado_e_gravado_como_as_letras(mundo):
    assert _ir(mundo, _com_extra(mundo), {"A": "2"}, letras=("A",))["executada"]
    assert mundo.cliques == [("100", "A"), ("100", "R"), ("100", "report")]
    assert mundo.estado(contas=(STEAM, DENUNCIANTE, af.CONTA_REPORT)) == "feito"
    assert not mundo.registro().reservar(TIPO, "100", [DENUNCIANTE], espaco="gc").ok


@pytest.mark.parametrize("troca", [{"letra_extra": ""}, {"letra_extra": "X"}, {"extra": STEAM}, {"extra": "0"},
                                   {"extra": ""}])
def test_denunciante_fora_da_regra_nao_monta(mundo, troca):
    f = _com_extra(mundo, **troca)
    recusa("conta_sem_identificador",
           lambda: f.preparar({**mundo.corpo(), "decisao": {"A": "2"}, "letras": ["A"]}))


def test_invalido_nunca_avisa_o_denunciante(mundo):
    f = _com_extra(mundo)
    recusa("conta_sem_identificador", lambda: f.preparar({**mundo.corpo(), "decisao": "invalido"}))


def test_denunciante_diferente_na_pagina_nao_reserva(mundo):
    mundo.pagina = {"R": "999"}
    f = _com_extra(mundo)
    recusa("alvo_nao_conferido", lambda: _ir(mundo, f, {"A": "2"}, letras=("A",)))
    assert mundo.cliques == [] and mundo.estado(contas=(STEAM, DENUNCIANTE, af.CONTA_REPORT)) is None


def test_denunciante_pedido_e_nao_gravado_fica_incerto(mundo):
    def executar(p, g):
        g.gravar("A", lambda: mundo.clicar(p, "A"), lambda: None)
        g.gravar_report(lambda: mundo.clicar(p, "report"), lambda: None)

    recusa("resultado_incerto", lambda: _ir(mundo, _com_extra(mundo, executar), {"A": "2"}, letras=("A",)))
    assert ("100", "report") not in mundo.cliques
