"""Historico compartilhado: schema, armazenamento local cifrado e fila de envio."""
from .legado import converter_item_garga, ler_historico_garga
from .registro import MODULOS_HISTORICO, Registro, agora_utc, novo_registro
from .store import FilaEnvio, HistoricoStore

__all__ = [
    "FilaEnvio", "HistoricoStore", "MODULOS_HISTORICO", "Registro", "agora_utc",
    "converter_item_garga", "ler_historico_garga", "novo_registro",
]
