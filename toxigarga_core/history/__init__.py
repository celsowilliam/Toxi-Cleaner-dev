"""Historico compartilhado: schema, armazenamento local cifrado, fila e envio ao Supabase."""
from .equipe import AcessoNegado, ClienteEquipe, ErroEquipe, LimiteExcedido
from .erros import ErroEnvio, ErroPermanente, ErroTemporario
from .legado import converter_item_garga, ler_historico_garga
from .nuvem import EnvioEmSegundoPlano, EnviadorSupabase, ajustar_limites, transporte_urllib
from .registro import MODULOS_HISTORICO, Registro, agora_utc, novo_registro
from .store import FilaEnvio, HistoricoStore

__all__ = [
    "AcessoNegado", "ClienteEquipe", "ErroEquipe", "LimiteExcedido",
    "EnvioEmSegundoPlano", "EnviadorSupabase", "ErroEnvio", "ErroPermanente", "ErroTemporario",
    "FilaEnvio", "HistoricoStore", "MODULOS_HISTORICO", "Registro", "agora_utc",
    "ajustar_limites", "converter_item_garga", "ler_historico_garga", "novo_registro",
    "transporte_urllib",
]
