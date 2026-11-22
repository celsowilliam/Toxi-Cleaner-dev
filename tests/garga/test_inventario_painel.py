"""Inventário antes do app único (Fase 0, tarefa 3): itens do Painel de Smurf que ainda não tinham teste.

Sem navegador real: tudo com páginas falsas. Itens já cobertos em outros arquivos:
- 16 (aviso "Player está BANIDO"; Admin GC manda): test_painel_smurf_agilidade.py::test_cartao_do_mouse_avisa_banimento_*
- 17 (Sim/Não só com linha e botão exatos): test_painel_smurf_agilidade.py::test_marca_clicando_*, test_na_duvida_nao_marca
- 21 (travas de punição): test_painel_smurf_punicao.py (token, expira, duplo clique, 30 min, reconferir, 5 min, 501)
- 40 (sessão do servidor): test_painel_smurf_servidor.py (127.0.0.1, chave única, Host 421, Origin, 64 KB, sem CORS)
"""
import re
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from modulos.garga.painel_smurf import coletor, leitor_par
from toxigarga_core.seguranca.trava_acoes import AcaoProibida

A = "76561198000000001"
RAIZ = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ fakes
class Botao:
    def __init__(self, texto="Pesquisar"):
        self.texto, self.cliques = texto, 0

    def inner_text(self, timeout=None):
        return self.texto

    def get_attribute(self, nome):
        return None

    def click(self):
        self.cliques += 1


class PaginaPesquisar:
    """Página do painel do EMAC: o clique em "Pesquisar" faz a própria página pedir /api/smurfs com a sessão."""

    def __init__(self, botao=None, status=200, metodo="GET"):
        self.botao = botao or Botao()
        self.pedido_nome = None
        cabecalhos = {":path": "/api/smurfs?page=1", "host": "ac-panel-api.gcsys.ws", "content-length": "0",
                      "authorization": "Bearer sessao-falsa", "accept": "application/json"}
        self.resposta = SimpleNamespace(
            url="https://ac-panel-api.gcsys.ws/api/smurfs?page=1", status=status,
            request=SimpleNamespace(method=metodo, all_headers=lambda: dict(cabecalhos)))
        self.filtro_aceitou = None

    def get_by_role(self, papel, name=None, exact=False):
        assert papel == "button"
        self.pedido_nome = (name, exact)
        return self.botao

    @contextmanager
    def expect_response(self, filtro, timeout=None):
        info = SimpleNamespace(value=None)
        yield info
        self.filtro_aceitou = filtro(self.resposta)
        info.value = self.resposta


# ------------------------------------------------------------------ item 14
def test_pesquisar_devolve_so_os_cabecalhos_reaproveitaveis_da_sessao():
    """Inventário item 14 - origem: a API do EMAC recusa a busca sem a sessão que a própria página monta no clique em
    "Pesquisar". Sem `capturar_cabecalhos` clicando no botão exato e devolvendo o `authorization` (sem os do HTTP/2 e
    o host), as páginas 2 em diante voltariam 401 ou o robô clicaria em outro botão."""
    pagina = PaginaPesquisar()
    h = coletor.capturar_cabecalhos(pagina)
    assert pagina.pedido_nome == ("Pesquisar", True) and pagina.botao.cliques == 1
    assert pagina.filtro_aceitou is True
    assert h == {"authorization": "Bearer sessao-falsa", "accept": "application/json"}


def test_pesquisar_com_sessao_caida_ou_botao_perigoso_nao_segue():
    """Inventário item 14 - origem: se a sessão caiu, a resposta do "Pesquisar" vem 401/403 e a busca tem de virar
    erro de login (sem isso seguia com cabeçalhos inúteis); e a trava de ações barra um botão que pareça desfazer,
    antes do clique."""
    with pytest.raises(PermissionError, match="login"):
        coletor.capturar_cabecalhos(PaginaPesquisar(status=401))
    perigoso = Botao("Remover última punição")
    with pytest.raises(AcaoProibida):
        coletor.capturar_cabecalhos(PaginaPesquisar(botao=perigoso))
    assert perigoso.cliques == 0
    pagina = PaginaPesquisar(metodo="POST")             # só o GET da lista serve; um POST da página não
    coletor.capturar_cabecalhos(pagina)
    assert pagina.filtro_aceitou is False


def test_cada_pagina_da_lista_usa_os_cabecalhos_capturados_e_401_vira_login(monkeypatch):
    """Inventário item 14 - origem: o coletor repete o pedido da página para as próximas páginas. Sem mandar os
    cabeçalhos capturados em CADA pedido, a API recusa; um 401 no meio tem de parar como login, não como lista vazia."""
    monkeypatch.setattr(coletor, "garantir_login_emac", lambda *a, **k: None)
    monkeypatch.setattr(coletor, "capturar_cabecalhos", lambda pagina: {"authorization": "Bearer x"})
    monkeypatch.setattr(coletor, "PAUSA_ENTRE_PAGINAS", 0)
    enviados = []

    def get(url, headers=None, timeout=None):
        enviados.append(dict(headers or {}))
        return SimpleNamespace(status=401, ok=False, json=lambda: {})

    pagina = SimpleNamespace(wait_for_selector=lambda *a, **k: None)
    aberto = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(get=get)), pagina=lambda: pagina,
                             login_ok=False)
    from modulos.garga.painel_smurf import pares
    desde, ate = pares.ler_intervalo("2026-09-18T00:00", "2026-09-19T00:00")
    c = coletor.ColetorPares(desde, ate, coletor.EstadoBusca())
    with pytest.raises(PermissionError, match="login"):
        c._no_navegador(None, aberto)
    assert enviados == [{"authorization": "Bearer x"}]


# ------------------------------------------------------------------ item 15
def test_caiu_no_login_so_quando_algum_bloco_caiu_no_login():
    """Inventário item 15 - origem: o EMAC pode cair na tela de login no meio da leitura. `caiu_no_login` olha os
    VALORES de `erros` (as chaves são os blocos); olhando as chaves, como no primeiro rascunho, nunca detectava."""
    assert leitor_par.caiu_no_login({"erros": {"admin": "login"}}) is True
    assert leitor_par.caiu_no_login({"erros": {"login": "timeout"}}) is False
    assert leitor_par.caiu_no_login({"erros": {}}) is False
    assert leitor_par.caiu_no_login(None) is False


def test_ficha_caida_no_login_nao_vai_para_o_cache_no_caminho_principal():
    """Inventário item 15 - origem (bug achado na Fase 0 e corrigido): com a ficha caída no login no cache, clicar de novo no par mostrava a ficha vazia
    por 5 min, sem reler (e um "não banido" vazio pesa na punição). Falha sem a proteção em `ler_par`."""
    leitor_par.limpar_cache()
    try:
        ficha = {"emac": None, "perfil_publico": None, "admin": None, "erros": {"emac": "login"}}
        estado = leitor_par.EstadoPar(1, [A])
        leitor_par.ler_par(lambda: "pagina", lambda p, s: ficha, 1, [A], estado)
        with leitor_par._trava_cache:
            assert leitor_par._do_cache(A) is None
        assert estado.foto()["contas"]["A"]["falhas"] == ["emac"]       # a tela continua vendo o erro
        boa = {"emac": {"nick": "n", "gc_id": "1"}, "perfil_publico": {}, "admin": {"banido": False}, "erros": {}}
        leitor_par.ler_par(lambda: "pagina", lambda p, s: boa, 1, [A], leitor_par.EstadoPar(1, [A]))
        with leitor_par._trava_cache:
            assert leitor_par._do_cache(A) is not None                    # ficha boa continua no cache
    finally:
        leitor_par.limpar_cache()


# ------------------------------------------------------------------ item 40 (parte do front)
def test_front_so_guarda_sessao_e_filtros_no_localstorage():
    """Inventário item 40 - origem: dado de conta (Steam, nick, ficha) nunca fica no navegador. O servidor já tem
    teste; este cobre o front: localStorage só em api.js (a sessão) e guardado.js (datas, filtros e aba). Falharia se
    alguém passasse a guardar contas/pares no localStorage."""
    src = RAIZ / "web" / "painel-smurf" / "src"
    usam = sorted(p.name for p in src.rglob("*.js*") if "exemplos" not in p.parts
                  and re.search(r"localStorage\.(setItem|getItem)", p.read_text(encoding="utf-8")))
    assert usam == ["api.js", "guardado.js"]
    guardado = (src / "guardado.js").read_text(encoding="utf-8")
    objeto = re.search(r"const o = \{([^}]*)\}", guardado).group(1)
    campos = set(re.findall(r"(\w+):", objeto)) | set(re.findall(r"o\.(\w+) = ", guardado))
    assert campos == {"hwid", "ip", "desde", "ate"} or campos == {"hwid", "ip", "aba", "desde", "ate"}
    assert not re.search(r"steam|nick|conta|pares", objeto, re.I)
