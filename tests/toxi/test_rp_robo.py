"""Testes do robô de Devolver RP. SEM rede: driver falso e HTML anonimizado (fixtures_rp).
Nenhum teste aqui envia algo à GC: o driver falso só registra o que o robô tentaria fazer."""
import os
import queue
import time

import pytest

from modulos.toxi.bot import rp
from modulos.toxi.rp_worker import RPWorker

AQUI = os.path.join(os.path.dirname(__file__), "fixtures_rp")


def ler(nome):
    with open(os.path.join(AQUI, nome), encoding="utf-8") as f:
        return f.read()


PARTIDA = ler("partida.html")
PARTIDA_INEX = ler("partida_inexistente.html")
JOGADOR = ler("jogador.html")
JOGADOR_INEX = ler("jogador_inexistente.html")
PAGINA_404 = ler("pagina_404.html")


# ----------------------------------------------------------------- driver falso
class RelogioFalso:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.5
        return self.t


class DriverFalso:
    """Imita o que o robô usa do Selenium e GRAVA as ações. Nunca fala com a rede."""

    def __init__(self, paginas, rating_depois=None, resposta_partida=None, preenchimento=None):
        self.paginas = paginas                    # url -> html
        self.current_url = ""
        self.page_source = ""
        self.gets = []
        self.cliques_partida = 0
        self.cliques_jogador = 0
        self.preenchidos_partida = []
        self.preenchidos_jogador = []
        self.async_chamadas = []
        self.rating_depois = rating_depois
        self.resposta_partida = resposta_partida if resposta_partida is not None else \
            {"alerts": ["fim (mensagem fictícia)"], "ajax": {"status": 200, "texto": "{}"}}
        self.preenchimento = preenchimento        # força um read-back diferente
        self.login = False
        self.quit_chamado = False

    def get(self, url):
        self.gets.append(url)
        self.current_url = url
        self.page_source = self.paginas.get(url, PAGINA_404)

    def find_elements(self, por, seletor):
        return [object()] if self.login else []

    def quit(self):
        self.quit_chamado = True

    def execute_script(self, js, *args):
        if js == rp.JS_PREENCHER_PARTIDA:
            self.preenchidos_partida.append(args)
            if self.preenchimento is not None:
                return self.preenchimento
            ids = [str(j.id) for j in rp.parse_partida(self.page_source).jogadores]
            return {"ids": ids, "valores": list(args[0]), "motivo": args[1]}
        if js == rp.JS_ENVIAR_PARTIDA:
            self.cliques_partida += 1
            return True
        if js == rp.JS_LER_RESPOSTA_PARTIDA:
            return self.resposta_partida
        if js == rp.JS_PREENCHER_JOGADOR:
            self.preenchidos_jogador.append(args)
            return {"quantidade": args[0], "motivo": args[1], "torneio": args[2], "partida": args[3], "botao": True}
        if js == rp.JS_ENVIAR_JOGADOR:
            self.cliques_jogador += 1
            if self.rating_depois is not None:   # a página "recarrega" já com o novo rating
                self.page_source = JOGADOR.replace('value="1680"', f'value="{self.rating_depois}"')
            return True
        if js == rp.JS_RECARREGOU:
            return True
        if js == rp.JS_DESCER_PAGINA:
            self.rolagens = getattr(self, "rolagens", 0) + 1
            if getattr(self, "sem_rolagem", False):
                raise RuntimeError("sem rolagem")
            return 1000
        raise AssertionError("script inesperado")

    def execute_async_script(self, js, *args):
        self.async_chamadas.append(args)
        return {"ok": True, "status": 200, "texto": "ok"}


URL_P = rp.URL_BASE + "/partida/9100001"
URL_J = rp.URL_BASE + "/jogador/2512789"


def sessao(driver, limite=100):
    return rp.SessaoRP(driver, limite=limite, esperar=lambda s: None, relogio=RelogioFalso(), timeout=10)


def driver_padrao(**kw):
    return DriverFalso({URL_P: PARTIDA, rp.URL_BASE + "/partida/999999999": PARTIDA_INEX,
                        URL_J: JOGADOR, rp.URL_BASE + "/jogador/999999999999": JOGADOR_INEX}, **kw)


# ----------------------------------------------------------------- parser
def test_parse_partida_lista_dez_jogadores_com_pontos_e_times():
    p = rp.parse_partida(PARTIDA)
    assert p.encontrada and p.id == 9100001 and p.tem_formulario
    assert [j.id for j in p.jogadores] == [9000001, 9000002, 9000003, 9000004, 9000005,
                                           9000006, 9000007, 2512789, 9000009, 9000010]
    assert [j.pontos for j in p.jogadores] == [-12, -13, -12, -17, -9, 11, 18, 17, 15, 13]
    assert [j.time for j in p.jogadores] == ["A"] * 5 + ["B"] * 5
    assert [j.indice for j in p.jogadores] == list(range(10))
    assert [v for v, _ in p.motivos] == ["", "service_instability", "server_instability", "cheater", "toxicity", "others"]


def test_parse_partida_ignora_o_formulario_custom_login():
    p = rp.parse_partida(PARTIDA)
    assert len(p.jogadores) == 10    # o playerId do "Custom Login" não vira linha


def test_parse_partida_inexistente_e_404():
    p = rp.parse_partida(PARTIDA_INEX)
    assert not p.encontrada and p.jogadores == [] and "não encontrado" in p.mensagem.lower()
    assert p.tem_formulario          # a página mostra o formulário mesmo assim: o robô não pode confiar nele
    p404 = rp.parse_partida(PAGINA_404)
    assert not p404.encontrada and "404" in p404.mensagem


def test_parse_jogador():
    j = rp.parse_jogador(JOGADOR)
    assert j.encontrado and j.id == 2512789
    assert (j.calibragem, j.rating, j.level) == (0, 1680, 10)
    assert (j.desafio_rp, j.freeze_rp) == (2, 3)
    assert [v for v, _ in j.motivos] == ["", "service_instability", "server_instability", "cheater",
                                         "toxicity", "tournament", "others"]
    assert j.mensagem == "Rating points adicionados com sucesso"   # texto fictício da fixture (h5 vermelho)


def test_parse_jogador_inexistente():
    j = rp.parse_jogador(JOGADOR_INEX)
    assert not j.encontrado and "não encontrado" in j.mensagem.lower()


# ----------------------------------------------------------------- validação
@pytest.mark.parametrize("texto,esperado", [("12", 12), ("+12", 12), ("-12", -12), (" 7 ", 7),
                                            ("−5", -5), ("100", 100), ("-100", -100)])
def test_quantidade_valida(texto, esperado):
    assert rp.validar_quantidade(texto) == esperado


@pytest.mark.parametrize("texto", ["", "   ", None, "abc", "1.5", "1,5", "0", "-0", "+0", "--5", "5-", "1e3",
                                   "12 3", "101", "-101", "9999999999", "٣"])
def test_quantidade_invalida(texto):
    with pytest.raises(rp.ErroValidacao):
        rp.validar_quantidade(texto)


def test_limite_configuravel_e_teto_absoluto():
    assert rp.validar_quantidade("250", limite=300) == 250
    with pytest.raises(rp.ErroValidacao):
        rp.validar_quantidade("251", limite=250)
    assert rp.normalizar_limite("abc") == rp.LIMITE_PADRAO and rp.normalizar_limite("-3") == rp.LIMITE_PADRAO
    assert rp.normalizar_limite("999999999") == rp.LIMITE_MAXIMO_ABSOLUTO


@pytest.mark.parametrize("texto", ["", "abc", "0", "-5", "1.5", "12a", " ", None, "1" * 13])
def test_id_invalido(texto):
    with pytest.raises(rp.ErroValidacao):
        rp.validar_id(texto)


def test_id_valido():
    assert rp.validar_id(" 2512789 ") == 2512789


def test_acao_tipo_e_sugestao():
    assert rp.acao_de(5) == "devolver" and rp.acao_de(-5) == "retirar"
    assert rp.tipo_historico(5) == "rp_devolver" and rp.tipo_historico(-5) == "rp_retirar"
    assert rp.devolucao_sugerida(-12) == 12 and rp.devolucao_sugerida(17) is None and rp.devolucao_sugerida(None) is None
    assert rp.notifica_jogador("") is False and rp.notifica_jogador("cheater") is True


# ----------------------------------------------------------------- envio por partida
def test_partida_exige_confirmacao_e_nao_toca_na_pagina():
    d = driver_padrao()
    with pytest.raises(rp.ErroRP):
        sessao(d).enviar_partida(9100001, {9000001: 12}, "", confirmado=False)
    assert d.gets == [] and d.cliques_partida == 0 and d.preenchidos_partida == []


def test_partida_preenche_linhas_certas_com_sinal_e_clica_uma_vez():
    d = driver_padrao()
    r = sessao(d).enviar_partida(9100001, {9000001: 12, 9000005: -9, 2512789: 3}, "toxicity", confirmado=True)
    (valores, motivo), = d.preenchidos_partida
    assert valores == ["12", "", "", "", "-9", "", "", "3", "", ""]    # sinal negativo preservado
    assert motivo == "toxicity" and d.cliques_partida == 1
    assert r.estado == "enviado" and r.http == 200 and "fim" in r.mensagem


def test_partida_erro_http_vira_erro():
    d = driver_padrao(resposta_partida={"alerts": ["falhou"], "ajax": {"status": 500, "texto": "x"}})
    r = sessao(d).enviar_partida(9100001, {9000001: 12}, "", confirmado=True)
    assert r.estado == "erro" and r.http == 500 and not r.ok


def test_partida_sem_resposta_nao_diz_sucesso():
    d = driver_padrao(resposta_partida={"alerts": [], "ajax": None})
    r = sessao(d).enviar_partida(9100001, {9000001: 12}, "", confirmado=True)
    assert r.estado == "erro" and "sem resposta" in r.detalhe.lower()


def test_partida_jogador_que_nao_esta_na_partida_nao_envia():
    d = driver_padrao()
    with pytest.raises(rp.ErroPagina):
        sessao(d).enviar_partida(9100001, {1234567: 5}, "", confirmado=True)
    assert d.cliques_partida == 0 and d.preenchidos_partida == []


def test_partida_inexistente_nao_envia_mesmo_com_formulario_na_tela():
    d = driver_padrao()
    with pytest.raises(rp.ErroPagina):
        sessao(d).enviar_partida(999999999, {9000001: 5}, "", confirmado=True)
    assert d.cliques_partida == 0


def test_partida_valores_invalidos_param_antes_de_abrir_a_pagina():
    for qtds in ({9000001: 0}, {9000001: "abc"}, {9000001: 101}, {9000001: ""}, {}, {"x": 5}):
        d = driver_padrao()
        with pytest.raises(rp.ErroValidacao):
            sessao(d).enviar_partida(9100001, qtds, "", confirmado=True)
        assert d.gets == [] and d.cliques_partida == 0


def test_partida_motivo_invalido_ou_so_de_jogador_e_recusado():
    for motivo in ("tournament", "qualquer", None):
        d = driver_padrao()
        if motivo is None:       # None vira "" (sem notificação): permitido
            sessao(d).enviar_partida(9100001, {9000001: 5}, motivo, confirmado=True)
            continue
        with pytest.raises(rp.ErroValidacao):
            sessao(d).enviar_partida(9100001, {9000001: 5}, motivo, confirmado=True)
        assert d.cliques_partida == 0


def test_partida_se_a_pagina_mudou_e_o_readback_difere_nada_e_enviado():
    d = driver_padrao(preenchimento={"ids": ["1"], "valores": ["5"], "motivo": ""})
    with pytest.raises(rp.ErroPagina):
        sessao(d).enviar_partida(9100001, {9000001: 5}, "", confirmado=True)
    assert d.cliques_partida == 0


def test_partida_respeita_limite_configurado():
    d = driver_padrao()
    with pytest.raises(rp.ErroValidacao):
        sessao(d, limite=10).enviar_partida(9100001, {9000001: 12}, "", confirmado=True)
    sessao(driver_padrao(), limite=12).enviar_partida(9100001, {9000001: 12}, "", confirmado=True)


# ----------------------------------------------------------------- envio por jogador
def test_jogador_exige_confirmacao():
    d = driver_padrao()
    with pytest.raises(rp.ErroRP):
        sessao(d).enviar_jogador(2512789, 5, "", confirmado=False)
    assert d.gets == [] and d.cliques_jogador == 0


def test_jogador_negativo_chega_como_negativo_e_confirma_pelo_rating():
    d = driver_padrao(rating_depois=1670)
    r = sessao(d).enviar_jogador(2512789, -10, "others", confirmado=True)
    assert d.preenchidos_jogador == [("-10", "others", "", "")] and d.cliques_jogador == 1
    assert (r.estado, r.rating_antes, r.rating_depois) == ("confirmado", 1680, 1670)


def test_jogador_positivo_sem_mudanca_de_rating_fica_so_enviado():
    d = driver_padrao(rating_depois=1680)
    r = sessao(d).enviar_jogador(2512789, 10, "", confirmado=True)
    assert r.estado == "enviado" and "confira" in r.detalhe.lower()


def test_jogador_campeonato_e_partida_so_vao_com_o_motivo_certo():
    d = driver_padrao(rating_depois=1685)
    sessao(d).enviar_jogador(2512789, 5, "tournament", torneio_id=555, partida_id=777, confirmado=True)
    assert d.preenchidos_jogador[-1] == ("5", "tournament", "555", "")
    d2 = driver_padrao(rating_depois=1685)
    sessao(d2).enviar_jogador(2512789, 5, "cheater", torneio_id=555, partida_id=777, confirmado=True)
    assert d2.preenchidos_jogador[-1] == ("5", "cheater", "", "777")


def test_jogador_inexistente_ou_invalido_nao_envia():
    d = driver_padrao()
    with pytest.raises(rp.ErroPagina):
        sessao(d).enviar_jogador(999999999999, 5, "", confirmado=True)
    assert d.cliques_jogador == 0
    for args in ((2512789, 0, ""), (2512789, "x", ""), (2512789, 101, ""), (0, 5, ""), (2512789, 5, "inventado")):
        d = driver_padrao()
        with pytest.raises(rp.ErroValidacao):
            sessao(d).enviar_jogador(*args, confirmado=True)
        assert d.cliques_jogador == 0 and d.gets == []


def test_sem_sessao_levanta_erro_de_sessao_e_nao_preenche():
    d = driver_padrao()
    d.login = True
    with pytest.raises(rp.ErroSessao):
        sessao(d).enviar_jogador(2512789, 5, "", confirmado=True)
    assert d.preenchidos_jogador == []
    d2 = driver_padrao()
    d2.paginas[URL_J] = JOGADOR
    d2.get(rp.URL_BASE + "/login")   # redirecionamento para login
    d2.current_url = "https://gamersclub.com.br/admins/login"
    s = sessao(d2)
    assert s._precisa_login() is True


# ----------------------------------------------------------------- Desafio / Freeze RP
def test_desafio_e_freeze_exigem_digitar_confirmar():
    d = driver_padrao()
    s = sessao(d)
    with pytest.raises(rp.ErroRP):
        s.alterar_desafio_rp(2512789, 3, confirmado=True, texto_digitado="sim")
    with pytest.raises(rp.ErroRP):
        s.alterar_freeze_rp(2512789, 3, confirmado=False, texto_digitado="confirmar")
    assert d.async_chamadas == []
    r = s.alterar_desafio_rp(2512789, 3, confirmado=True, texto_digitado="confirmar")
    assert r.ok and d.async_chamadas[-1] == ("/admins/skill-level/challenge_rp", 2512789,
                                              "double_rating_points_matches_remaining", 3)
    s.alterar_freeze_rp(2512789, 0, confirmado=True, texto_digitado="confirmar")
    assert d.async_chamadas[-1][0] == "/admins/skill-level/freeze_rp"
    for ruim in (-1, 5000, "x"):
        with pytest.raises(rp.ErroValidacao):
            s.alterar_desafio_rp(2512789, ruim, confirmado=True, texto_digitado="confirmar")


# ----------------------------------------------------------------- duplicidade
def test_registro_de_sessao_avisa_repeticao():
    reg = rp.RegistroSessao()
    k = reg.chave_partida(9100001, {9000001: 12, 9000002: 13}, "")
    assert not reg.repetida(k) and not reg.partida_ja_enviada(9100001)
    reg.marcar(k)
    assert reg.repetida(reg.chave_partida(9100001, {9000002: 13, 9000001: 12}, ""))   # ordem não importa
    assert not reg.repetida(reg.chave_partida(9100001, {9000001: 12, 9000002: 14}, ""))
    assert reg.partida_ja_enviada(9100001) and not reg.partida_ja_enviada(1)
    kj = reg.chave_jogador(2512789, -5, "others")
    assert not reg.repetida(kj)
    reg.marcar(kj)
    assert reg.repetida(reg.chave_jogador(2512789, -5, "others")) and not reg.repetida(reg.chave_jogador(2512789, 5, "others"))


# ----------------------------------------------------------------- worker (thread, sem rede)
def _worker(driver, historico):
    eventos = queue.Queue()
    w = RPWorker({}, eventos, headless=lambda: True, limite=lambda: 100,
                 abrir=lambda navegador, config, headless=True: driver,
                 registrar=lambda *a: historico.append(a),
                 sessao_cls=lambda d, limite: sessao(d, limite))
    return w, eventos


def _coletar_ate(eventos, nome_final, timeout=10):
    fim = time.time() + timeout
    saida = []
    while time.time() < fim:
        try:
            ev = eventos.get(timeout=0.2)
        except queue.Empty:
            continue
        saida.append(ev)
        if ev[0] == nome_final:
            return saida
    raise AssertionError(f"evento {nome_final} não chegou: {saida}")


def test_worker_busca_partida_e_jogador():
    d = driver_padrao()
    w, ev = _worker(d, [])
    w.pedir({"tipo": "buscar_partida", "id": 9100001})
    p = [e for e in _coletar_ate(ev, "rp_partida") if e[0] == "rp_partida"][0][1]
    assert p.encontrada and len(p.jogadores) == 10
    w.pedir({"tipo": "buscar_jogador", "id": 2512789})
    j = [e for e in _coletar_ate(ev, "rp_jogador") if e[0] == "rp_jogador"][0][1]
    assert j.encontrado and j.rating == 1680
    w.encerrar()
    assert d.quit_chamado


def test_worker_partida_registra_historico_por_jogador_sem_segredos():
    d = driver_padrao()
    hist = []
    w, ev = _worker(d, hist)
    w.pedir({"tipo": "enviar_partida", "id": 9100001, "quantidades": {9000001: 12, 9000005: -9},
             "motivo": "toxicity", "confirmado": True})
    eventos = _coletar_ate(ev, "rp_fim")
    w.encerrar()
    resultados = [e[1] for e in eventos if e[0] == "rp_resultado"]
    assert {r["jogador"] for r in resultados} == {9000001, 9000005}
    assert d.cliques_partida == 1
    assert sorted(h[0] for h in hist) == ["rp_devolver", "rp_retirar"]
    por_alvo = {h[1]: h for h in hist}
    assert por_alvo["9000001"][2]["quantidade"] == 12 and por_alvo["9000005"][2]["quantidade"] == -9
    for _tipo, _alvo, payload, _admin in hist:
        assert set(payload) <= {"quantidade", "motivo", "origem", "partida_id", "estado", "rating_antes", "rating_depois"}
        assert payload["motivo"] == "toxicity" and payload["origem"] == "partida" and payload["partida_id"] == 9100001
    assert w.registro.partida_ja_enviada(9100001)


def test_worker_sem_confirmacao_nao_envia_e_avisa_erro():
    d = driver_padrao()
    hist = []
    w, ev = _worker(d, hist)
    w.pedir({"tipo": "enviar_partida", "id": 9100001, "quantidades": {9000001: 12}, "motivo": ""})
    eventos = _coletar_ate(ev, "rp_erro")
    w.encerrar()
    assert d.cliques_partida == 0 and hist == [] and "confirma" in eventos[-1][2].lower()


def test_worker_jogador_negativo_vai_para_historico_como_retirar():
    d = driver_padrao(rating_depois=1675)
    hist = []
    w, ev = _worker(d, hist)
    w.pedir({"tipo": "enviar_jogador", "id": 2512789, "quantidade": -5, "motivo": "", "confirmado": True})
    eventos = _coletar_ate(ev, "rp_fim")
    w.encerrar()
    r = [e[1] for e in eventos if e[0] == "rp_resultado"][0]
    assert r["estado"] == "confirmado" and r["rating_antes"] == 1680 and r["rating_depois"] == 1675
    assert hist[0][0] == "rp_retirar" and hist[0][1] == "2512789"


def test_worker_validacao_reprovada_nao_chega_na_pagina():
    d = driver_padrao()
    w, ev = _worker(d, [])
    w.pedir({"tipo": "enviar_jogador", "id": 2512789, "quantidade": 5000, "motivo": "", "confirmado": True})
    _coletar_ate(ev, "rp_erro")
    w.encerrar()
    assert d.cliques_jogador == 0


def test_worker_ociosidade_nao_fecha_com_comando_na_fila_e_encerra_limpo():
    d = driver_padrao()
    w, ev = _worker(d, [])
    w.pedir({"tipo": "buscar_partida", "id": 9100001})
    _coletar_ate(ev, "rp_partida")
    assert w.navegador_aberto()
    w.fechar_navegador()
    for _ in range(50):
        if not w.navegador_aberto():
            break
        time.sleep(0.1)
    assert not w.navegador_aberto() and d.quit_chamado
    w.encerrar()


# ----------------------------------------------------------------- já devolvido na partida (atividades do perfil)
ATIVIDADE = ("<p>Rating Points alterados na partida: 9100001 - (Anterior: 1400 - Atual: 1416 - Diferenca: 16) - Admin #263622.</p>")


def _enviar_e_coletar(d, quantidades):
    hist = []
    w, ev = _worker(d, hist)
    w.pedir({"tipo": "enviar_partida", "id": 9100001, "quantidades": quantidades, "motivo": "toxicity", "confirmado": True})
    eventos = _coletar_ate(ev, "rp_fim")
    w.encerrar()
    return eventos, hist


def test_quem_ja_recebeu_a_partida_nao_recebe_de_novo_e_os_outros_recebem():
    d = driver_padrao()
    d.paginas[rp.URL_BASE + "/jogador/9000001"] = "<html><body>" + ATIVIDADE + "</body></html>"
    eventos, hist = _enviar_e_coletar(d, {9000001: 12, 9000002: 8})
    res = {e[1]["jogador"]: e[1] for e in eventos if e[0] == "rp_resultado"}
    assert res[9000001]["estado"] == "pulado" and res[9000002]["estado"] in ("enviado", "confirmado")
    assert d.cliques_partida == 1
    enviados = d.preenchidos_partida[0][0]
    assert "12" not in enviados and "8" in enviados                       # só o segundo foi preenchido
    assert [h[1] for h in hist] == ["9000002"]                            # histórico só do que foi enviado
    assert eventos[-1][1]["pulados"] == 1


def test_todos_ja_receberam_nada_e_enviado():
    d = driver_padrao()
    for jid in (9000001, 9000002):
        d.paginas[rp.URL_BASE + f"/jogador/{jid}"] = "<html><body>" + ATIVIDADE + "</body></html>"
    eventos, hist = _enviar_e_coletar(d, {9000001: 12, 9000002: 8})
    assert d.cliques_partida == 0 and hist == [] and eventos[-1][1]["pulados"] == 2


def test_perfil_que_nao_da_para_conferir_nao_recebe_na_duvida():
    d = driver_padrao()
    d.sem_rolagem = True
    eventos, hist = _enviar_e_coletar(d, {9000001: 12})
    res = [e[1] for e in eventos if e[0] == "rp_resultado"][0]
    assert res["estado"] == "pulado" and "conferir" in res["detalhe"] and d.cliques_partida == 0


def test_retirada_nao_e_conferida_no_perfil():
    d = driver_padrao()
    eventos, hist = _enviar_e_coletar(d, {9000005: -9})
    assert d.cliques_partida == 1 and getattr(d, "rolagens", 0) == 0
