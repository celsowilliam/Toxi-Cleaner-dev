"""Adaptador do Devolver RP: o único arquivo do app que importa o motor antigo (`rp_worker`). Quem usa é
`secoes/devolver_rp`, que só envia pela rota `agir`, com token de uso único, e com a chave deste PC no app."""
import logging

from app_unico.contrato import ErroDeRota
from modulos.toxi.bot import rp  # noqa: F401  (validações, motivos e tipos)

log = logging.getLogger("app_unico.devolver_rp")


def criar_motor(eventos, limite):
    try:
        from modulos.toxi.bot import historico_nuvem
        from modulos.toxi.rp_worker import RPWorker
        from modulos.toxi.toxi_flet import carregar_config, carregar_preferencias_usuario
        from app_unico.secoes.config_garga import api as config_garga
        navegador = str(carregar_preferencias_usuario().get("navegador", "edge"))
        admin = str(config_garga.ler({}).get("admin_id", ""))
        # bloqueio: a trava é a do programa antigo; aqui quem confere o dono é a rota
        return RPWorker(carregar_config(), eventos, navegador=lambda: navegador, headless=lambda: True, limite=limite,
                        registrar=historico_nuvem.registrar, admin=lambda: admin, bloqueio=lambda: None)
    except Exception as e:
        log.warning("motor indisponível (%s)", type(e).__name__)
        raise ErroDeRota(503, "motor_indisponivel") from None
