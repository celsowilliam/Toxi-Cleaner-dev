"""Prova só com demo ou link da GC não é prova: Inválido (Celso, 10/12). Com um link de evidência de verdade, segue válido."""
from modulos.toxi.bot import evidence

DEMO = "https://demos.gamersclub.com.br/2026-12-08__0241__1__28439505__de_dust2__team-a__vs__team-b.dem?_gl=1*abc"
PARTIDA = "https://beta.gamersclub.com.br/lobby/partida/123456"


def _status(texto):
    return evidence.classificar_links(texto, (), ())["status"]


def test_so_demo_ou_so_link_da_gc_e_invalido():
    assert _status(DEMO) == "invalido"
    assert _status("demo " + DEMO) == "invalido"
    assert _status(PARTIDA) == "invalido"
    assert _status(DEMO + " " + PARTIDA) == "invalido"


def test_com_link_de_evidencia_de_verdade_continua_valido():
    assert _status(DEMO + " https://youtu.be/abc123") == "valido"


def test_site_desconhecido_continua_em_revisao():
    assert _status("https://exemplo-desconhecido.net/video") == "ambiguo"
