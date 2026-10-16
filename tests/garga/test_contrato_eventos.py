"""Garante que toda tupla usada pela fila do Garga tem equivalente no contrato do núcleo
e que a conversão ida-e-volta é idêntica. Não importa Flet nem abre GUI (lê o código-fonte)."""
import os
import re

import pytest

pytest.importorskip("toxigarga_core")
from toxigarga_core.events import evento_para_garga, garga_para_evento  # noqa: E402

SRC = os.path.join(os.path.dirname(__file__), "..", "..", "modulos", "garga")


def _ler(nome):
    with open(os.path.join(SRC, nome), encoding="utf-8") as f:
        return f.read()


def _nomes_emitidos():
    achados = set()
    for arq in ("core.py", "main.py"):
        achados |= set(re.findall(r'fila\.put(?:_nowait)?\(\(\s*"([a-z_]+)"', _ler(arq)))
    return achados


def _nomes_tratados():
    bloco = _ler("main.py").split("self._handlers = {", 1)[1].split("}", 1)[0]
    return set(re.findall(r'"([a-z_]+)"\s*:', bloco))


def test_ha_eventos_emitidos_e_tratados():
    assert len(_nomes_emitidos()) >= 15 and len(_nomes_tratados()) >= 15


def test_todo_evento_emitido_tem_equivalente_no_contrato():
    sem = [n for n in _nomes_emitidos() | _nomes_tratados() if garga_para_evento((n,)) is None]
    assert sem == []


def test_todo_evento_tratado_e_emitido_ou_vice_versa():
    # eventos "fim"/"erro" etc. devem aparecer nos dois lados; diferenças ficam explícitas aqui
    assert _nomes_emitidos() - _nomes_tratados() == set()


@pytest.mark.parametrize("nome", sorted(_nomes_emitidos() | _nomes_tratados()))
def test_ida_e_volta_preserva_o_nome(nome):
    assert evento_para_garga(garga_para_evento((nome,)))[0] == nome
