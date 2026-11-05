"""Revisão das limpezas passadas: leitura do resultado na GC e comparação com o que o robô registrou (sem navegador)."""
import re
from pathlib import Path

import pytest

from tools import revisar_limpezas as rv

PAGINA_COM_RESULTADO = (
    "ANALISANDO REPORT ID: 186184\nProvas\nx\nResultado do Report:\nComentários da Staff:\nResultado:\nInsuficiente\n"
    "Comentário:\nBot - Celso - Duplicado\nResultado da analise:\nInválido\nInsuficiente\nSalvar"
)
PAGINA_PENDENTE = "ANALISANDO REPORT ID: 186196\nProvas\nx\nResultado da analise:\nInválido\nInsuficiente\nSalvar"


def reg(categoria, numero="186184", pagina=None):
    return {"id": numero, "categoria": categoria, "corpo": f"analisando report id: {pagina or numero}", "pagina_errada": bool(pagina)}


def test_le_o_resultado_gravado():
    assert rv.ler_resultado(PAGINA_COM_RESULTADO) == ("Insuficiente", "Bot - Celso - Duplicado")


def test_pagina_pendente_nao_tem_resultado():
    assert rv.ler_resultado(PAGINA_PENDENTE) == ("", "")


def test_agrupar_acha_a_pagina_lida_no_lugar_de_outra():
    por_id, atingidos = rv.agrupar([
        {"id": "186184", "categoria": "Válido", "corpo": "analisando report id: 186184"},
        {"id": "186196", "categoria": "Duplicado", "corpo": "analisando report id: 186184"},
    ])
    assert atingidos == {"186184"}
    assert por_id["186196"][0]["pagina_errada"] and not por_id["186184"][0]["pagina_errada"]


@pytest.mark.parametrize("registros, resultado, comentario, atingido, esperado", [
    ([reg("Válido")], "Insuficiente", "Bot - Celso - Duplicado", True, rv.MARCADO_SEM_MOTIVO),      # caso 186184
    ([reg("Duplicado", "186196", "186184")], "", "", False, rv.NUNCA_LIDO),                          # caso 186196
    ([reg("Válido")], "Inválido", "Staff revisou", True, rv.CORRIGIDO_STAFF),
    ([reg("Válido")], "", "", False, ""),
    ([reg("Revisão manual")], "", "", False, ""),
    ([reg("Link inválido")], "Inválido", "Bot - Celso - Link inválido", False, ""),
    ([reg("Link inválido")], "Inválido", "Bot - Celso", False, ""),
    ([reg("Duplicado")], "Insuficiente", "Bot - Celso - Duplicado", False, ""),
    ([reg("Link inválido")], "", "", False, rv.PENDENTE),
    ([reg("Link inválido")], "Insuficiente", "Bot - Celso - Duplicado", True, rv.COMENTARIO_DIFERENTE),
    ([reg("Hack")], "Banido", "Fulano puniu", False, ""),
    ([reg("Válido")], "cartão 1", "p", True, rv.CORRIGIDO_STAFF),                 # 186184 depois da revisão
    ([reg("Válido")], "cartão 1", "c", False, ""),                                # Celso pela Análise
    ([reg("Duplicado", "186198", "186184")], "inválido", "bot - p", False, rv.CORRIGIDO_STAFF),
    ([reg("Duplicado")], "inválido", "c - duplicado", False, ""),                 # formato antigo
    ([reg("Válido")], "inválido", "c - duplicado", True, rv.MARCADO_SEM_MOTIVO),
    ([reg("Erro de leitura"), reg("Link inválido")], "Inválido", "Bot - Celso - Link inválido", False, ""),
])
def test_classificacao(registros, resultado, comentario, atingido, esperado):
    assert rv.classificar(registros, resultado, comentario, atingido) == esperado


def test_a_ferramenta_nao_clica_nem_digita():
    fonte = Path(rv.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\.click\(|send_keys|marcar_como_invalido|execute_script|\.submit\(", fonte)
