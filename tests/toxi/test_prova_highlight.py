import json
from pathlib import Path

from modulos.toxi.bot import evidence

CONFIG = json.loads((Path(__file__).resolve().parents[2] / "config.json").read_text(encoding="utf-8"))


def _classificar(texto):
    return evidence.classificar_provas(texto, CONFIG["whitelist_dominios"], CONFIG["blacklist_padroes"])


def test_highlight_da_gc_nao_e_prova():
    r = _classificar("https://gamersclub.com.br/highlight/54914707")
    assert r["status"] == "invalido"


def test_highlight_com_prova_de_verdade_continua_valido():
    r = _classificar("https://gamersclub.com.br/highlight/54914707 https://youtu.be/abc")
    assert r["status"] == "valido"
