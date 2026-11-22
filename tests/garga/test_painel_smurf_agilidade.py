"""Painel de Smurf mais rápido e com veredito: navegador compartilhado, pré-leitura, cartão do mouse, pares vistos,
par decidido some da lista e marcação Sim/Não no EMAC (ação real: na dúvida não clica)."""
import threading
import time

import pytest

from modulos.garga.painel_smurf import categorizar, leitor_par, navegador, servidor

A, B, C, D = "76561198000000001", "76561198000000002", "76561198000000003", "76561198000000004"


# ------------------------------------------------------------------ pré-leitura e cartão do mouse
class SessaoFalsa:
    def __init__(self, login_ok=True, urgente_depois=None):
        self.aberto = navegador.Aberto(None, True)
        self.aberto.login_ok = login_ok
        self.aberto.pagina = lambda: "pagina"
        self.urgente_depois, self.chamadas = urgente_depois, 0

    def executar(self, funcao, invisivel=True, prioridade=0):
        return funcao(self.aberto)

    def tem_urgente(self):
        self.chamadas += 1
        return self.urgente_depois is not None and self.chamadas > self.urgente_depois


def ficha(steam, erros=None):
    return {"steam64": steam, "emac": {"nick": "n" + steam[-1], "gc_id": "1", "ip": "1.2.3.4"}, "perfil_publico": {},
            "admin": {"banido": False}, "erros": erros or {}}


@pytest.fixture(autouse=True)
def cache_limpo():
    leitor_par.limpar_cache()
    leitor_par._resumos.clear()
    leitor_par._resumos_em_curso.clear()
    yield
    leitor_par.limpar_cache()


def test_preleitura_guarda_as_proximas_contas_no_cache():
    lidas = []
    n = leitor_par.preler([A, B, C], sessao=SessaoFalsa(), ler_conta=lambda p, s: lidas.append(s) or ficha(s))
    assert n == 3 and lidas == [A, B, C]
    with leitor_par._trava_cache:
        assert all(leitor_par._do_cache(x) for x in (A, B, C))


def test_preleitura_para_quando_o_staff_abre_outro_par():
    lidas = []
    leitor_par.preler([A, B, C], sessao=SessaoFalsa(urgente_depois=1), ler_conta=lambda p, s: lidas.append(s) or ficha(s))
    assert lidas == [A]


def test_preleitura_nunca_pede_login_nem_guarda_ficha_caida_no_login():
    lidas = []
    leitor_par.preler([A], sessao=SessaoFalsa(login_ok=False), ler_conta=lambda p, s: lidas.append(s) or ficha(s))
    assert lidas == []
    s = SessaoFalsa()
    leitor_par.preler([A, B], sessao=s, ler_conta=lambda p, st: ficha(st, {"admin": "login"}))
    assert s.aberto.login_ok is False
    with leitor_par._trava_cache:
        assert leitor_par._do_cache(A) is None


def test_preleitura_ignora_o_que_ja_esta_no_cache_e_lixo():
    leitor_par._guardar(A, leitor_par.para_pagina(ficha(A), A))
    lidas = []
    leitor_par.preler([A, "x", "gc:1", B], sessao=SessaoFalsa(), ler_conta=lambda p, s: lidas.append(s) or ficha(s))
    assert lidas == [B]


def test_resumo_do_mouse_sem_ip_e_com_banimento_quando_conhecido():
    leitor_par._guardar(A, leitor_par.para_pagina(ficha(A), A))
    r = leitor_par.pedir_resumo(A)
    assert r["nick"] == "n1" and r["banido"] is False and "ip" not in r


def test_resumo_do_mouse_le_so_o_emac_em_segundo_plano():
    emac = {"nick": "Na Testinha", "level": "11", "tipo_conta": "Free", "gc_id": "2756452",
            "ultimo_login": "28/10/2026 10:46", "ip": "177.71.95.19"}
    assert leitor_par.pedir_resumo(B, sessao=SessaoFalsa(), ler_emac=lambda p, s: emac) is None
    for _ in range(50):
        if leitor_par.resumo_do_cache(B):
            break
        time.sleep(0.02)
    r = leitor_par.resumo_do_cache(B)
    assert r["nick"] == "Na Testinha" and r["gc_id"] == "2756452" and "ip" not in r


def test_resumo_do_mouse_sem_login_conferido_nao_abre_login():
    leitor_par.pedir_resumo(C, sessao=SessaoFalsa(login_ok=False), ler_emac=lambda p, s: pytest.fail("leu"),
                            conferir=lambda aberto: False)
    for _ in range(50):
        if leitor_par.resumo_do_cache(C):
            break
        time.sleep(0.02)
    assert leitor_par.resumo_do_cache(C) == {"indisponivel": True}
    relogio = leitor_par._relogio
    try:
        leitor_par._relogio = lambda: relogio() + 60          # "não deu" não fica guardado: tenta de novo depois
        assert leitor_par.resumo_do_cache(C) is None
    finally:
        leitor_par._relogio = relogio


def test_conferir_login_quieto_so_olha():
    s = SessaoFalsa(login_ok=True)
    assert leitor_par.conferir_login_quieto(s.aberto) is True      # já conferido: nem abre página


def test_resumo_recusa_steam_invalida():
    with pytest.raises(ValueError):
        leitor_par.pedir_resumo("javascript:1")


# ------------------------------------------------------------------ servidor: vistos, decididos e veredito
def par(pid, a, b):
    return {"id": pid, "steam_a": a, "steam_b": b}


@pytest.fixture
def painel():
    p = servidor.PainelSmurf(criar_leitor=lambda *a, **k: threading.Thread(target=lambda: None), porta=0)
    p.estado.atualizar(estado="pronto", pares=[par(1, A, B), par(2, C, D)])
    p.marcados = []
    p.marcar = lambda a, b, r, invisivel=True: (p.marcados.append((a, b, r)), (True, "Marcado."))[1]
    return p


def esperar(cond):
    for _ in range(100):
        if cond():
            return True
        time.sleep(0.02)
    return False


def foto_par(pid=1, steams=(A, B)):
    return {"estado": "pronto", "id": pid, "steams": list(steams), "contas": {}}


def test_abrir_um_par_marca_as_duas_steam_como_vistas(painel):
    painel.ver_par(par(1, A, B))
    assert painel.foto_estado()["vistos"] == sorted([A, B])
    assert painel.marcar_visto({"steam": C})[0] == 200 and C in painel.foto_estado()["vistos"]
    assert painel.marcar_visto({"steam": "abc"})[0] == 400


def test_comparar_contas_nao_marca_visto(painel):
    painel.ver_par({"entradas": [A, B]})
    assert painel.foto_estado()["vistos"] == []


def test_veredito_tira_o_par_da_lista_e_marca_uma_vez(painel):
    assert painel._decidir(foto_par(), "nao", [A, B]) is True
    assert [p["id"] for p in painel.foto_estado()["pares"]] == [2]
    assert esperar(lambda: painel.marcados == [(A, B, "nao")])
    assert painel._decidir(foto_par(), "nao", [A, B]) is False           # duplo clique não marca de novo
    assert esperar(lambda: painel.foto_estado()["marcacoes"][0]["estado"] == "ok")


@pytest.mark.parametrize("f", [foto_par(pid=None), foto_par(pid=9), foto_par(steams=(A, C)), foto_par(steams=(A,))])
def test_veredito_so_marca_par_desta_busca_com_as_mesmas_steam(painel, f):
    assert painel._decidir(f, "nao", f["steams"]) is False
    time.sleep(0.05)
    assert painel.marcados == [] and len(painel.foto_estado()["pares"]) == 2


def test_falha_ao_marcar_avisa_mas_o_par_continua_fora_da_lista(painel):
    painel.marcar = lambda *a, **k: (False, 'Não marquei "Não" no EMAC: o par não apareceu. Marque lá.')
    painel._decidir(foto_par(), "nao", [A, B])
    assert esperar(lambda: painel.foto_estado()["marcacoes"][0]["estado"] == "falhou")
    assert [p["id"] for p in painel.foto_estado()["pares"]] == [2]


class PunicaoFalsa:
    def __init__(self, passos):
        self.passos = list(passos)
        self.ultimo_pedido = {"smurfs_ids": [B], "main_id": A, "steams": [A, B]}

    def execucao(self):
        return self.passos.pop(0) if len(self.passos) > 1 else self.passos[0]


def vigiar(painel, passos):
    painel.punicao = PunicaoFalsa(passos)
    return painel._vigiar_punicao(foto_par(), painel.punicao.ultimo_pedido, passo=0, limite=2, dormir=lambda s: None)


def test_punicao_concluida_com_a_smurf_banida_marca_sim(painel):
    ok = vigiar(painel, [None, {"estado": "aceita", "em_curso": False, "alvos": []},
                         {"estado": "executando", "em_curso": True, "alvos": []},
                         {"estado": "executando", "em_curso": False,
                          "alvos": [{"id": B, "estado": "concluido"}, {"id": A, "estado": "concluido"}]}])
    assert ok is True and esperar(lambda: painel.marcados == [(A, B, "sim")])


@pytest.mark.parametrize("fim", [
    {"estado": "recusada", "em_curso": False, "alvos": []},
    {"estado": "executando", "em_curso": False, "alvos": [{"id": B, "estado": "falhou"}]},
    {"estado": "executando", "em_curso": False, "alvos": [{"id": A, "estado": "concluido"}]},     # smurf sem status
    {"estado": "executando", "em_curso": False, "alvos": [{"id": B, "estado": "interrompido"}]},
])
def test_punicao_que_nao_terminou_bem_nao_marca_nem_tira_da_lista(painel, fim):
    assert vigiar(painel, [fim]) is False
    time.sleep(0.05)
    assert painel.marcados == [] and len(painel.foto_estado()["pares"]) == 2


def test_punicao_que_nunca_termina_desiste_sem_marcar(painel):
    painel.punicao = PunicaoFalsa([{"estado": "executando", "em_curso": True, "alvos": []}])
    relogio = iter(range(0, 100, 1))
    assert painel._vigiar_punicao(foto_par(), {"smurfs_ids": [B], "steams": [A, B]}, passo=0, limite=5, dormir=lambda s: None,
                                  agora=lambda: next(relogio)) is False
    assert painel.marcados == []


def test_nao_punir_so_marca_depois_de_confirmado(painel):
    class Ponte:
        def opcoes(self):
            return {"niveis": [("1", "1")], "nivel_padrao": "1"}
    painel.punicao.ponte = Ponte()
    painel.estado_par = leitor_par.EstadoPar(1, [A, B])
    painel.estado_par.atualizar(estado="pronto")
    status, dados = painel.punir_preparar({"decisao": "nao_punir", "steams": [A, B]})
    assert status == 200 and dados["sem_acao"] and "marcando" not in dados and '"Não"' in dados["resumo"]["mensagem"]
    assert len(painel.foto_estado()["pares"]) == 2
    status, dados = painel.punir_preparar({"decisao": "nao_punir", "confirmado": True, "steams": [A, B]})
    assert dados["marcando"] is True and esperar(lambda: painel.marcados == [(A, B, "nao")])


def test_resumo_e_preleitura_pelo_servidor(painel):
    painel.pedir_resumo = lambda s, invisivel=True: None if s == A else {"nick": "x"}
    assert painel.resumo({"steam": A}) == (202, {"ok": True, "pendente": True})
    assert painel.resumo({"steam": B})[1]["resumo"] == {"nick": "x"}
    pedidos = []
    painel.preler_contas = lambda steams, invisivel=True: pedidos.append(steams)
    assert painel.preler({"pares": [par(2, C, D)]})[0] == 202
    assert esperar(lambda: pedidos == [[C, D]])
    assert painel.preler({"pares": [par(1, A, B)] * 3})[0] == 400
    assert painel.preler({"pares": [{"steam_a": A, "steam_b": A}]})[0] == 400


# ------------------------------------------------------------------ marcar Sim/Não na página do EMAC (falsa)
class Loc:
    def __init__(self, itens):
        self.itens = itens

    def filter(self, has_text=None):
        if hasattr(has_text, "search"):
            return Loc([i for i in self.itens if has_text.search(i.texto)])
        return Loc([i for i in self.itens if has_text in i.texto])

    def count(self):
        return len(self.itens)

    @property
    def first(self):
        return self.itens[0]

    def locator(self, _sel):
        return Loc(self.itens[0].botoes)


class Botao:
    def __init__(self, texto, pagina):
        self.texto, self.pagina = texto, pagina

    def inner_text(self, timeout=0):
        return self.texto

    def get_attribute(self, _):
        return None

    def click(self):
        self.pagina.clicados.append(self.texto)
        if self.pagina.dialogo:
            for f in self.pagina.ouvintes:
                f(type("D", (), {"dismiss": lambda s: None})())


class Linha:
    def __init__(self, texto, botoes):
        self.texto, self.botoes = texto, botoes

    def locator(self, _sel):
        return Loc(self.botoes)


class Resposta:
    def __init__(self, status):
        self.status, self.ok = status, 200 <= status < 300


class Esperar:
    def __init__(self, pagina):
        self.pagina = pagina

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if self.pagina.sem_resposta and a[0] is None:
            raise type("TimeoutError", (Exception,), {})("Timeout")
        return False

    @property
    def value(self):
        return Resposta(self.pagina.status)


class PaginaEmac:
    def __init__(self, linhas_txt, botoes=("Sim", "Não"), status=200, dialogo=False, sem_resposta=False):
        self.clicados, self.ouvintes = [], []
        self.status, self.dialogo, self.sem_resposta = status, dialogo, sem_resposta
        self.linhas = [Linha(t, [Botao(b, self) for b in botoes]) for t in linhas_txt]

    def wait_for_selector(self, *a, **k):
        pass

    def wait_for_timeout(self, *a):
        pass

    def locator(self, _sel):
        return Loc(self.linhas)

    def on(self, _ev, f):
        self.ouvintes.append(f)

    def remove_listener(self, _ev, f):
        self.ouvintes.remove(f)

    def expect_response(self, *a, **k):
        return Esperar(self)


@pytest.fixture(autouse=True)
def sem_pesquisar(monkeypatch):
    monkeypatch.setattr(categorizar.coletor, "capturar_cabecalhos", lambda pagina: {})


def test_marca_clicando_no_botao_da_linha_do_par():
    pg = PaginaEmac([f"{C} {D} Sim Sim", f"{A} {B} Sim Sim"])
    categorizar.marcar_na_pagina(pg, A, B, "nao")
    assert pg.clicados == ["Não"]


@pytest.mark.parametrize("pg, motivo", [
    (PaginaEmac([f"{C} {D}"]), "não apareceu"),
    (PaginaEmac([f"{A} {B}", f"{B} {A}"]), "mais de uma vez"),
    (PaginaEmac([f"{A} {B}"], botoes=("Sim", "Sim", "Não")), "único botão"),
    (PaginaEmac([f"{A} {B}"], botoes=("Não",)), "único botão"),
    (PaginaEmac([f"{A} {B}"], dialogo=True), "confirmação"),
    (PaginaEmac([f"{A} {B}"], sem_resposta=True), "não confirmou"),
    (PaginaEmac([f"{A} {B}"], status=500), "recusou"),
])
def test_na_duvida_nao_marca(pg, motivo):
    with pytest.raises(categorizar.NaoMarcou, match=motivo):
        categorizar.marcar_na_pagina(pg, A, B, "sim")
    assert pg.clicados in ([], ["Sim"])           # no máximo o clique único, nunca repetido


def test_botao_que_parece_desfazer_e_bloqueado():
    from toxigarga_core.seguranca.trava_acoes import AcaoProibida
    pg = PaginaEmac([f"{A} {B}"], botoes=("Sim", "Não"))
    pg.linhas[0].botoes[0].get_attribute = lambda nome: "Remover punição" if nome == "title" else None
    with pytest.raises(AcaoProibida):
        categorizar.marcar_na_pagina(pg, A, B, "sim")
    assert pg.clicados == []


@pytest.mark.parametrize("a, b, r", [(A, B, "talvez"), (A, A, "sim"), ("1", B, "sim")])
def test_marcacao_invalida_nao_abre_nada(a, b, r):
    with pytest.raises(ValueError):
        categorizar.marcar_na_pagina(PaginaEmac([f"{A} {B}"]), a, b, r)


def test_link_para_outro_navegador_e_de_uso_unico_e_da_mesma_sessao():
    p = servidor.PainelSmurf(porta=0)
    try:
        p.iniciar()
        sessao = p.trocar_chave(p.chave)
        status, d = p.link_outro_navegador({})
        chave = d["link"].split("#k=")[1]
        assert status == 200 and p.trocar_chave(chave) == sessao
        assert p.trocar_chave(chave) is None                 # vale uma vez
    finally:
        p.encerrar()
    assert p.link_outro_navegador({})[0] == 401             # app fechado: sem link


def test_cartao_do_mouse_avisa_banimento_pelo_emac_e_admin_manda():
    from modulos.garga.painel_smurf import contas
    ban = contas.ban_do_emac({"banido": True, "ban_texto": "Player está BANIDO: Smurf por fulano em 01/10/2026 até 01/10/2099"})
    assert ban["banido"] is True and ban["motivo_ban"]
    assert contas.ban_do_emac({}) == {"banido": False, "motivo_ban": ""}
    r = leitor_par.resumo_de({"nick": "x", **ban})
    assert r["banido"] is True and r["motivo_ban"] == ban["motivo_ban"]
    assert leitor_par.resumo_de({"nick": "x", **ban}, {"banido": False})["banido"] is False   # Admin GC lido manda
    assert "banido" not in leitor_par.resumo_de({"nick": "x"})                                 # servidor velho: não chuta


def test_veredito_de_uma_aba_nao_marca_o_par_que_outra_aba_abriu(painel):
    """Revisão do Cyber: com duas abas, o estado lido é o da última que abriu um par. O "Não punir" (e a vigia do
    "Sim") só marca no EMAC se os Steams da página forem os do par lido. Sem isto, marcava o par da outra aba."""
    class Ponte:
        def opcoes(self):
            return {"niveis": [("1", "1")], "nivel_padrao": "1"}
    painel.punicao.ponte = Ponte()
    painel.estado_par = leitor_par.EstadoPar(2, [C, D])                 # a aba 2 abriu o par 2
    painel.estado_par.atualizar(estado="pronto")
    status, _ = painel.punir_preparar({"decisao": "nao_punir", "confirmado": True, "steams": [A, B]})   # aba 1
    assert status == 400
    for steams in ([A, B], [D, C], None, [C]):
        assert painel._decidir({"estado": "pronto", "id": 2, "steams": [C, D]}, "nao", steams) is False
    time.sleep(0.05)
    assert painel.marcados == [] and len(painel.foto_estado()["pares"]) == 2
    painel.punicao = PunicaoFalsa([{"estado": "executando", "em_curso": False,
                                    "alvos": [{"id": B, "estado": "concluido"}]}])
    assert painel._vigiar_punicao(foto_par(pid=1, steams=(A, B)), {"smurfs_ids": [B], "steams": [C, D]}, passo=0,
                                  limite=2, dormir=lambda s: None) is False
    assert painel.marcados == []


@pytest.mark.parametrize("rodando, trecho", [(True, "Confira no EMAC antes de repetir"), (False, "Marque lá")])
def test_marcar_que_passou_do_prazo_nao_diz_nao_marquei_se_ja_estava_rodando(rodando, trecho):
    """Ressalva do Cyber: estourado o prazo com a tarefa JÁ rodando, o clique pode ter acontecido. "Não marquei... Marque
    lá" levaria o staff a marcar de novo; a mensagem manda conferir. Ainda na fila: nada rodou, "Marque lá" vale."""
    class Sessao:
        def executar(self, funcao, invisivel=True, prioridade=0):
            raise navegador.TempoEsgotado("demorou", rodando=rodando)
    ok, msg = categorizar.marcar(A, B, "sim", sessao=Sessao())
    assert ok is False and trecho in msg
    assert ("Não marquei" in msg) is (not rodando)
