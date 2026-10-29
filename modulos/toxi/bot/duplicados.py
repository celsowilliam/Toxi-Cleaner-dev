"""Regras de report DUPLICADO (puras, sem Selenium, testáveis).

Regra de negócio: se há 2+ reports do mesmo conteúdo (mesma prova contra o mesmo jogador na
mesma partida), o de MENOR número é o original e segue as regras normais; só os de número MAIOR
viram duplicado (inválido). Como a relação "é duplicado de" sempre aponta para um número menor,
nunca há ciclo A->B->A e nunca todos do grupo ficam duplicados.

- Memória da rodada: chave = reportado + partida + prova normalizada (SEM o reportante). É
  limpa no início de cada rodada (`MemoriaDuplicados.limpar`).
- Citação no texto da página ("duplicado ... #NNNN" / "original ... #NNNN"): só vale com '#',
  fora do corpo da descrição do jogador e da prova, e só se o número citado for MENOR.
- Links '/analisar/<id>' da página deixaram de ser usados: qualquer link para outro report
  (menu, navegação) virava duplicado, sem ordem. Se o site tiver um bloco de "relacionados",
  ele pode ser reintroduzido aqui com a mesma regra de ordem.
"""
import re
from typing import Optional, Tuple

RE_CITACAO = re.compile(r"\b(?:duplicad[oa]s?|original)\b[^\d\n]{0,40}#(\d{5,8})(?!\d)", re.IGNORECASE)
RE_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def _num(valor) -> Optional[int]:
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def normalizar_prova(texto) -> str:
    """Prova comparável: URLs em minúsculas, sem pontuação/barra final, ordenadas e sem repetição;
    sem URL, o texto com espaços normalizados."""
    texto = (texto or "").strip().lower()
    urls = sorted({u.rstrip(".,;)]}'\"").rstrip("/") for u in RE_URL.findall(texto)})
    return " ".join(urls) if urls else re.sub(r"\s+", " ", texto)


class MemoriaDuplicados:
    def __init__(self) -> None:
        self._originais = {}  # chave -> menor número visto

    def limpar(self) -> None:
        self._originais.clear()

    @staticmethod
    def chave(id_reportado, id_partida, texto_provas) -> Optional[str]:
        prova = normalizar_prova(texto_provas)
        if not id_reportado or not id_partida or not prova:
            return None  # sem os três não dá para afirmar que é o mesmo conteúdo
        return f"{id_reportado}|{id_partida}|{prova}"

    def checar(self, id_reportado, id_partida, texto_provas, report_id) -> Tuple[bool, str, Optional[int]]:
        """(eh_duplicado, motivo, id_original). Registra o report na memória."""
        chave = self.chave(id_reportado, id_partida, texto_provas)
        atual = _num(report_id)
        if chave is None or atual is None:
            return False, "", None
        original = self._originais.get(chave)
        if original is None or atual < original:
            self._originais[chave] = atual  # o menor número é o original
            return False, "", None
        if atual == original:
            return False, "", None
        return True, f"Duplicado do report #{original} (mesmo jogador, partida e prova)", original


def id_citado_no_texto(corpo_pagina, texto_descricao="", texto_provas="") -> Optional[int]:
    """Número citado como original no texto da página, ignorando o que o jogador escreveu
    (descrição) e as provas. None se não houver citação válida."""
    corpo = corpo_pagina or ""
    for trecho in (texto_descricao, texto_provas):
        if trecho and len(trecho.strip()) >= 3:
            corpo = corpo.replace(trecho, " ")
    achado = RE_CITACAO.search(corpo)
    return _num(achado.group(1)) if achado else None


def avaliar_duplicado(memoria: MemoriaDuplicados, *, report_id, id_reportado, id_partida,
                      texto_provas, corpo_pagina, texto_descricao="") -> Tuple[bool, str, Optional[int]]:
    """Memória da rodada primeiro; depois citação no texto. Sempre com a regra de ordem."""
    eh, motivo, original = memoria.checar(id_reportado, id_partida, texto_provas, report_id)
    if eh:
        return eh, motivo, original
    atual = _num(report_id)
    citado = id_citado_no_texto(corpo_pagina, texto_descricao, texto_provas)
    if citado is not None and atual is not None and citado < atual:
        return True, f"Duplicado do report #{citado} (citado no texto da página)", citado
    return False, "", None


def ordenar_crescente(ids):
    """Números de report em ordem crescente (o original é sempre processado antes dos duplicados).
    Valores não numéricos vão para o fim, mantendo a ordem relativa."""
    def chave(valor):
        n = _num(valor)
        return (0, n) if n is not None else (1, 0)
    return sorted(ids, key=chave)
