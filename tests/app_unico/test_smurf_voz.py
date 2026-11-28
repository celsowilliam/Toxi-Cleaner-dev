"""Faixa VOZ do Smurf único. Sem rede, sem navegador, sem demo real: backend falso e, quando o Replay GC está na pasta ao lado,
o `smurf.py` DE VERDADE só para provar as regras (2 h, 7 dias) numa pasta temporária. Nenhum trabalho (`em_loop`) é ligado."""
import json
import os
import re
import subprocess
import sys
import time

import pytest

from app_unico import contrato
from app_unico.arquivos import IndiceArquivos
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.smurf_voz import adaptador, api

STEAM_A, STEAM_B, STEAM_C = "76561190000000001", "76561190000000002", "76561190000000003"
GC = {"A": "100001", "B": "100002", "C": "100003"}
REPLAY_EXISTE = os.path.isfile(os.path.join(adaptador.pasta_replay(), "smurf.py"))


def ficha_falsa(letras="ABC", sem_id=()):
    contas = {l: {"emac": {"gc_id": "" if l in sem_id else GC[l], "nick": "apelido falso"}} for l in letras}
    return {"estado": "pronto", "steams": [STEAM_A, STEAM_B, STEAM_C][:len(letras)], "contas": contas}


# ---------------------------------------------------------------- backend falso
class Falso:
    VALIDADE, LISTADAS, INICIAIS, MAX_JOGADORES = 7200, 3, 2, 4
    VENCIDA = "Passou dos 7 dias: a GC não tem mais a demo desta partida para baixar."

    def __init__(self, pasta):
        self.PASTA, self.chamadas, self.dados = str(pasta), [], {}

    def valido(self, cmp):
        import re
        return bool(re.fullmatch(r"smurf_[0-9a-f]{8}", str(cmp)))

    def ler(self, cmp):
        if cmp not in self.dados:
            raise FileNotFoundError
        return dict(self.dados[cmp])

    def lista(self):
        return [dict(d) for d in self.dados.values()]

    def nova(self, entradas):
        self.chamadas.append(("nova", entradas))
        if any("texto invalido" in str(e["partidas"]) for e in entradas):
            raise ValueError(f"Não entendi a partida: {entradas[0]['partidas']}")
        cmp = "smurf_%08x" % (len(self.dados) + 1)
        d = {"id": cmp, "criada": time.time(), "usada": time.time(),
             "perfis": [{"gc": e["gc"], "estado": "fila", "msg": "", "audio": "", "partidas": []} for e in entradas]}
        self.dados[cmp] = d
        os.makedirs(os.path.join(self.PASTA, cmp), exist_ok=True)
        return dict(d)

    def mais_uma(self, cmp, gc=""):
        self.chamadas.append(("mais_uma", cmp, gc))
        return self.ler(cmp)

    def tentar_de_novo(self, cmp, gc, lobby):
        self.chamadas.append(("tentar", cmp, gc, lobby))
        return self.ler(cmp)

    def parar_comparacao(self, cmp):
        self.chamadas.append(("parar", cmp))

    def usou(self, cmp):
        self.chamadas.append(("usou", cmp))

    def caminho_audio(self, cmp, gc, nome):
        return os.path.join(self.PASTA, cmp, gc, f"{nome}.mp3")


@pytest.fixture(autouse=True)
def limpo():
    yield
    adaptador.definir_replay(None)
    adaptador.definir_ficha(None)
    api.definir_indice(None)


@pytest.fixture
def falso(tmp_path):
    f = Falso(tmp_path / "smurf_voz")
    adaptador.definir_replay(f)
    adaptador.definir_ficha(lambda: ficha_falsa())
    return f


# ---------------------------------------------------------------- letras: nunca ID solto
def test_letras_para_gc_resolve_pela_ficha():
    assert adaptador.letras_para_gc(["A", "C"], ficha_falsa(), 4) == [("A", GC["A"]), ("C", GC["C"])]


@pytest.mark.parametrize("letras,codigo", [
    (["A"], "quantidade_de_contas"), (["A", "B", "C", "D", "E"], "quantidade_de_contas"),
    (["A", "A"], "letras_invalidas"), ([STEAM_A, STEAM_B], "letras_invalidas"), ("AB", "letras_invalidas"),
    (None, "letras_invalidas"), ([1, 2], "letras_invalidas"), (["A", "Z"], "letra_inexistente"), (["a", "b"], "letra_inexistente"),
])
def test_letras_invalidas(letras, codigo):
    with pytest.raises(ValueError) as e:
        adaptador.letras_para_gc(letras, ficha_falsa(), 4)
    assert str(e.value) == codigo


def test_letra_alem_das_contas_da_ficha():
    with pytest.raises(ValueError, match="letra_inexistente"):
        adaptador.letras_para_gc(["A", "C"], ficha_falsa("AB"), 4)


def test_ficha_sem_id_da_gc_ou_com_gc_repetido():
    with pytest.raises(ValueError, match="ficha_sem_id_gc"):
        adaptador.letras_para_gc(["A", "B"], ficha_falsa(sem_id=("B",)), 4)
    ficha = ficha_falsa()
    ficha["contas"]["B"]["emac"]["gc_id"] = GC["A"]
    with pytest.raises(ValueError, match="contas_repetidas"):
        adaptador.letras_para_gc(["A", "B"], ficha, 4)
    ficha["contas"]["B"]["emac"]["gc_id"] = "12; DROP"
    with pytest.raises(ValueError, match="ficha_sem_id_gc"):
        adaptador.letras_para_gc(["A", "B"], ficha, 4)


def test_preparar_manda_ao_replay_os_ids_da_ficha_e_responde_so_com_letras(falso):
    r = api.rota_preparar({"letras": ["A", "B"], "partidas": {"B": "9000001 9000002"}})
    assert falso.chamadas == [("nova", [{"gc": GC["A"], "partidas": ""}, {"gc": GC["B"], "partidas": "9000001 9000002"}])]
    assert [p["letra"] for p in r["comparacao"]["perfis"]] == ["A", "B"]
    texto = json.dumps(r)
    for proibido in (GC["A"], GC["B"], STEAM_A, STEAM_B, "apelido falso"):
        assert proibido not in texto


@pytest.mark.parametrize("campo", ["gc", "gcs", "steam", "steams", "steam_a", "entradas", "id_gc", "perfis", "contas"])
def test_preparar_recusa_qualquer_campo_de_id(falso, campo):
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"], campo: [STEAM_A, STEAM_B]})
    assert (e.value.status, e.value.codigo) == (400, "id_solto_recusado")
    assert falso.chamadas == []


def test_preparar_recusa_campo_desconhecido_e_pedido_ruim(falso):
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"], "qualquer": 1})
    assert e.value.codigo == "campo_nao_aceito"
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar([1])
    assert e.value.codigo == "pedido_invalido"
    assert falso.chamadas == []


def test_preparar_steam_no_lugar_da_letra_e_partidas_de_letra_fora(falso):
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": [STEAM_A, STEAM_B]})
    assert e.value.codigo == "letras_invalidas"
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"], "partidas": {GC["C"]: "9000001"}})
    assert e.value.codigo == "partidas_invalidas"
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"], "partidas": {"C": "9000001"}})
    assert e.value.codigo == "partidas_invalidas"
    assert falso.chamadas == []


def test_preparar_ficha_incompleta_responde_409(falso):
    adaptador.definir_ficha(lambda: ficha_falsa(sem_id=("B",)))
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"]})
    assert (e.value.status, e.value.codigo) == (409, "ficha_sem_id_gc")


def test_erro_do_replay_nao_repete_o_que_foi_digitado(falso):
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"], "partidas": {"A": "texto invalido 123"}})
    assert e.value.codigo == "comparacao_invalida" and "texto" not in str(e.value) and "123" not in e.value.codigo


# ---------------------------------------------------------------- estado: letras, 2 h, 7 dias
def _estado_json(falso, cmp, **mudar):
    falso.dados[cmp].update(mudar)


def test_estado_usa_letras_e_nao_adia_a_exclusao(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    antes = falso.dados[cmp]["usada"]
    falso.dados[cmp]["usada"] = antes - 3600
    r = api.rota_estado({"comparacao": cmp})["comparacao"]
    assert 3500 < r["expira_em_s"] <= 3600 and not r["expirada"]
    assert falso.dados[cmp]["usada"] == antes - 3600 and ("usou", cmp) not in falso.chamadas     # ler não adia
    api.rota_usar({"comparacao": cmp})
    assert ("usou", cmp) in falso.chamadas


def test_estado_marca_expirada_depois_de_2_horas_parada(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    _estado_json(falso, cmp, usada=time.time() - 7300)
    assert api.rota_estado({"comparacao": cmp})["comparacao"]["expirada"] is True
    _estado_json(falso, cmp, usada=time.time() - 7300, rodando=True)
    assert api.rota_estado({"comparacao": cmp})["comparacao"]["expirada"] is False      # rodando nunca expira


def test_demo_vencida_mostra_passou_dos_7_dias(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    falso.dados[cmp]["perfis"][0]["partidas"] = [
        {"lobby": "9000001", "data": "01/01/2026 10:00", "mapa": "de_mirage", "estado": "vencida", "msg": "texto qualquer", "segundos": 0},
        {"lobby": "9000002", "data": "01/01/2026 10:00", "mapa": "de_mirage", "estado": "lista", "msg": "", "segundos": 0},
        {"lobby": "9000003", "data": "data estranha", "mapa": "", "estado": "lista", "msg": "", "segundos": 0}]
    p = api.rota_estado({"comparacao": cmp})["comparacao"]["perfis"][0]["partidas"]
    assert p[0]["codigo"] == "vencida_7_dias" and p[0]["msg"].startswith("Passou dos 7 dias")
    assert p[1]["pode_estar_vencida"] is True and p[1]["dias_desde_a_partida"] >= 7          # aviso antes de tentar
    assert "pode_estar_vencida" not in p[2]                                                  # data que não entendo: sem palpite


def test_mensagem_de_erro_com_caminho_ou_pagina_nao_chega_na_tela(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    perfil = falso.dados[cmp]["perfis"][0]
    perfil.update(estado="erro", msg=r"Diagnóstico salvo em C:\Users\fulano\x.html")
    perfil["partidas"] = [{"lobby": "9000001", "estado": "erro", "msg": f"falha com {STEAM_A} em /home/x", "segundos": 0},
                          {"lobby": "9000002", "estado": "baixando", "msg": "Baixando a demo (10 de 300 MB)", "segundos": 0},
                          {"lobby": "9000003", "estado": "lendo", "msg": "ver https://exemplo.test/p", "segundos": 0}]
    r = api.rota_estado({"comparacao": cmp})
    texto = json.dumps(r)
    assert "fulano" not in texto and STEAM_A not in texto and "exemplo.test" not in texto
    assert "Baixando a demo" in texto


def test_estado_de_comparacao_invalida_ou_inexistente(falso):
    for ruim in ("../x", "smurf_zzzzzzzz", "", None):
        with pytest.raises(ErroDeRota) as e:
            api.rota_estado({"comparacao": ruim}) if ruim else api.rota_mais_uma({"comparacao": ruim})
        assert e.value.status == 400
    with pytest.raises(ErroDeRota) as e:
        api.rota_estado({"comparacao": "smurf_deadbeef"})
    assert (e.value.status, e.value.codigo) == (404, "comparacao_inexistente")


def test_letra_de_outra_comparacao_ou_inexistente(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    with pytest.raises(ErroDeRota) as e:
        api.rota_mais_uma({"comparacao": cmp, "letra": "C"})
    assert (e.value.status, e.value.codigo) == (404, "letra_inexistente")
    with pytest.raises(ErroDeRota) as e:
        api.rota_mais_uma({"comparacao": cmp, "letra": GC["A"]})
    assert e.value.codigo == "letra_invalida"
    api.rota_mais_uma({"comparacao": cmp, "letra": "B"})
    assert ("mais_uma", cmp, GC["B"]) in falso.chamadas


def test_partida_do_tentar_de_novo_so_numero(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    for ruim in ("../9000001", "9000001; rm", "12", None):
        with pytest.raises(ErroDeRota) as e:
            api.rota_tentar_de_novo({"comparacao": cmp, "letra": "A", "lobby": ruim})
        assert e.value.codigo == "partida_invalida"


# ---------------------------------------------------------------- áudio por ID opaco
def test_audio_registra_no_indice_e_nao_devolve_caminho(falso, tmp_path):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    mp3 = os.path.join(falso.PASTA, cmp, GC["A"], "9000001.mp3")
    os.makedirs(os.path.dirname(mp3))
    with open(mp3, "wb") as f:
        f.write(b"ID3falso")
    with pytest.raises(ErroDeRota) as e:
        api.rota_audio({"comparacao": cmp, "letra": "A", "nome": "9000001"})
    assert e.value.codigo == "arquivos_indisponiveis"
    api.definir_indice(IndiceArquivos(falso.PASTA))
    r = api.rota_audio({"comparacao": cmp, "letra": "A", "nome": "9000001"})
    assert r["caso"] == cmp and r["arquivo"] and "mp3" not in json.dumps(r) and GC["A"] not in json.dumps(r)
    with pytest.raises(ErroDeRota) as e:
        api.rota_audio({"comparacao": cmp, "letra": "B", "nome": "9000001"})
    assert e.value.codigo == "audio_nao_pronto"


# ---------------------------------------------------------------- contrato com o servidor
def test_so_leitura_em_ROTAS_LER_e_tudo_que_muda_em_ROTAS_AGIR():
    assert set(api.ROTAS_LER) == {"regras", "estado", "ambiente", "audio"}
    assert {"preparar", "mais_uma", "tentar_de_novo", "ler_de_novo", "parar", "usar", "apagar", "limpar", "iniciar"} == set(api.ROTAS_AGIR)


def test_secao_carrega_pelo_contrato_sem_falhas():
    reg = contrato.carregar_secoes()
    assert "smurf_voz" not in reg.falhas
    rotas = {(s, r, e) for s, r, e in reg.listar() if s == "smurf_voz"}
    assert ("smurf_voz", "estado", "ler") in rotas and ("smurf_voz", "preparar", "agir") in rotas


@pytest.fixture
def registro():            # troca o `registro` do conftest pelo da seção
    reg = Registro()
    reg.adicionar("smurf_voz", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    return reg


def test_acao_responde_501_pelo_servidor_e_nao_chama_o_replay(falso, pedir, sessao, tokens):
    for rota in ("preparar", "iniciar", "limpar", "apagar", "mais_uma", "parar", "usar"):
        assert pedir("POST", f"/api/smurf_voz/{rota}", {"letras": ["A", "B"]}, token=sessao).status == 403, rota   # `ler` não age
        assert pedir("POST", f"/api/smurf_voz/{rota}", {"letras": ["A", "B"]}, token=tokens.emitir_acao("pedido-de-teste")[0]).status == 501, rota   # uso único: um novo a cada vez
    assert falso.chamadas == []


def test_leitura_pelo_servidor(falso, pedir, sessao):
    r = pedir("POST", "/api/smurf_voz/regras", {}, token=sessao)
    assert r.status == 200 and r.json()["validade_s"] == 7200


# ---------------------------------------------------------------- ambiente
def test_ambiente_so_olha_e_diz_o_que_falta(falso, monkeypatch):
    monkeypatch.setattr(api, "find_spec", lambda m: None if m == "demoparser2" else object())
    monkeypatch.setattr(api.shutil, "which", lambda n: None)
    r = api.rota_ambiente({})
    assert r["modulos_faltando"] == ["demoparser2"] and r["ffmpeg"] is False and r["voz_pronta"] is False


def test_replay_ausente_vira_503_sem_caminho(monkeypatch, tmp_path):
    adaptador.definir_replay(None)
    monkeypatch.setenv("APP_UNICO_REPLAY_DIR", str(tmp_path / "nao_existe"))
    with pytest.raises(ErroDeRota) as e:
        api.rota_regras({})
    assert (e.value.status, e.value.codigo) == (503, "replay_ausente") and "nao_existe" not in str(e.value)


def test_codigo_nao_tem_rede_nem_vault_nem_cx():
    pasta = os.path.dirname(api.__file__)
    for nome in os.listdir(pasta):
        if nome.endswith(".py"):
            with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                codigo = f.read().lower()
            for proibido in ("senhas.md", "milkz-gc", "kustomer", "supabase", "punir"):
                assert proibido not in codigo, (nome, proibido)
            assert not re.search(r"^\s*(import|from)\s+(requests|urllib|socket|http|selenium|playwright)", codigo, re.M), nome


# ---------------------------------------------------------------- o smurf.py de VERDADE (regras 2 h e 7 dias)
@pytest.fixture
def real(tmp_path, monkeypatch):
    if not REPLAY_EXISTE:
        pytest.skip("Replay GC não está ao lado do worktree")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    adaptador.definir_replay(None)
    antes = (subprocess.Popen.__init__, getattr(subprocess.Popen, "_sem_janela", None), list(sys.path), set(sys.modules))
    adaptador.definir_ficha(lambda: ficha_falsa())
    modulo = adaptador.replay()
    assert modulo.PASTA.startswith(str(tmp_path)) and modulo.PASTA.endswith("smurf_voz")        # fora do DADOS do Replay
    modulo.fila.clear()
    modulo.fila_extrair.clear()
    yield modulo
    modulo.fila.clear()
    subprocess.Popen.__init__ = antes[0]                       # desfaz o efeito global do `pastas.py` do Replay
    if antes[1] is None and hasattr(subprocess.Popen, "_sem_janela"):
        del subprocess.Popen._sem_janela
    sys.path[:] = antes[2]
    raiz = os.path.normcase(adaptador.pasta_replay()) + os.sep
    for nome in set(sys.modules) - antes[3]:          # só o que veio da pasta do Replay (o resto é de outros testes)
        arquivo = getattr(sys.modules.get(nome), "__file__", None) or ""
        if os.path.normcase(os.path.abspath(arquivo)).startswith(raiz):
            sys.modules.pop(nome, None)


def _dar_idade(real, cmp, segundos, demos=()):
    arq = real._arq(cmp)
    with open(arq, encoding="utf-8") as f:
        d = json.load(f)
    d["usada"] = d["criada"] = time.time() - segundos
    d["demos"] = list(demos)
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(d, f)


def test_real_regra_das_2_horas_apaga_comparacao_e_so_as_demos_dela(real, tmp_path):
    velha = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    nova = api.rota_preparar({"letras": ["A", "C"]})["comparacao"]["id"]
    real.fila.clear()                                                  # nada "rodando": só testamos a limpeza
    propria, compartilhada, alheia = (str(tmp_path / n) for n in ("propria.dem", "comp.dem", "alheia.dem"))
    for d in (propria, compartilhada, alheia):
        open(d, "wb").write(b"x")
    _dar_idade(real, velha, 2 * 3600 + 60, demos=[propria, compartilhada])
    _dar_idade(real, nova, 600, demos=[compartilhada])                 # ainda dentro das 2 h e usa uma das demos
    r = api.rota_limpar({})
    assert r["apagadas"] == 1
    assert not os.path.exists(os.path.join(real.PASTA, velha))
    assert not os.path.exists(propria)                                 # a demo que só ela baixou saiu junto
    assert os.path.exists(compartilhada) and os.path.exists(alheia)    # a que outra comparação usa e a que não era dela ficam
    assert os.path.exists(os.path.join(real.PASTA, nova))


def test_real_dentro_das_2_horas_ou_rodando_nao_apaga(real, tmp_path):
    a = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    _dar_idade(real, a, 2 * 3600 - 120)
    real.fila.clear()
    assert api.rota_limpar({})["apagadas"] == 0
    _dar_idade(real, a, 3 * 3600)
    real.fila.append(("listar", a, GC["A"]))                           # tem tarefa na fila = rodando
    assert api.rota_limpar({})["apagadas"] == 0
    real.fila.clear()
    assert api.rota_limpar({})["apagadas"] == 1


def test_real_apagar_comparacao_rodando_recusa(real):
    a = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]        # nova() deixa tarefas na fila
    with pytest.raises(ErroDeRota) as e:
        api.rota_apagar({"comparacao": a})
    assert (e.value.status, e.value.codigo) == (409, "comparacao_rodando")
    real.fila.clear()
    assert api.rota_apagar({"comparacao": a}) == {"ok": True}
    assert not os.path.exists(os.path.join(real.PASTA, a))
    assert api.rota_estado({})["comparacoes"] == []


def test_real_preparar_so_enfileira_nada_baixa(real):
    r = api.rota_preparar({"letras": ["A", "B", "C"], "partidas": {"A": "9000001, https://exemplo.test/lobby/match/9000002"}})
    assert len(r["comparacao"]["perfis"]) == 3
    tarefas = [t[0] for t in real.fila]
    assert tarefas.count("partida") == 2 and tarefas.count("listar") == 2          # A com partidas escolhidas; B e C listam
    assert real.atual["tarefa"] is None and real.atual["processo"] is None        # nenhum worker, nenhum processo
    assert real.partidas_de("9000001") == ["9000001"]


def test_real_partida_invalida_e_demais_nao_ecoam(real):
    for texto in ("abc!", "1 2 3 4"):
        with pytest.raises(ErroDeRota) as e:
            api.rota_preparar({"letras": ["A", "B"], "partidas": {"A": texto}})
        assert e.value.codigo == "comparacao_invalida"
    assert real.fila == []


def test_real_quatro_perfis_no_maximo_e_dois_no_minimo(real):
    adaptador.definir_ficha(lambda: {"steams": ["x"] * 5, "contas": {l: {"emac": {"gc_id": str(100001 + i)}} for i, l in enumerate("ABCDE")}})
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": list("ABCDE")})
    assert e.value.codigo == "quantidade_de_contas"
    assert len(api.rota_preparar({"letras": list("ABCD")})["comparacao"]["perfis"]) == 4
    with pytest.raises(ErroDeRota):
        api.rota_preparar({"letras": ["A"]})


def test_real_estado_vencida_vem_do_arquivo_do_replay(real):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    real.fila.clear()
    with open(real._arq(cmp), encoding="utf-8") as f:
        d = json.load(f)
    d["perfis"][0]["partidas"] = [{"lobby": "9000001", "data": "", "mapa": "", "estado": "vencida", "msg": real.VENCIDA, "segundos": 0}]
    with open(real._arq(cmp), "w", encoding="utf-8") as f:
        json.dump(d, f)
    p = api.rota_estado({"comparacao": cmp})["comparacao"]["perfis"][0]["partidas"][0]
    assert p["codigo"] == "vencida_7_dias" and "Passou dos 7 dias" in p["msg"]
    assert api.rota_regras({})["dias_demo"] == 7 and api.rota_regras({})["validade_s"] == 7200


# ---------------------------------------------------------------- ligar a comparação à ficha aberta (da_ficha)
def test_da_ficha_so_traz_comparacoes_das_contas_da_ficha_com_as_letras_de_agora(falso):
    adaptador.definir_ficha(lambda: ficha_falsa("ABC"))
    ab = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    bc = api.rota_preparar({"letras": ["B", "C"]})["comparacao"]["id"]
    # a ficha aberta agora tem as MESMAS contas em outra ordem: C, B, A (as letras mudam)
    invertida = {"steams": [STEAM_C, STEAM_B, STEAM_A],
                 "contas": {"A": {"emac": {"gc_id": GC["C"]}}, "B": {"emac": {"gc_id": GC["B"]}}, "C": {"emac": {"gc_id": GC["A"]}}}}
    adaptador.definir_ficha(lambda: invertida)
    r = api.rota_estado({"da_ficha": True})["comparacoes"]
    assert {c["id"] for c in r} == {ab, bc}
    por_id = {c["id"]: [p["letra"] for p in c["perfis"]] for c in r}
    assert por_id[ab] == ["C", "B"] and por_id[bc] == ["B", "A"]                # A(steam A)->C, B->B ; B->B, C->A
    # sem `da_ficha`, continuam as letras de quando foram criadas
    assert [p["letra"] for p in api.rota_estado({"comparacao": ab})["comparacao"]["perfis"]] == ["A", "B"]


def test_da_ficha_de_outra_ficha_nao_aparece_e_pedido_direto_da_409(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    outra = {"steams": ["76561190000000099", STEAM_B], "contas": {"A": {"emac": {"gc_id": "999999"}}, "B": {"emac": {"gc_id": GC["B"]}}}}
    adaptador.definir_ficha(lambda: outra)
    assert api.rota_estado({"da_ficha": True})["comparacoes"] == []
    with pytest.raises(ErroDeRota) as e:
        api.rota_estado({"comparacao": cmp, "da_ficha": True})
    assert (e.value.status, e.value.codigo) == (409, "comparacao_de_outra_ficha")


def test_audio_com_letra_da_ficha_atual(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    mp3 = os.path.join(falso.PASTA, cmp, GC["A"], "perfil.mp3")
    os.makedirs(os.path.dirname(mp3))
    open(mp3, "wb").write(b"ID3")
    api.definir_indice(IndiceArquivos(falso.PASTA))
    invertida = {"steams": [STEAM_B, STEAM_A], "contas": {"A": {"emac": {"gc_id": GC["B"]}}, "B": {"emac": {"gc_id": GC["A"]}}}}
    adaptador.definir_ficha(lambda: invertida)
    # na ficha de agora a conta A (antes "A") é a letra B
    assert api.rota_audio({"comparacao": cmp, "letra": "B", "nome": "perfil", "da_ficha": True})["caso"] == cmp
    with pytest.raises(ErroDeRota) as e:
        api.rota_audio({"comparacao": cmp, "letra": "A", "nome": "perfil", "da_ficha": True})     # essa é a conta B: sem áudio
    assert e.value.codigo == "audio_nao_pronto"


def test_chaves_nao_guardam_steam_solta(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    for nome in os.listdir(os.path.join(falso.PASTA, cmp)):
        caminho = os.path.join(falso.PASTA, cmp, nome)
        if os.path.isfile(caminho):
            assert STEAM_A not in open(caminho, encoding="utf-8").read(), nome


# ---------------------------------------------------------------- pseudonimização com sal local (não é anonimização)
def _chaves(falso, cmp):
    with open(os.path.join(falso.PASTA, cmp, "chaves.json"), encoding="utf-8") as f:
        return json.load(f)


def test_chaves_usam_hmac_com_sal_local_e_nao_sha256_puro(falso):
    import hashlib
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    sal = open(os.path.join(falso.PASTA, "sal_local"), encoding="ascii").read()
    assert len(sal) == 32 and int(sal, 16) >= 0
    guardado = _chaves(falso, cmp)
    assert guardado["versao"] == 2 and set(guardado["contas"]) == {GC["A"], GC["B"]}
    puro = hashlib.sha256(("smurf_voz|" + STEAM_A).encode()).hexdigest()[:16]
    assert puro not in guardado["contas"].values()                                  # o hash sem sal não casa mais
    assert guardado["contas"][GC["A"]] == api._chave(sal, STEAM_A) != api._chave(sal, STEAM_B)
    for nome in (os.path.join(cmp, "chaves.json"), "sal_local"):
        assert STEAM_A not in open(os.path.join(falso.PASTA, nome), encoding="utf-8").read()


def test_o_sal_e_um_so_por_instalacao_e_muda_de_uma_instalacao_para_outra(falso, tmp_path):
    api.rota_preparar({"letras": ["A", "B"]})
    sal1 = open(os.path.join(falso.PASTA, "sal_local"), encoding="ascii").read()
    api.rota_preparar({"letras": ["B", "C"]})
    assert open(os.path.join(falso.PASTA, "sal_local"), encoding="ascii").read() == sal1
    outra = Falso(tmp_path / "outra_instalacao")
    adaptador.definir_replay(outra)
    api.rota_preparar({"letras": ["A", "B"]})
    sal2 = open(os.path.join(outra.PASTA, "sal_local"), encoding="ascii").read()
    assert sal2 != sal1 and api._chave(sal1, STEAM_A) != api._chave(sal2, STEAM_A)


def test_sal_criado_por_varias_threads_ao_mesmo_tempo_e_unico(falso):
    import threading
    achados = []
    def criar():
        achados.append(api._sal(falso, criar=True))
    ts = [threading.Thread(target=criar) for _ in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(set(achados)) == 1 and achados[0] and len(achados[0]) == 32          # ninguém leu o arquivo pela metade
    assert [n for n in os.listdir(falso.PASTA) if n.endswith(".tmp")] == []          # sem sobra do arquivo temporário


def test_sal_corrompido_falha_fechada_e_nao_e_refeito(falso):
    os.makedirs(falso.PASTA, exist_ok=True)
    caminho = os.path.join(falso.PASTA, "sal_local")
    open(caminho, "w").write("lixo")
    with pytest.raises(ErroDeRota) as e:
        api.rota_preparar({"letras": ["A", "B"]})
    assert (e.value.status, e.value.codigo) == (503, "sal_indisponivel")
    assert falso.chamadas == [] and open(caminho).read() == "lixo"                 # nada foi criado nem sobrescrito


def test_sem_sal_a_ficha_nao_liga_nenhuma_comparacao(falso):
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    os.remove(os.path.join(falso.PASTA, "sal_local"))
    assert api.rota_estado({"da_ficha": True})["comparacoes"] == []                # leitura não cria sal novo
    assert not os.path.exists(os.path.join(falso.PASTA, "sal_local"))
    with pytest.raises(ErroDeRota) as e:
        api.rota_estado({"comparacao": cmp, "da_ficha": True})
    assert e.value.codigo == "comparacao_de_outra_ficha"


def test_chaves_antigas_sem_sal_nao_valem(falso):
    import hashlib
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    antigo = {GC["A"]: hashlib.sha256(("smurf_voz|" + STEAM_A).encode()).hexdigest()[:16],
              GC["B"]: hashlib.sha256(("smurf_voz|" + STEAM_B).encode()).hexdigest()[:16]}
    json.dump(antigo, open(os.path.join(falso.PASTA, cmp, "chaves.json"), "w"))     # formato v1 (SHA-256 sem sal)
    assert api.rota_estado({"da_ficha": True})["comparacoes"] == []


def test_codigo_e_docs_dizem_pseudonimizacao_e_nao_anonimizacao():
    """A palavra "anonimização" só pode aparecer negada ("não é anonimização", "não anonimização")."""
    pasta = os.path.dirname(api.__file__)
    for nome in os.listdir(pasta):
        if nome.endswith((".py", ".md")):
            texto = open(os.path.join(pasta, nome), encoding="utf-8").read().lower()
            for m in re.finditer(r"anonimiza", texto):
                assert re.search(r"n[ãa]o( [eé])? $", texto[max(0, m.start() - 6):m.start()]), (nome, texto[m.start() - 30:m.start() + 20])
    assert "pseudonimiza" in open(api.__file__, encoding="utf-8").read().lower()


@pytest.mark.skipif(not REPLAY_EXISTE, reason="Replay GC não está ao lado do worktree")
def test_real_o_arquivo_do_sal_nao_vira_comparacao(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    adaptador.definir_replay(None)
    adaptador.definir_ficha(lambda: ficha_falsa())
    modulo = adaptador.replay()
    modulo.fila.clear()
    cmp = api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    modulo.fila.clear()
    assert os.path.isfile(os.path.join(modulo.PASTA, "sal_local"))
    assert [d["id"] for d in modulo.lista()] == [cmp]
    assert api.rota_limpar({})["apagadas"] == 0 and os.path.isfile(os.path.join(modulo.PASTA, "sal_local"))
    api.rota_apagar({"comparacao": cmp})
    assert os.path.isfile(os.path.join(modulo.PASTA, "sal_local"))                  # apagar a comparação não apaga o sal
