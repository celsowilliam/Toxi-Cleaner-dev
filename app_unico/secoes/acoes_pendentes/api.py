"""Ações que ficaram "incertas" e esperam o staff (M1). SÓ LEITURA: número do report, letras, tipo e hora; nunca conta,
Steam ou nick. Não cria nem muda o registro. Resolver é por `/api/acao/preparar` e `confirmar` com `tipo: "registro.resolver"`."""
import logging
import time

from app_unico.contrato import ErroDeRota
from toxigarga_core.acoes.registro import RegistroIndisponivel, pendencias

log = logging.getLogger("app_unico.acoes_pendentes")


def lista(params: dict) -> dict:
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    try:
        achadas = pendencias()
    except RegistroIndisponivel as e:
        log.warning("registro ilegível (%s)", type(e).__name__)
        raise ErroDeRota(503, "registro_indisponivel") from None
    return {"pendentes": [{
        "id": x["id"], "tipo": x["tipo"], "numero": x["report"] if x["report"].isdigit() else "",
        "letras": x["letras"], "desde": time.strftime("%d/%m %H:%M", time.localtime(x["desde"])),
    } for x in achadas]}


ROTAS_LER = {"lista": lista}
ROTAS_AGIR = {}
