"""Trava de ações destrutivas na automação de contas reais.

Antes de qualquer clique do robô num elemento, ``checar_elemento`` confere texto, valor, título,
id, classes, href e ``onclick``: se parecer "Remover/Excluir/Apagar/Desfazer última punição" (ou
equivalente), levanta ``AcaoProibida`` e o clique NÃO acontece. A lista é de bloqueio: o que ela
não reconhece segue o fluxo normal, por isso os cliques devem continuar mirando seletores específicos.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional

_ATRIBUTOS = ("value", "title", "id", "class", "href", "onclick", "data-action", "aria-label", "name")

_PROIBIDO = re.compile(
    r"(?:remov\w*|exclu\w*|apag\w*|delet\w*|desfaz\w*|revog\w*|cancel\w*|undo)"
    r"[\s_\-]*(?:a[\s_\-]*|da[\s_\-]*|de[\s_\-]*)?"
    r"(?:ultim\w*[\s_\-]*(?:a[\s_\-]*)?)?punic\w*"
    r"|(?:remov\w*|exclu\w*|delet\w*)[\s_\-]*ultim\w*"
    r"|remove[\s_\-]*last[\s_\-]*(?:punish|ban|penalt)\w*",
    re.IGNORECASE,
)


class AcaoProibida(RuntimeError):
    """O robô tentou acionar um controle destrutivo (ex.: Remover Última Punição)."""


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in base if not unicodedata.combining(c))


def texto_proibido(*partes: Optional[str]) -> bool:
    return any(_PROIBIDO.search(_normalizar(p)) for p in partes if p)


def checar_partes(partes: Iterable[Optional[str]]) -> None:
    if texto_proibido(*partes):
        raise AcaoProibida("clique bloqueado: o controle parece remover/desfazer punição")


def checar_elemento(elemento) -> None:
    """Aceita um WebElement do Selenium (ou qualquer objeto com ``text`` e ``get_attribute``)."""
    partes = [getattr(elemento, "text", "")]
    getter = getattr(elemento, "get_attribute", None)
    if getter:
        for nome in _ATRIBUTOS:
            try:
                partes.append(getter(nome))
            except Exception:
                partes.append(None)
    checar_partes(partes)


def checar_href_permitido(href: str, permitidos: Iterable[str]) -> None:
    """Para cliques por seletor (Playwright): só hrefs de uma lista fechada."""
    if href not in set(permitidos):
        raise AcaoProibida(f"navegação fora da lista permitida: {href[:40]}")
    checar_partes([href])
