"""Proteção do layout: filho com `expand` numa Row com wrap=True vira um retângulo cinza do Flutter e esconde os botões."""
import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _tem_true(no, nome):
    return any(k.arg == nome and isinstance(k.value, ast.Constant) and k.value.value for k in no.keywords)


def _eh_row(no):
    return isinstance(no, ast.Call) and getattr(no.func, "attr", getattr(no.func, "id", "")) == "Row"


def _achar_problemas(codigo):
    achados = []
    for no in ast.walk(ast.parse(codigo)):
        if _eh_row(no) and _tem_true(no, "wrap") and no.args and isinstance(no.args[0], ast.List):
            achados += [f.lineno for f in no.args[0].elts if isinstance(f, ast.Call) and _tem_true(f, "expand")]
    return achados


def test_o_verificador_acha_o_caso_do_retangulo_cinza():
    assert _achar_problemas("ft.Row([a, ft.Container(expand=True), b], wrap=True)") == [1]
    assert _achar_problemas("ft.Row([a, ft.Container(expand=True), b])") == []
    assert _achar_problemas("ft.Row([a, b], wrap=True)") == []


def test_nenhuma_tela_tem_expand_dentro_de_row_com_wrap():
    problemas = []
    for pasta in ("app", "modulos"):
        for arquivo in (RAIZ / pasta).rglob("*.py"):
            linhas = _achar_problemas(arquivo.read_text(encoding="utf-8"))
            problemas += [f"{arquivo.relative_to(RAIZ)}:{n}" for n in linhas]
    assert problemas == []
