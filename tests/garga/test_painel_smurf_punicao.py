"""Punir pelo Painel de Smurf: ação real e sem volta. Cada regra de segurança tem um teste que falha sem a proteção.

A página só pede; o servidor traduz letras em contas a partir do que ele leu; dois passos (preparar e confirmar, de uso
único e validade curta); na dúvida nada é executado."""
import http.client
import json
import queue
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import punicao, servidor
from modulos.garga.painel_smurf.ponte_app import PonteApp

A, B, C = "76561198000000001", "76561198000000002", "76561198000000003"
NIVEIS = [("1", "1 (3 dias)"), ("2", "2 (10 dias)")]


def conta(nick, banido=False, admin=True, emac=True, lido_em=None):
    return {"steam": "x", "emac": {"nick": nick, "gc_id": "1"} if emac else None,
            "admin": {"banido": banido} if admin else None,
            "lido_em": lido_em or datetime.now().strftime("%H:%M:%S")}


def foto(steams=(A, B), estado="pronto", **troca):
    contas = {"A": conta("Principal"), "B": conta("Smurf"), "C": conta("Terceira")}
    contas.update(troca)
    return {"estado": estado, "steams": list(steams), "contas": contas}


def pedir(**o):
    # `steams`: os que a aba mostra (com duas abas, o estado lido no servidor é o da última que abriu um par)
    base = {"decisao": "punir_principal", "principal": "A", "smurfs": ["B"], "nivel": "2", "steams": [A, B]}
    base.update(o)
    return base


# ------------------------------------------------------------------ validação (nada passa na dúvida)
def test_pedido_valido_traduz_letras_em_contas_do_servidor():
    pedido, resumo = punicao.montar_pedido(pedir(), foto(), NIVEIS)
    assert pedido["main_id"] == A and pedido["smurfs_ids"] == [B] and pedido["modo"] == "smurf" and pedido["nivel"] == "2"
    papeis = {l["letra"]: l["papel"] for l in resumo["linhas"]}
    assert papeis == {"A": "principal", "B": "smurf"}
    assert "Punir: cartão 2 (10 dias)" in resumo["linhas"][0]["acao"] and "Banir" in resumo["linhas"][1]["acao"]


def test_a_pagina_nao_consegue_mandar_id_de_conta():
    # campos de ID no corpo são ignorados: só letras valem, e elas apontam para o que o servidor leu
    pedido, _ = punicao.montar_pedido(pedir(main_id="76561198999999999", smurfs_ids=["1"]), foto(), NIVEIS)
    assert pedido["main_id"] == A and pedido["smurfs_ids"] == [B]
    with pytest.raises(ValueError):
        punicao.montar_pedido(pedir(principal=A), foto(), NIVEIS)          # Steam no lugar da letra


@pytest.mark.parametrize("corpo", [
    pedir(decisao="banir_tudo"), pedir(decisao=None), pedir(principal="Z"), pedir(principal=None),
    pedir(smurfs=[]), pedir(smurfs=None), pedir(smurfs="B"), pedir(smurfs=["B", "B"]), pedir(smurfs=["Q"]),
    pedir(smurfs=["A"]), pedir(smurfs=[5]), pedir(nivel="9"), pedir(nivel=""),
    pedir(principal="AB"), pedir(principal=["A"]), pedir(principal={"A": 1}), pedir(principal=0), pedir(principal=""),
    pedir(smurfs=["AB"]), pedir(smurfs=[["B"]]), pedir(smurfs=[None]), pedir(smurfs={"B": 1}), pedir(smurfs=[""]),
    pedir(smurfs=["b"]), pedir(principal="a"),
])
def test_pedidos_invalidos_sao_recusados(corpo):
    with pytest.raises(ValueError):
        punicao.montar_pedido(corpo, foto(), NIVEIS)


@pytest.mark.parametrize("estado_foto", [
    foto(estado="buscando"), foto(estado="erro"), foto(estado="parado"), foto(steams=(A,)), foto(steams=(A, "gc:123")),
    foto(steams=(A, "")), {"estado": "pronto"},
])
def test_sem_as_contas_lidas_nao_decide(estado_foto):
    with pytest.raises(ValueError):
        punicao.montar_pedido(pedir(), estado_foto, NIVEIS)


def test_smurf_ja_banido_e_recusado():
    with pytest.raises(ValueError, match="já está banida"):
        punicao.montar_pedido(pedir(), foto(B=conta("Smurf", banido=True)), NIVEIS)


def test_admin_gc_do_smurf_que_nao_leu_e_recusado_porque_nao_se_sabe_se_ja_foi_banido():
    with pytest.raises(ValueError, match="Admin GC"):
        punicao.montar_pedido(pedir(), foto(B=conta("Smurf", admin=False)), NIVEIS)


def test_conta_sem_emac_lido_e_recusada():
    with pytest.raises(ValueError, match="EMAC"):
        punicao.montar_pedido(pedir(), foto(A=conta("Principal", emac=False)), NIVEIS)


def test_principal_ja_banida_so_avisa():
    _, resumo = punicao.montar_pedido(pedir(), foto(A=conta("Principal", banido=True)), NIVEIS)
    assert any("já está banida" in a for a in resumo["avisos"])


def test_sem_punir_a_principal_nao_pede_nivel_e_vira_so_observacao():
    pedido, resumo = punicao.montar_pedido(pedir(decisao="sem_punir_principal", nivel=None), foto(), NIVEIS)
    assert pedido["modo"] == "smurf_sem_punicao" and pedido["nivel"] is None and pedido["main_inativa"] is False
    assert "observação" in resumo["linhas"][0]["acao"]


def test_terceira_conta_do_quadro_fica_de_fora():
    pedido, resumo = punicao.montar_pedido(pedir(steams=[A, B, C]), foto(steams=(A, B, C)), NIVEIS)
    assert pedido["smurfs_ids"] == [B] and C not in pedido["smurfs_ids"] and pedido["main_id"] != C
    assert [l["papel"] for l in resumo["linhas"]] == ["principal", "smurf", "fora"]


def test_varias_smurfs_para_uma_principal():
    pedido, _ = punicao.montar_pedido(pedir(smurfs=["B", "C"], steams=[A, B, C]), foto(steams=(A, B, C)), NIVEIS)
    assert pedido["smurfs_ids"] == [B, C]


def test_nao_punir_nao_gera_pedido_executavel():
    pedido, resumo = punicao.montar_pedido({"decisao": "nao_punir", "steams": [A, B]}, foto(), NIVEIS)
    assert "main_id" not in pedido and "smurfs_ids" not in pedido and resumo["linhas"] == []


# ------------------------------------------------------------------ dois passos: preparar e confirmar
class PonteFalsa:
    def __init__(self, pode=(True, ""), aceita=(True, "")):
        self.pode, self.aceita, self.recebidos = pode, aceita, []

    def opcoes(self):
        return {"niveis": NIVEIS, "nivel_padrao": "1"}

    def pode_executar(self):
        return self.pode

    def executar(self, pedido):
        self.recebidos.append(pedido)
        return self.aceita

    def execucao(self):
        return None


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def cenario(ponte=None):
    r = Relogio()
    return punicao.Punicao(ponte or PonteFalsa(), relogio=r), r


def preparar(p, f=None, **o):
    status, dados = p.preparar(pedir(**o), f or foto())
    assert status == 200, dados
    return dados["token"]


def test_sem_a_ponte_do_app_nada_executa():
    p = punicao.Punicao(None)
    assert p.preparar(pedir(), foto())[0] == 501 and p.confirmar({"token": "x", "steams": [A, B]}, foto())[0] == 501


def test_preparar_nao_executa_nada():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    preparar(p)
    assert ponte.recebidos == []


def test_confirmar_executa_exatamente_o_que_o_resumo_mostrou_e_uma_vez():
    ponte = PonteFalsa()
    p, r = cenario(ponte)
    token = preparar(p)
    assert p.confirmar({"token": token, "steams": [A, B]}, foto())[0] == 202
    assert len(ponte.recebidos) == 1 and ponte.recebidos[0]["main_id"] == A and ponte.recebidos[0]["smurfs_ids"] == [B]
    r.t += punicao.TRAVA_DUPLO_CLIQUE_SEG + 1
    assert p.confirmar({"token": token, "steams": [A, B]}, foto())[0] == 410          # uso único
    assert len(ponte.recebidos) == 1


def test_o_corpo_do_confirmar_nao_muda_o_pedido():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    token = preparar(p)
    p.confirmar({"token": token, "main_id": "76561198999999999", "smurfs_ids": ["1"], "decisao": "nao_punir", "steams": [A, B]}, foto())
    assert ponte.recebidos[0]["main_id"] == A and ponte.recebidos[0]["smurfs_ids"] == [B]


@pytest.mark.parametrize("token", [None, "", "chute", 123, ["x"], {"a": 1}])
def test_token_invalido_nao_executa(token):
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    preparar(p)
    assert p.confirmar({"token": token, "steams": [A, B]}, foto())[0] == 410 and ponte.recebidos == []


def test_pedido_expira():
    ponte = PonteFalsa()
    p, r = cenario(ponte)
    token = preparar(p)
    r.t += punicao.VALIDADE_PEDIDO_SEG + 1
    assert p.confirmar({"token": token, "steams": [A, B]}, foto())[0] == 410 and ponte.recebidos == []


def test_contas_que_mudaram_desde_o_resumo_nao_executam():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    token = preparar(p)
    assert p.confirmar({"token": token, "steams": [A, B]}, foto(steams=(B, A)))[0] == 409          # ordem trocada = outro par
    assert ponte.recebidos == []


def test_leitura_em_andamento_na_hora_de_confirmar_nao_executa():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    token = preparar(p)
    assert p.confirmar({"token": token, "steams": [A, B]}, foto(estado="buscando"))[0] == 409 and ponte.recebidos == []


def test_app_ocupado_ou_sem_admin_recusa_e_nao_consome_a_trava():
    ponte = PonteFalsa(pode=(False, "Já tem uma punição rodando no app."))
    p, _ = cenario(ponte)
    token = preparar(p)
    status, dados = p.confirmar({"token": token, "steams": [A, B]}, foto())
    assert status == 409 and "rodando" in dados["erro"] and ponte.recebidos == []


def test_duplo_clique_nao_executa_duas_vezes():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    t1, t2 = preparar(p), preparar(p)
    assert p.confirmar({"token": t1, "steams": [A, B]}, foto())[0] == 202
    assert p.confirmar({"token": t2, "steams": [A, B]}, foto())[0] == 409          # outro pedido válido, mas há uma execução acabando de entrar
    assert len(ponte.recebidos) == 1


def test_app_que_recusa_libera_a_trava_e_nada_roda():
    ponte = PonteFalsa(aceita=(False, "recusado"))
    p, _ = cenario(ponte)
    assert p.confirmar({"token": preparar(p), "steams": [A, B]}, foto())[0] == 409
    ponte.aceita = (True, "")
    assert p.confirmar({"token": preparar(p), "steams": [A, B]}, foto())[0] == 202


def test_ponte_que_explode_nao_derruba_nem_deixa_travado():
    class Explode(PonteFalsa):
        def executar(self, pedido):
            raise RuntimeError("falhou")
    p, _ = cenario(Explode())
    status, dados = p.confirmar({"token": preparar(p), "steams": [A, B]}, foto())
    assert status == 409 and "Nada foi aplicado" in dados["erro"]


def test_pedidos_pendentes_tem_limite():
    p, _ = cenario()
    tokens = [preparar(p) for _ in range(punicao.MAX_PEDIDOS + 3)]
    assert len(p._pedidos) <= punicao.MAX_PEDIDOS and tokens[0] not in p._pedidos


def test_nao_punir_nao_chama_a_ponte():
    ponte = PonteFalsa()
    p, _ = cenario(ponte)
    status, dados = p.preparar({"decisao": "nao_punir", "steams": [A, B]}, foto())
    assert status == 200 and dados["sem_acao"] is True and ponte.recebidos == [] and "token" not in dados


# ------------------------------------------------------------------ ponte do app (fake do app)
class FilaFalsa(queue.Queue):
    pass


def app_falso(admin="123456", ocupado=False, nivel="2", invisivel=True):
    return SimpleNamespace(
        _admin_id=lambda: admin, ocupado_enforcement=lambda: ocupado, status_alvos={}, fila=FilaFalsa(),
        cb_nivel=SimpleNamespace(value=nivel), chk_invisivel=SimpleNamespace(value=invisivel))


def pedido_exec(modo="smurf", nivel="2", inativa=False):
    return {"modo": modo, "main_id": A, "smurfs_ids": [B], "nivel": nivel, "main_inativa": inativa, "steams": [A, B]}


def test_ponte_monta_o_mesmo_cfg_da_tela_smurf_e_so_enfileira():
    app = app_falso()
    ponte = PonteApp(app)
    assert ponte.executar(pedido_exec()) == (True, "")
    evento, cfg = app.fila.get_nowait()
    assert evento == "punicao_painel" and app.fila.empty()
    assert cfg == {"modo": core.MODO_SMURF, "admin_id": "123456", "prova": "", "nivel_punicao": "2", "main_inativa": False,
                   "punir_principal": True, "invisivel": True, "main_id": A, "smurfs_ids": [B], "obs_principal": "",
                   "obs_smurfs": "", "nivel_por_alvo": {}, "toxicidade": {}}


def test_ponte_sem_punir_a_principal_usa_o_modo_sem_punicao():
    app = app_falso()
    PonteApp(app).executar(pedido_exec(modo="smurf_sem_punicao", nivel=None))
    _, cfg = app.fila.get_nowait()
    assert cfg["modo"] == core.MODO_SMURF_SEM_PUNICAO and cfg["punir_principal"] is False


# ------------------------------------------------------------------ principal: só observação
def _enforcer_do_painel(pedido):
    """Pedido do Painel -> cfg da ponte -> motor de verdade (sem navegador): devolve o motor montado."""
    app = app_falso()
    assert PonteApp(app).executar(pedido) == (True, "")
    _, cfg = app.fila.get_nowait()
    return core.GargaEnforcer(**cfg, fila_eventos=queue.Queue(), evento_login=None)


def test_so_observacao_bane_a_smurf_e_a_principal_nunca_e_punida_nem_alertada():
    pedido, resumo = punicao.montar_pedido(pedir(so_observacao=True), foto(), NIVEIS)
    assert pedido["modo"] == "smurf_sem_punicao" and pedido["nivel"] is None and pedido["main_inativa"] is False
    principal = [x for x in resumo["linhas"] if x["papel"] == "principal"][0]
    assert "só observação" in principal["acao"] and resumo["titulo"] == "Principal: só observação"
    plano = _enforcer_do_painel(pedido)._montar_plano()
    assert [(alvo, [a["tipo"] for a in acoes]) for alvo, acoes, _ in plano] == [(B, ["ban"]), (A, ["observacao"])]
    texto = plano[1][1][0]["texto"]
    assert B in texto and "sem punição na principal" in texto and "ALERTA" not in texto


def test_so_observacao_ignora_o_nivel_mandado_pela_pagina():
    pedido, _ = punicao.montar_pedido(pedir(so_observacao=True, nivel="2"), foto(), NIVEIS)
    assert pedido["nivel"] is None and pedido["modo"] == "smurf_sem_punicao"
    corpo = pedir(so_observacao=True)
    del corpo["nivel"]
    assert punicao.montar_pedido(corpo, foto(), NIVEIS)[0]["so_observacao"] is True


@pytest.mark.parametrize("extra", [
    {"so_observacao": True, "principal_inativa": True}, {"so_observacao": "true"}, {"so_observacao": 1},
    {"so_observacao": None}, {"principal_inativa": "false"}, {"so_observacao": True, "decisao": "sem_punir_principal"},
])
def test_opcoes_da_principal_contraditorias_ou_estranhas_sao_recusadas(extra):
    with pytest.raises(ValueError):
        punicao.montar_pedido(pedir(**extra), foto(), NIVEIS)


def test_sem_marcar_so_observacao_continua_punindo_com_o_nivel():
    plano = _enforcer_do_painel(punicao.montar_pedido(pedir(), foto(), NIVEIS)[0])._montar_plano()
    assert [a["tipo"] for a in plano[1][1]] == ["punicao"]


def test_ponte_recusa_pedido_contraditorio_e_nunca_alerta_sem_punir():
    app = app_falso()
    assert PonteApp(app).executar({**pedido_exec(), "so_observacao": True})[0] is False and app.fila.empty()
    PonteApp(app).executar({**pedido_exec(modo="smurf_sem_punicao", nivel=None), "main_inativa": True, "so_observacao": True})
    assert app.fila.get_nowait()[1]["main_inativa"] is False


def test_so_observacao_mantem_as_travas():
    t = [1000.0]
    pun = punicao.Punicao(PonteSimples(), relogio=lambda: t[0])
    so = pedir(so_observacao=True)
    assert pun.preparar({**so, "steams": [C, B]}, foto())[0] == 400               # Steams da aba
    assert pun.preparar(so, foto(B=conta("Smurf", banido=True)))[0] == 400        # smurf já banida
    _, d = pun.preparar(so, foto())
    # revalidar: a smurf foi banida entre o resumo e o confirmar
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, foto(B=conta("Smurf", banido=True)))[0] == 409
    _, d = pun.preparar(so, foto())
    # o corpo do confirmar não troca a opção
    assert pun.confirmar({"token": d["token"], "steams": [A, B], "so_observacao": False, "nivel": "2"}, foto())[0] == 202
    assert pun.ponte.recebidos[0]["modo"] == "smurf_sem_punicao"
    t[0] += 20
    assert pun.preparar(pedir(), foto())[0] == 409                                # mesmo par: nem punindo agora


def test_cfg_da_ponte_tem_as_mesmas_chaves_da_tela_smurf():
    # a tela monta `base` com estas chaves e GargaEnforcer(**cfg) não aceita chave a mais nem a menos
    app = app_falso()
    PonteApp(app).executar(pedido_exec())
    _, cfg = app.fila.get_nowait()
    esperadas = {"modo", "admin_id", "prova", "nivel_punicao", "main_inativa", "punir_principal", "invisivel", "main_id",
                 "smurfs_ids", "obs_principal", "obs_smurfs", "nivel_por_alvo", "toxicidade"}
    assert set(cfg) == esperadas


def test_ponte_sem_admin_ou_com_punicao_rodando_recusa():
    assert PonteApp(app_falso(admin="")).pode_executar()[0] is False
    assert PonteApp(app_falso(ocupado=True)).pode_executar()[0] is False
    app = app_falso(admin="")
    assert PonteApp(app).executar(pedido_exec())[0] is False and app.fila.empty()


def test_ponte_mostra_o_andamento_so_dos_alvos_do_pedido():
    app = app_falso()
    ponte = PonteApp(app)
    assert ponte.execucao() is None
    ponte.executar(pedido_exec())
    app.status_alvos.update({B: ("concluido", "Banida"), A: ("executando", ""), "outro": ("concluido", "x")})
    ponte.registrar_inicio({})
    ex = ponte.execucao()
    assert ex["estado"] == "executando" and {a["id"] for a in ex["alvos"]} == {A, B}
    assert ex["em_curso"] is False        # app_falso diz que não tem punição viva


def test_recusa_do_app_aparece_no_andamento():
    app = app_falso()
    ponte = PonteApp(app)
    ponte.executar(pedido_exec())
    ponte.registrar_recusa("Já tem uma punição rodando no app.")
    assert ponte.execucao()["estado"] == "recusada" and "rodando" in ponte.execucao()["mensagem"]


def test_o_app_trata_o_evento_e_chama_o_caminho_de_sempre(monkeypatch):
    from modulos.garga import main as gmain
    chamadas = []
    app = SimpleNamespace(ocupado_enforcement=lambda: False, _toast=lambda *a: chamadas.append(("toast", a)),
                          _iniciar_enforcement=lambda cfg: chamadas.append(("enforcement", cfg["main_id"])))
    ponte = SimpleNamespace(registrar_inicio=lambda cfg: chamadas.append(("inicio",)),
                            registrar_recusa=lambda m: chamadas.append(("recusa", m)))
    app.ponte_punicao_painel = lambda: ponte
    gmain.GargaApp._ev_punicao_painel(app, {"main_id": A, "smurfs_ids": [B], "admin_id": "77"})
    # rastro no desktop (revisão do Cyber): o app avisa que a punição veio do Painel antes de começar
    assert chamadas[0] == ("inicio",) and chamadas[-1] == ("enforcement", A)
    assert chamadas[1][0] == "toast" and "Painel de Smurf" in chamadas[1][1][0] and "2 contas" in chamadas[1][1][0]
    chamadas.clear()
    app.ocupado_enforcement = lambda: True
    gmain.GargaApp._ev_punicao_painel(app, {"main_id": A})
    assert [c[0] for c in chamadas] == ["recusa", "toast"]            # app ocupado: nunca inicia uma segunda punição


def test_o_evento_esta_registrado_no_app():
    import inspect
    from modulos.garga import main as gmain
    assert '"punicao_painel": self._ev_punicao_painel' in inspect.getsource(gmain.GargaApp)


# ------------------------------------------------------------------ rotas HTTP
def _req(p, metodo, caminho, corpo=None, cabecalhos=None):
    con = http.client.HTTPConnection("127.0.0.1", p.porta, timeout=5)
    h = {"Host": f"127.0.0.1:{p.porta}"}
    if corpo is not None:
        h.update({"Content-Type": "application/json", "Origin": p.origem})
    h.update(cabecalhos or {})
    con.request(metodo, caminho, body=None if corpo is None else json.dumps(corpo), headers=h)
    r = con.getresponse()
    dados = r.read()
    con.close()
    return r.status, (json.loads(dados) if dados[:1] == b"{" else dados)


@pytest.fixture
def painel(tmp_path):
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    p = servidor.PainelSmurf(porta=0, pasta=str(tmp_path))
    p.iniciar()
    s, d = _req(p, "POST", "/api/sessao", {"chave": p.chave})
    yield p, {"X-Painel": d["sessao"]}
    p.encerrar()


def test_rotas_de_punir_exigem_a_sessao(painel):
    p, _ = painel
    assert _req(p, "GET", "/api/punir")[0] == 401
    assert _req(p, "POST", "/api/punir/preparar", pedir())[0] == 401
    assert _req(p, "POST", "/api/punir/confirmar", {"token": "x"})[0] == 401


def test_rotas_de_punir_recusam_origem_estranha(painel):
    p, sessao = painel
    status, _ = _req(p, "POST", "/api/punir/confirmar", {"token": "x"}, {**sessao, "Origin": "http://evil.example"})
    assert status == 403


def test_sem_ponte_as_rotas_respondem_501_e_nada_executa(painel):
    p, sessao = painel
    assert _req(p, "GET", "/api/punir", cabecalhos=sessao)[1]["ligado"] is False
    assert _req(p, "POST", "/api/punir/preparar", pedir(), sessao)[0] == 501
    assert _req(p, "POST", "/api/punir/confirmar", {"token": "x"}, sessao)[0] == 501


def test_fluxo_completo_pelo_http_com_ponte_falsa(painel):
    p, sessao = painel
    ponte = PonteFalsa()
    p.definir_ponte(ponte)
    p.estado_par.atualizar(estado="pronto", contas={"A": conta("Principal"), "B": conta("Smurf")})
    p.estado_par.definir_steams([A, B])
    status, dados = _req(p, "POST", "/api/punir/preparar", pedir(), sessao)
    assert status == 200 and dados["resumo"]["linhas"][1]["acao"].startswith("Banir")
    assert ponte.recebidos == []                              # preparar não executa
    assert _req(p, "POST", "/api/punir/confirmar", {"token": dados["token"], "steams": [A, B]}, sessao)[0] == 202
    assert len(ponte.recebidos) == 1 and ponte.recebidos[0]["smurfs_ids"] == [B]
    assert _req(p, "GET", "/api/punir", cabecalhos=sessao)[1]["ligado"] is True


# ------------------------------------------------------------------ revisão do Cyber: não punir de novo, revalidar
class PonteSimples:
    def __init__(self):
        self.recebidos = []

    def opcoes(self):
        return {"niveis": NIVEIS, "nivel_padrao": "1"}

    def pode_executar(self):
        return True, ""

    def executar(self, pedido):
        self.recebidos.append(pedido)
        return True, ""

    def execucao(self):
        return None


def test_par_ja_punido_nao_e_punido_de_novo_depois_da_trava_de_15s():
    t = [1000.0]
    pun = punicao.Punicao(PonteSimples(), relogio=lambda: t[0])
    _, d = pun.preparar(pedir(), foto())
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, foto())[0] == 202
    t[0] += 20                                             # passou a trava de duplo clique
    status, d2 = pun.preparar(pedir(), foto())
    assert status == 409 and "já foi punido" in d2["erro"]
    status, _ = pun.preparar(pedir(decisao="sem_punir_principal"), foto())
    assert status == 409                                   # qualquer decisão de punir, com as mesmas contas
    t[0] += punicao.JA_PUNIDO_SEG + 1
    assert pun.preparar(pedir(), foto())[0] == 200         # depois de 30 min a ficha relida decide


def test_token_preparado_antes_da_punicao_nao_pune_de_novo():
    t = [1000.0]
    pun = punicao.Punicao(PonteSimples(), relogio=lambda: t[0])
    _, d1 = pun.preparar(pedir(), foto())
    _, d2 = pun.preparar(pedir(), foto())                  # duas abas preparando
    assert pun.confirmar({"token": d1["token"], "steams": [A, B]}, foto())[0] == 202
    t[0] += 20
    status, dados = pun.confirmar({"token": d2["token"], "steams": [A, B]}, foto())
    assert status == 409 and "já foi punido" in dados["erro"] and len(pun.ponte.recebidos) == 1


def test_confirmar_refaz_o_pedido_com_a_ficha_atual():
    pun = punicao.Punicao(PonteSimples())
    _, d = pun.preparar(pedir(), foto())
    banido_agora = foto(B=conta("Smurf", banido=True))      # foi banido entre o resumo e o confirmar
    status, dados = pun.confirmar({"token": d["token"], "steams": [A, B]}, banido_agora)
    assert status == 409 and "já está banida" in dados["erro"] and pun.ponte.recebidos == []


def test_confirmar_exige_leitura_recente_das_contas_envolvidas():
    velha = (datetime.now() - timedelta(minutes=6)).strftime("%H:%M:%S")
    pun = punicao.Punicao(PonteSimples())
    _, d = pun.preparar(pedir(), foto())
    status, dados = pun.confirmar({"token": d["token"], "steams": [A, B]}, foto(A=conta("Principal", lido_em=velha)))
    assert status == 409 and "mais de 5 minutos" in dados["erro"] and pun.ponte.recebidos == []
    _, d = pun.preparar(pedir(), foto())
    sem_hora = foto(B={**conta("Smurf"), "lido_em": None})
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, sem_hora)[0] == 409


def test_conta_fora_da_punicao_nao_precisa_estar_recente():
    velha = (datetime.now() - timedelta(minutes=30)).strftime("%H:%M:%S")
    pun = punicao.Punicao(PonteSimples())
    _, d = pun.preparar(pedir(steams=[A, B, C]), foto(steams=(A, B, C), C=conta("Terceira", lido_em=velha)))
    assert pun.confirmar({"token": d["token"], "steams": [A, B, C]},
                         foto(steams=(A, B, C), C=conta("Terceira", lido_em=velha)))[0] == 202


def test_idade_da_leitura_vira_a_meia_noite():
    agora = datetime(2026, 11, 17, 0, 2, 0)
    assert punicao.idade_leitura("23:59:00", agora) == 180
    assert punicao.idade_leitura("00:01:00", agora) == 60
    assert punicao.idade_leitura("", agora) is None and punicao.idade_leitura(None, agora) is None


# ------------------------------------------------------------------ revisão do Cyber: duas abas não cruzam o par
def test_preparar_de_uma_aba_nao_pune_o_par_que_outra_aba_abriu():
    """Aba 1 mostra A x B; a aba 2 abriu C x B e o estado lido no servidor (um só) passou a ser o dela. O botão da aba 1
    não pode montar pedido com as contas da aba 2. Sem a conferência dos Steams da página, punia C."""
    pun = punicao.Punicao(PonteSimples())
    da_aba_2 = foto(steams=(C, B))
    for corpo in (pedir(), pedir(decisao="nao_punir"), pedir(steams=None), pedir(steams=[B, A]), pedir(steams=[A])):
        status, dados = pun.preparar(corpo, da_aba_2)
        assert status == 400 and dados["erro"] == punicao.MSG_OUTRA_ABA, corpo
    assert pun.preparar(pedir(steams=[C, B]), da_aba_2)[0] == 200     # a própria aba 2 decide o par dela


def test_confirmar_com_os_steams_de_outra_aba_nao_executa():
    """O confirmar também confere o par que a página mostra; não confere = 409, token gasto e nada executado."""
    pun = punicao.Punicao(PonteSimples())
    _, d = pun.preparar(pedir(), foto())
    status, dados = pun.confirmar({"token": d["token"], "steams": [C, B]}, foto())
    assert status == 409 and dados["erro"] == punicao.MSG_OUTRA_ABA and pun.ponte.recebidos == []
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, foto())[0] == 410      # uso único: não reaproveita


def test_par_cuja_punicao_o_app_recusou_pode_ser_decidido_de_novo():
    """Bloqueio 1 da 1.8 (_punidas): só a punição ACEITA pelo app marca as contas. Recusada (app ocupado, sem admin),
    o staff decide de novo na hora; e "não punir" de um par já punido também é recusado (a decisão já foi dada)."""
    class Recusa(PonteSimples):
        def executar(self, pedido):
            return False, "Sem admin."
    pun = punicao.Punicao(Recusa())
    _, d = pun.preparar(pedir(), foto())
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, foto())[0] == 409
    assert pun.preparar(pedir(), foto())[0] == 200
    t = [1000.0]
    pun = punicao.Punicao(PonteSimples(), relogio=lambda: t[0])
    _, d = pun.preparar(pedir(), foto())
    assert pun.confirmar({"token": d["token"], "steams": [A, B]}, foto())[0] == 202
    t[0] += 20
    assert pun.preparar(pedir(decisao="nao_punir"), foto())[0] == 409


def test_confirmar_refaz_o_pedido_e_pega_nivel_ou_inativa_trocados():
    """Bloqueio 2 da 1.8 (_revalidar): o confirmar refaz o pedido com a ficha ATUAL. Uma conta que deixou de ser lida
    (EMAC caiu) entre o resumo e o confirmar não pode seguir com o pedido velho."""
    pun = punicao.Punicao(PonteSimples())
    _, d = pun.preparar(pedir(), foto())
    sem_emac = foto(B=conta("Smurf", emac=False))
    status, dados = pun.confirmar({"token": d["token"], "steams": [A, B]}, sem_emac)
    assert status == 409 and "Decida de novo" in dados["erro"] and pun.ponte.recebidos == []
