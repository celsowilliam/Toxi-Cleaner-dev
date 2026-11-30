"""Antes de gravar: o report ainda está pendente no site? (trava entre PCs, ponto único dos dois apps)

Regra do Celso (29/11), da página Toxicidade > Analise: só o report resolvido tem o bloco "Resultado do Report".
Pendente = página carregada (cabeçalho com o ID certo e o select "Resultado da analise") E sem esse título. O formulário
de baixo existe nos dois casos; "Notificar report inválido" não preenche nada.

Na dúvida, parar: sem o cabeçalho "ANALISANDO REPORT ID: n" deste report, sem o formulário (página pela metade), com o
título do bloco (mesmo sem valor) ou erro de leitura contam como "não pode gravar". Quem lê a página levanta erro se o
select não estiver nela. Só duas leituras seguidas "pendente"
liberam, porque o bloco pode aparecer depois do resto. Nada aqui clica, navega ou registra texto da página.
"""
from __future__ import annotations

import re
import time
import unicodedata
from typing import Callable

PENDENTE, RESOLVIDO, DUVIDA = "pendente", "resolvido", "duvida"

MENSAGENS = {
    RESOLVIDO: "Este report já foi resolvido no site. Nada mais foi gravado.",
    DUVIDA: "Não consegui confirmar no site que o report está pendente. Nada mais foi gravado.",
}

LEITURAS_MAX = 8
PAUSA_SEG = 1.0

_CABECALHO = re.compile(r"analisando\s+report(?:\s+id)?\s*:?\s*#?\s*(\d+)")
_VALOR = re.compile(r"^resultado\s*:(.*)$")
_ROTULOS = ("comentario", "resultado da analise", "resultado do report", "resultado:", "salvar")


class NaoPendente(RuntimeError):
    """Não pode gravar. `motivo` é RESOLVIDO ou DUVIDA; a mensagem é a que o staff lê (sem dado da página)."""

    def __init__(self, motivo: str):
        super().__init__(MENSAGENS[motivo])
        self.motivo = motivo


def _linhas(texto: str) -> list:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return [limpa for limpa in (" ".join(l.split()) for l in sem_acento.lower().splitlines()) if limpa]


def situacao(texto, report) -> str:
    """PENDENTE, RESOLVIDO ou DUVIDA, a partir do texto visível da página (com as quebras de linha)."""
    numero = str(report or "").strip()
    if not isinstance(texto, str) or not re.fullmatch(r"[0-9]{1,12}", numero):
        return DUVIDA
    linhas = _linhas(texto)
    if set(_CABECALHO.findall(" ".join(linhas))) != {numero}:
        return DUVIDA
    for i, linha in enumerate(linhas):
        achado = _VALOR.match(linha)
        if not achado:
            continue
        valor = achado.group(1).strip()
        if not valor and i + 1 < len(linhas):
            valor = linhas[i + 1]
        if valor and not valor.startswith(_ROTULOS):
            return RESOLVIDO
    if not any(l.startswith("resultado da analise") for l in linhas):
        return DUVIDA
    if any("resultado do report" in l for l in linhas):
        return DUVIDA
    return PENDENTE


def exigir_pendente(ler_texto: Callable[[], str], report, esperar: Callable[[float], object] = time.sleep,
                    leituras: int = LEITURAS_MAX) -> None:
    """Volta só com duas leituras seguidas PENDENTE; senão levanta `NaoPendente`. `ler_texto` lê a página AGORA (quem
    chama já a abriu ou recarregou)."""
    seguidas = 0
    for n in range(leituras):
        if n:
            esperar(PAUSA_SEG)
        try:
            estado = situacao(ler_texto(), report)
        except Exception:
            estado = DUVIDA
        if estado == RESOLVIDO:
            raise NaoPendente(RESOLVIDO)
        seguidas = seguidas + 1 if estado == PENDENTE else 0
        if seguidas == 2:
            return
    raise NaoPendente(DUVIDA)
