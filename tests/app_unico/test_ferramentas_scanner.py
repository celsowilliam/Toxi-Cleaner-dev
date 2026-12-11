"""Ferramentas > Scanner (passo 4, só leitura). O motor do Garga é trocado por um falso (nenhum navegador, rede ou login); os
resultados são fichas FALSAS no formato do Scanner (a anonimização do EMAC real ainda não existe em tests/fixtures)."""
import asyncio
import json
import logging
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime

import pytest

from app_unico import config
from app_unico.contrato import ErroDeRota, Registro, carregar_secoes
from app_unico.secoes.ferramentas_scanner import api
from modulos.garga import core

STEAM_A, STEAM_B, STEAM_C = "76561198000000001", "76561198000000002", "76561198000000003"
HOJE = datetime(2026, 11, 26)
UUID_GENERICO = "00000000-0000-0000-0000-000000000000"


def hw(tipo, valor, primeiro="10/10/2026 10:00:00", ultimo="20/11/2026 22:00:00"):
    return {"tipo": tipo, "valor": valor, "primeiro": primeiro, "ultimo": ultimo}


def jogador(steam, gc, nick, hwids, pcs=None, ban=None, criado="01/03/2025 10:00:00", voz=None, contas=None):
    p = {"steam_id": steam, "gc_id": gc, "nick": nick, "nome": "NOME SECRETO", "email": "segredo@exemplo.test", "criado_em": criado,
         "horas_cs": "120", "verificado": True, "assinante_tipo": "Não", "titular_pagamento": "TITULAR SECRETO",
         "partidas_lista": ["11/2026 - 12 partidas jogadas", "10/2026 - 30 partidas jogadas"], "score_details": {}, "hw": {},
         "hw_dates": {}, "voz": voz, "banido": bool(ban), "motivo_ban": "Smurf" if ban else "", "ban_detalhe": ban or "",
         "ban_data": "2026-11-10 10:00:00" if ban else "", "ban_ate": "", "ban_por": "",
         "emac": {"hwids": hwids, "pcs": pcs or [], "ips": [{"ip": "203.0.113.9"}], "contas": contas or [], "ultimo_login": "20/11/2026 22:00:00"}}
    return p


def resultados():
    a = jogador(STEAM_A, "9000001", "ContaUm", [hw("MOTHERBOARD", "ASUS (SERIAL: AB12CD34)"), hw("SYSTEM UUID", UUID_GENERICO),
                hw("WINDOWS", "WINCODE1234567890")], pcs=[{"nome": "PC-DO-JOAO", "cpu": "i5", "gpu": "RTX", "ram": "16000", "windows": "11", "data": "10/10/2026 10:00:00"}],
                contas=[{"steam": STEAM_A, "conta": "loginum", "ultimo": "20/11/2026 22:00:00"}], criado="01/01/2025 10:00:00")
    b = jogador(STEAM_B, "9000002", "ContaDois", [hw("MOTHERBOARD", "ASUS (SERIAL: AB12CD34)"), hw("SYSTEM UUID", UUID_GENERICO),
                hw("WINDOWS", "OUTROWIN987654321")], pcs=[{"nome": "PC-DO-JOAO", "cpu": "i5", "gpu": "RTX", "ram": "16000", "windows": "11", "data": "12/10/2026 10:00:00"}],
                ban="Smurf confirmado", criado="01/06/2026 10:00:00")
    c = jogador(STEAM_C, "9000003", "ContaTres", [hw("MOTHERBOARD", "GIGABYTE (SERIAL: ZZ99)")], criado="01/09/2026 10:00:00",
                voz=[{"parceiro": STEAM_A, "score": 0.12, "smurf": False, "categorizado": False, "hwid": True, "ip": False, "data": "2026-11-01"}])
    return [a, b, c]


# ------------------------------------------------------------------ motor falso
class MotorFalso(threading.Thread):
    """Põe na fila o que o `GargaWorker` poria. `eventos` é a lista; `segurar` (Event) faz esperar antes do 'fim'."""
    criados = []

    def __init__(self, ids, fila, evento_login, busca_profunda, limite, invisivel, eventos=None, segurar=None):
        super().__init__(daemon=True)
        self.args = (ids, busca_profunda, limite, invisivel)
        self.fila, self.eventos, self.segurar = fila, eventos, segurar
        MotorFalso.criados.append(self)

    def run(self):
        for ev in self.eventos or []:
            self.fila.put(ev)
            if ev[0] == "pedir_login" and self.segurar is not None:
                self.segurar.wait(5)


@pytest.fixture(autouse=True)
def limpo():
    MotorFalso.criados = []
    api._reiniciar()
    api._definir_worker(None)
    yield
    api._definir_worker(None)
    api._reiniciar()


def _esperar(condicao, prazo=5.0):
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False


def _tudo():
    return [("progresso", 0, 3, f"[Aba 1] Extraindo dados de {STEAM_A}..."), ("progresso_extra", f"EMACLAB: Steam {STEAM_A}"),
            ("toast", f"Steam {STEAM_B} lido", "info")] + [("resultado", r) for r in resultados()] + [("progresso", 3, 3, "ok"), ("fim",)]


# ------------------------------------------------------------------ entrada
@pytest.mark.parametrize("params", [None, "x", {}, {"entradas": []}, {"entradas": "x"}, {"entradas": [1]}, {"entradas": [""]},
                                    {"entradas": ["sem id aqui"]}, {"entradas": ["x" * 400]}, {"entradas": ["9000001"] * 1 + ["a"] * 13},
                                    {"entradas": ["9000001"], "limite": -1}, {"entradas": ["9000001"], "limite": 99},
                                    {"entradas": ["9000001"], "limite": True}, {"entradas": ["9000001"], "invisivel": "sim"}])
def test_pedido_invalido_nao_inicia_nada(params):
    with pytest.raises(ErroDeRota) as e:
        api.rota_iniciar(params)
    assert e.value.status == 400 and MotorFalso.criados == [] and api.rota_estado({})["estado"] == "parado"


def test_entradas_viram_ids_sem_repetir_e_a_busca_cruzada_fica_ligada():
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=[("fim",)]))
    r = api.rota_iniciar({"entradas": [STEAM_A, "https://gamersclub.com.br/player/9000002", "9000002", f"EMAC {STEAM_A}"], "limite": 5})
    assert r == {"iniciado": True, "contas_pedidas": 2}
    ids, profunda, limite, invisivel = MotorFalso.criados[0].args
    assert ids == [STEAM_A, "9000002"] and profunda is True and limite == 5 and invisivel is True


# ------------------------------------------------------------------ estado
def test_varredura_completa_sem_vazar_texto_do_motor():
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=_tudo()))
    api.rota_iniciar({"entradas": [STEAM_A, STEAM_B, STEAM_C]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "pronto")
    f = api.rota_estado({})
    assert f["contas"] == 3 and (f["feitos"], f["total"]) == (3, 3) and f["mensagem"] == "Leitura concluída."
    assert STEAM_A not in json.dumps(f) and STEAM_B not in json.dumps(f)       # textos de progresso e toast ficam de fora


def test_login_no_meio_muda_o_estado_e_a_janela_so_vem_para_a_frente():
    segurar = threading.Event()
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=[("pedir_login",), ("login_resolvido",), ("fim",)], segurar=segurar))
    api.rota_iniciar({"entradas": [STEAM_A]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "login")
    assert "janela do navegador" in api.rota_estado({})["mensagem"]
    assert api.rota_trazer_janela({}) == {"pedido": True} and api._atual.evento_login.is_set()
    segurar.set()
    assert _esperar(lambda: api.rota_estado({})["estado"] == "pronto")
    assert api.rota_trazer_janela({}) == {"pedido": False}


def test_uma_varredura_por_vez_e_limpar_so_depois():
    segurar = threading.Event()
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=[("pedir_login",), ("fim",)], segurar=segurar))
    api.rota_iniciar({"entradas": [STEAM_A]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "login")
    for chamada in (lambda: api.rota_iniciar({"entradas": [STEAM_B]}), lambda: api.rota_limpar({})):
        with pytest.raises(ErroDeRota) as e:
            chamada()
        assert (e.value.status, e.value.codigo) == (409, "varredura_em_andamento")
    assert len(MotorFalso.criados) == 1
    segurar.set()
    assert _esperar(lambda: api.rota_estado({})["estado"] == "pronto")
    assert api.rota_limpar({}) == {} and api.rota_estado({})["estado"] == "parado"


@pytest.mark.parametrize("msg,codigo", [(core.MSG_PERFIL_EM_USO, "perfil_em_uso"), ("Operação cancelada: navegador fechado.", "navegador_fechado"),
                                        (f"Erro na varredura: falha com {STEAM_A} em fulano@exemplo.test", "erro")])
def test_erro_do_motor_vira_codigo_curto_sem_o_texto_original(msg, codigo):
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=[("erro", msg)]))
    api.rota_iniciar({"entradas": [STEAM_A]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "erro")
    f = api.rota_estado({})
    assert f["codigo"] == codigo and STEAM_A not in json.dumps(f) and "exemplo.test" not in json.dumps(f)


def test_motor_que_morre_sem_avisar_nao_deixa_a_tela_esperando():
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=[]))
    api.rota_iniciar({"entradas": [STEAM_A]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "erro")


def test_dois_pedidos_ao_mesmo_tempo_criam_uma_varredura_so():
    """A checagem 'já tem uma' e a criação da nova são um passo só. A fábrica demora um instante (como abrir o motor) para
    dar tempo ao segundo pedido de passar pela checagem; sem a trava de módulo os dois criam varredura."""
    segurar = threading.Event()

    def fabrica(*a):
        time.sleep(0.15)
        return MotorFalso(*a, eventos=[("pedir_login",), ("fim",)], segurar=segurar)
    api._definir_worker(fabrica)
    resultados_, barreira = [], threading.Barrier(2)

    def pedir():
        barreira.wait()
        try:
            resultados_.append(api.rota_iniciar({"entradas": [STEAM_A]}))
        except ErroDeRota as e:
            resultados_.append((e.status, e.codigo))
    ts = [threading.Thread(target=pedir) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    segurar.set()
    assert len(MotorFalso.criados) == 1
    assert sorted(map(str, resultados_)) == sorted([str({"iniciado": True, "contas_pedidas": 1}), str((409, "varredura_em_andamento"))])


# ------------------------------------------------------------------ F4: o PerfilGarga de verdade, com outro processo
def _outro_processo(perfil, segundos=8):
    codigo = ("import sys, time; sys.path.insert(0, %r)\nfrom toxigarga_core.seguranca.perfil_lock import ReservaPerfil\n"
              "r = ReservaPerfil(%r)\nprint(r.adquirir(2), flush=True)\ntime.sleep(%d)\n" % (config.RAIZ_REPOSITORIO, perfil, segundos))
    p = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "True"
    return p


def test_f4_com_o_perfil_em_uso_o_motor_de_verdade_nao_abre_nada(tmp_path, monkeypatch):
    perfil = tmp_path / "PerfilGarga"
    perfil.mkdir()
    monkeypatch.setattr(core, "SESSAO_PATH", str(perfil))
    monkeypatch.setattr(core, "ESPERA_LIBERAR_NAVEGADOR", 0.6)
    aberturas = []
    monkeypatch.setitem(sys.modules, "playwright.async_api", type("M", (), {"async_playwright": lambda: aberturas.append(1)}))
    outro = _outro_processo(str(perfil))
    try:
        r = api.rota_iniciar({"entradas": [STEAM_A, STEAM_B]})          # motor REAL (GargaWorker)
        assert r["iniciado"] is True
        assert _esperar(lambda: api.rota_estado({})["estado"] == "erro", 10)
        f = api.rota_estado({})
        assert f["codigo"] == "perfil_em_uso" and "Nada foi aberto" in f["mensagem"] and aberturas == []
        assert not core._lock_navegador.locked()
    finally:
        outro.kill()
        outro.wait()


# ------------------------------------------------------------------ F3: a espera do login tem limite
def test_f3_login_do_scanner_desiste_em_10_minutos_e_solta_as_outras_abas(monkeypatch):
    import toxigarga_core.seguranca.login as lg
    monkeypatch.setattr(lg, "ESPERA_LOGIN_S", 0.05)
    w = core.GargaWorker([STEAM_A], queue.Queue(), threading.Event(), True, 0, True)
    chamadas = []

    class Pagina:
        async def wait_for_timeout(self, ms):
            await asyncio.sleep(0.01)

        def is_closed(self):
            return False

        def __getattr__(self, nome):
            async def anota(*a, **k):
                chamadas.append(nome)
            return anota

    async def trazer(pagina):
        pass

    async def estado(pagina):
        return "faça login", "login", "https://gamersclub.com.br/login"
    monkeypatch.setattr(w, "_trazer_janela", trazer)
    monkeypatch.setattr(core, "_estado_pagina", estado)
    monkeypatch.setattr(core, "_precisa_login", lambda *a: True)

    async def rodar():
        w._liberado = asyncio.Event()
        w._liberado.set()
        try:
            await w._aguardar_login(Pagina(), "https://gamersclub.com.br/admins")
        finally:
            return w._liberado.is_set()
    with pytest.raises(RuntimeError, match="10 minutos"):
        async def so_o_erro():
            w._liberado = asyncio.Event()
            w._liberado.set()
            await w._aguardar_login(Pagina(), "https://gamersclub.com.br/admins")
        asyncio.run(so_o_erro())
    assert asyncio.run(rodar()) is True                                  # `_liberado` volta (as outras abas não ficam presas)
    assert chamadas == []                                                # nunca clicou nem digitou


# ------------------------------------------------------------------ saída: contas, matriz, resumo
def test_contas_so_levam_o_que_a_tela_precisa():
    contas = api.contas_do_scanner(resultados(), HOJE)
    assert [c["letra"] for c in contas] == ["A", "B", "C"]                  # da mais antiga para a mais nova
    a, b, c = contas
    assert a["nick"] == "ContaUm" and a["steam_id"] == STEAM_A and a["login_steam"] == "loginum" and a["ban"] is None
    assert b["ban"]["rotulo"] == "Smurf" and "2026" in b["ban"]["data"] or b["ban"]["data"]
    assert a["partidas_meses"][0] == ["Nov/26", 12] and a["partidas_meses"][1] == ["Out/26", 30]
    assert c["voz"]["texto"] == "1 par"
    texto = json.dumps(contas)
    for proibido in ("TITULAR SECRETO", "203.0.113.9"):          # nome e e-mail passaram a ir na rota `contas` (11/12, pedido do dono)
        assert proibido not in texto
    assert a["nome"] == "NOME SECRETO" and a["email"] == "segredo@exemplo.test" and a["partidas_horarios"] == []


def test_maquinas_do_emac_por_conta_e_horarios_das_partidas():
    rs = resultados()
    rs[0]["partidas_horarios"] = [{"data": "02/06/2026 17:05", "lobby": "28442655"}, {"data": "lixo", "lobby": "1"},
                                  {"data": "04/06/2026 21:10", "lobby": "abc"}, {"data": "04/06/2026 21:10", "lobby": "28461002"}]
    contas = api.contas_do_scanner(rs, HOJE)
    assert [m["lobby"] for m in contas[0]["partidas_horarios"]] == ["28461002", "28442655"]      # só os válidos, do mais novo ao mais antigo
    assert contas[0]["partidas_horarios"][0]["data"] == "2026-06-04T21:10:00"
    maq = api.maquinas_do_scanner(rs)
    assert sorted(maq) == ["A", "B", "C"] and maq["A"][0]["nome"] == "PC-DO-JOAO" and maq["A"][0]["data"] == "2026-10-10T10:00:00"
    assert maq["B"][0]["data"] == "2026-10-12T10:00:00"


def test_matriz_de_hardware_marca_o_que_bate_e_nunca_o_generico():
    m = api.matriz_do_scanner(resultados(), "hardware")
    por = {(ln["tipo"], ln["valor"]): ln for ln in m["linhas"]}
    placa = por[("MOTHERBOARD", "ASUS (SERIAL: AB12CD34)")]
    assert placa["bate"] is True and sorted(placa["celulas"]) == ["A", "B"] and placa["rotulo"] == "Placa-mãe"
    assert placa["celulas"]["A"]["ultimo"] == "2026-11-20T22:00:00"
    uuid = por[("SYSTEM UUID", UUID_GENERICO)]
    assert uuid["generica"] is True and uuid["bate"] is False and uuid["contas"] == 2   # aparece nas duas, mas não vale como vínculo
    assert por[("MOTHERBOARD", "GIGABYTE (SERIAL: ZZ99)")]["bate"] is False


def test_matriz_de_windows_pc_e_voz():
    assert [ln["bate"] for ln in api.matriz_do_scanner(resultados(), "windows")["linhas"]] == [False, False]
    pc = api.matriz_do_scanner(resultados(), "pc")["linhas"]
    assert len(pc) == 1 and pc[0]["valor"] == "PC-DO-JOAO" and pc[0]["bate"] is True and "i5" in pc[0]["celulas"]["A"]["detalhe"]
    voz = api.matriz_do_scanner(resultados(), "voz")["linhas"]
    assert len(voz) == 1 and voz[0]["no_scan"] is True and voz[0]["pares"]["C"]["score"] == 0.12
    assert voz[0]["pares"]["C"]["status"] == "aguardando" and voz[0]["pares"]["C"]["hwid"] is True


def test_resumo_vinculos_batem_e_texto_para_copiar():
    r = api.resumo_do_scanner(resultados(), HOJE)
    assert r["batem"]["hardware"] == 1 and r["batem"]["pc"] == 1 and r["batem"]["windows"] == 0 and r["batem"]["voz"] == 1
    assert r["vinculos"] == [{"a": "A", "b": "B", "windows": 0, "hardware": 1, "pcs": 1}]
    assert r["ligadas"]["lidas"] == 3 and r["texto"].startswith("3 contas") and "BANIDA" in r["texto"]
    assert "segredo@exemplo.test" not in json.dumps(r)


def test_mais_contas_que_letras_recusa_em_vez_de_cortar():
    muitas = [jogador(f"7656119800000{n:04d}", str(9100000 + n), f"N{n}", []) for n in range(27)]
    with pytest.raises(ErroDeRota) as e:
        api.contas_do_scanner(muitas, HOJE)
    assert e.value.status == 409 and e.value.codigo == "contas_demais"


# ------------------------------------------------------------------ rotas dos resultados e servidor
def test_resultados_sem_varredura_dao_409():
    for rota, params in ((api.rota_contas, {}), (api.rota_matriz, {"filtro": "hardware"}), (api.rota_resumo, {})):
        with pytest.raises(ErroDeRota) as e:
            rota(params)
        assert (e.value.status, e.value.codigo) == (409, "sem_resultado")


@pytest.mark.parametrize("params", [{}, {"filtro": "ip"}, {"filtro": "email"}, {"filtro": "hardware", "ordem": "x"}, None])
def test_matriz_so_aceita_filtros_conhecidos_e_nunca_ip_ou_email(params):
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=_tudo()))
    api.rota_iniciar({"entradas": [STEAM_A, STEAM_B]})
    assert _esperar(lambda: api.rota_estado({})["estado"] == "pronto")
    with pytest.raises(ErroDeRota) as e:
        api.rota_matriz(params)
    assert e.value.status == 400


def test_secao_carrega_so_com_rotas_de_leitura():
    reg = carregar_secoes()
    assert "ferramentas_scanner" not in reg.falhas
    rotas = {(r, e) for s, r, e in reg.listar() if s == "ferramentas_scanner"}
    assert rotas == {(n, "ler") for n in api.ROTAS_LER} and api.ROTAS_AGIR == {}


@pytest.fixture
def registro():
    reg = Registro()
    reg.adicionar("ferramentas_scanner", ler=api.ROTAS_LER)
    return reg


def test_pelo_servidor_token_ler_funciona_e_sem_token_nao(pedir, sessao):
    assert pedir("POST", "/api/ferramentas_scanner/estado", {}).status == 401
    r = pedir("POST", "/api/ferramentas_scanner/estado", {}, token=sessao)
    assert r.status == 200 and r.json()["estado"] == "parado"
    r = pedir("POST", "/api/ferramentas_scanner/iniciar", {"entradas": []}, token=sessao)
    assert r.status == 400 and r.json() == {"erro": "informe_de_1_a_12_contas"}
    r = pedir("POST", "/api/ferramentas_scanner/matriz", {"filtro": "hardware"}, token=sessao)
    assert r.status == 409 and r.json() == {"erro": "sem_resultado"}


def test_pelo_servidor_o_fluxo_inteiro_e_o_log_sem_dado_de_jogador(pedir, sessao, caplog):
    api._definir_worker(lambda *a: MotorFalso(*a, eventos=_tudo()))
    with caplog.at_level(logging.DEBUG):
        assert pedir("POST", "/api/ferramentas_scanner/iniciar", {"entradas": [STEAM_A, STEAM_B, STEAM_C]}, token=sessao).status == 200
        assert _esperar(lambda: pedir("POST", "/api/ferramentas_scanner/estado", {}, token=sessao).json()["estado"] == "pronto")
        m = pedir("POST", "/api/ferramentas_scanner/matriz", {"filtro": "hardware"}, token=sessao)
        c = pedir("POST", "/api/ferramentas_scanner/contas", {}, token=sessao)
    assert m.status == 200 and any(ln["bate"] for ln in m.json()["linhas"]) and c.status == 200
    for dado in (STEAM_A, STEAM_B, "ContaUm", "AB12CD34", "PC-DO-JOAO", "segredo@exemplo.test"):
        assert dado not in caplog.text, dado


def test_o_modulo_so_le_nada_de_acao_real_nem_de_outro_motor():
    import inspect
    fonte = inspect.getsource(api).lower()
    for proibido in ("selenium", "cx.gamersclub", "obsidian", "senhas.md", "categorizar", "punicao", "enforcer", "aplicar"):
        assert proibido not in fonte, proibido


def test_a_letra_a_e_a_primeira_conta_digitada():
    """As abas do robô terminam fora de ordem; trocar as letras confundiria a ficha com a punição por letra."""
    from app_unico.secoes.ferramentas_scanner import api as scan

    lidas = [{"gc_id": "999", "steam_id": "x"}, {"gc_id": "222", "steam_id": "y"}, {"gc_id": "1", "steam_id": "111"}]
    assert [r["gc_id"] for r in scan.na_ordem_pedida(lidas, ["111", "222"])] == ["1", "222", "999"]
