"""Painel de Smurf: pares por intervalo (puro) e o laço de páginas do coletor (sem navegador)."""
import pytest

from modulos.garga.painel_smurf import coletor, pares

A, B, C = "76561198635481448", "76561199375285263", "76561198637600236"


def _par(pid, criado, hwid=True, ip=True, a=A, b=B, score="0.231327"):
    return {"id": pid, "steam_1": a, "steam_2": b, "score": score, "is_smurf": False, "hwid_link": hwid, "ip_link": ip,
            "hwid_match": hwid, "ip_match": ip, "categorized_at": None, "created_at": criado, "updated_at": criado,
            "suspectOne": {"steam64": a, "lastlogin": "2026-10-21T20:24:23.000Z", "audio": {"object_key": "x/y.ogg"}},
            "suspectTwo": {"steam64": b, "lastlogin": "2026-10-20T10:00:00.000Z", "audio": {"object_key": "x/z.ogg"}}}


def test_intervalo_em_horario_de_brasilia():
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T10:58")
    dentro = _par(1, "2026-09-18T03:00:00.000Z")         # 00:00 de Brasília
    antes = _par(2, "2026-09-18T02:59:59.000Z")          # 23:59:59 do dia 17 em Brasília
    depois = _par(3, "2026-09-19T13:59:00.000Z")         # 10:59 de Brasília
    assert [p["id"] for p in pares.filtrar([dentro, antes, depois], desde, ate)] == [1]


@pytest.mark.parametrize("desde, ate", [("", "2026-09-19T10:58"), ("2026-09-19T00:00", "2026-09-18T00:00"),
                                        ("2026-08-01T00:00", "2026-09-19T00:00"), ("ontem", "hoje")])
def test_intervalo_invalido(desde, ate):
    with pytest.raises(ValueError):
        pares.ler_intervalo(desde, ate)


def test_filtra_hwid_ip_sem_repetir_e_sem_steam_invalida():
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-30T00:00")
    itens = [_par(1, "2026-09-20T12:00:00Z"), _par(1, "2026-09-20T12:00:00Z"), _par(2, "2026-09-20T12:00:00Z", ip=False),
             _par(3, "2026-09-20T12:00:00Z", hwid=False), _par(4, "2026-09-20T12:00:00Z", b="123")]
    assert [p["id"] for p in pares.filtrar(itens, desde, ate)] == [1]
    assert [p["id"] for p in pares.filtrar(itens, desde, ate, hwid=True, ip=False)] == [1, 2]
    assert [p["id"] for p in pares.filtrar(itens, desde, ate, hwid=False, ip=False)] == [1, 2, 3]


def test_linha_normalizada_nao_leva_audio_e_converte_horarios():
    linha = pares.normalizar(_par(7, "2026-09-22T23:50:01.000Z"))
    assert linha == {"id": 7, "steam_a": A, "steam_b": B, "similaridade": 0.231327, "mesmo_hwid": True, "mesmo_ip": True,
                     "criado_em": "2026-09-22T20:50:01", "atualizado_em": "2026-09-22T20:50:01",
                     "login_a": "2026-10-21T17:24:23", "login_b": "2026-10-20T07:00:00", "categorizado": False}
    assert "audio" not in str(linha) and "object_key" not in str(linha)


def test_pode_parar_quando_a_pagina_passa_do_comeco_ou_vem_curta():
    desde, _ = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T00:00")
    cheia_recente = [_par(i, "2026-09-18T05:00:00Z") for i in range(pares.POR_PAGINA)]
    cheia_antiga = [_par(i, "2026-09-17T05:00:00Z") for i in range(pares.POR_PAGINA)]
    assert not pares.pode_parar(cheia_recente, desde)
    assert pares.pode_parar(cheia_antiga, desde)
    assert pares.pode_parar(cheia_recente[:5], desde)


def _paginas(*grupos):
    pedidas = []

    def pedir(n):
        pedidas.append(n)
        return {"page": n, "limit": pares.POR_PAGINA, "total": 999, "suspects": grupos[n - 1] if n <= len(grupos) else []}
    return pedir, pedidas


def test_coletor_le_ate_passar_do_comeco_e_para(monkeypatch):
    monkeypatch.setattr(coletor, "PAUSA_ENTRE_PAGINAS", 0)
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T00:00")
    p1 = [_par(i, "2026-09-19T10:00:00Z") for i in range(pares.POR_PAGINA)]               # depois do intervalo
    p2 = [_par(1000 + i, "2026-09-18T12:00:00Z") for i in range(pares.POR_PAGINA)]        # dentro
    p3 = [_par(2000 + i, "2026-09-17T12:00:00Z") for i in range(pares.POR_PAGINA)]        # antes: para aqui
    p4 = [_par(3000, "2026-09-18T12:00:00Z")]
    pedir, pedidas = _paginas(p1, p2, p3, p4)
    estado = coletor.EstadoBusca()
    achados, cortou = coletor.coletar(pedir, desde, ate, estado)
    assert pedidas == [1, 2, 3] and not cortou
    assert len(achados) == pares.POR_PAGINA and estado.foto()["lidos"] == 3 * pares.POR_PAGINA


def test_coletor_respeita_o_limite_de_paginas_e_o_cancelar(monkeypatch):
    monkeypatch.setattr(coletor, "PAUSA_ENTRE_PAGINAS", 0)
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T00:00")
    cheia = [_par(i, "2026-09-18T12:00:00Z") for i in range(pares.POR_PAGINA)]
    pedir, pedidas = _paginas(*([cheia] * 10))
    _, cortou = coletor.coletar(pedir, desde, ate, coletor.EstadoBusca(), max_paginas=3)
    assert cortou and pedidas == [1, 2, 3]
    estado = coletor.EstadoBusca()
    estado.cancelar.set()
    with pytest.raises(coletor.BuscaCancelada):
        coletor.coletar(pedir, desde, ate, estado)


def test_resposta_em_formato_estranho_vira_erro_legivel():
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T00:00")
    with pytest.raises(RuntimeError, match="formato"):
        coletor.coletar(lambda n: {"erro": "x"}, desde, ate, coletor.EstadoBusca())


def test_so_reaproveita_o_pedido_da_propria_api_e_sem_cabecalhos_http2():
    assert coletor._e_da_api("https://ac-panel-api.gcsys.ws/api/smurfs?page=1")
    assert not coletor._e_da_api("https://ac-panel-api.gcsys.ws.evil.com/api/smurfs")
    assert not coletor._e_da_api("https://ac-panel-api.gcsys.ws/api/smurfs/1/categorize")
    h = coletor._cabecalhos_reaproveitaveis({":path": "/x", "host": "h", "authorization": "Bearer t", "accept": "*/*"})
    assert h == {"authorization": "Bearer t", "accept": "*/*"}
    assert coletor.url_da_pagina(3) == "https://ac-panel-api.gcsys.ws/api/smurfs?page=3&limit=200&categorized=no"


def test_coletor_nao_tem_acao_que_categoriza_ou_pune():
    import inspect
    fonte = inspect.getsource(coletor).lower()
    for proibido in ("is_smurf", "/categor", ".post(", ".put(", ".patch(", ".delete(", ".fill(", "select_option"):
        assert proibido not in fonte, proibido
    assert fonte.count(".click(") == 1 and 'name="pesquisar", exact=true' in fonte and "checar_partes([botao" in fonte     # o único clique é o "Pesquisar"
