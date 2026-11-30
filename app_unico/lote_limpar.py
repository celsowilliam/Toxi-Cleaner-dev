"""Lote do Limpar Toxi (B4) e Quantidade máxima (F2). PURO: não chama rota, não age, não lê site.

- `validar_quantidade`: F2. Ausente/vazio = todos (None). Inteiro 1..1000. Qualquer outra coisa = 400 `quantidade_invalida`
  (nunca vira "todos" em silêncio).
- `rodar_lote`: B4. Um report por vez, na ordem da fila. Cada report é resolvido por `resolver(caso)`, que devolve um dict
  `{"ok": bool, "duvida": bool, "motivo": str}`. Para no PRIMEIRO report que não dá ok, que tem dúvida ou que levanta
  exceção. Os seguintes não são chamados. O lote nunca reaproveita a resposta de um report em outro.

Quem liga isto à GC (preparar/confirmar de `toxi.punir`, leitura ao vivo) é o caminho do Garga; até lá, nada chama isto.
"""
from typing import Callable, Iterable, Optional

from app_unico.contrato import ErroDeRota

QUANTIDADE_MAXIMA = 1000


def validar_quantidade(valor) -> Optional[int]:
    """None = todos. Bool, texto, decimal, zero ou acima de 1000 = 400."""
    if valor is None or valor == "":
        return None
    if type(valor) is not int or not 1 <= valor <= QUANTIDADE_MAXIMA:
        raise ErroDeRota(400, "quantidade_invalida")
    return valor


def rodar_lote(casos: Iterable[str], quantidade: Optional[int], resolver: Callable[[str], dict]) -> dict:
    """Resolve os casos em ordem, parando no primeiro erro ou dúvida. Devolve o que foi feito e onde parou."""
    fila = list(casos)
    if quantidade is not None:
        fila = fila[:quantidade]
    feitos = []
    for caso in fila:
        try:
            r = resolver(caso)
        except Exception as erro:                       # qualquer falha vira parada; só o tipo é guardado
            return {"feitos": feitos, "parou_em": caso, "motivo": f"erro:{type(erro).__name__}"}
        if not isinstance(r, dict) or r.get("duvida") or not r.get("ok"):
            motivo = r.get("motivo", "sem_resposta") if isinstance(r, dict) else "sem_resposta"
            return {"feitos": feitos, "parou_em": caso, "motivo": "duvida" if isinstance(r, dict) and r.get("duvida") else motivo}
        feitos.append(caso)
    return {"feitos": feitos, "parou_em": None, "motivo": None}
