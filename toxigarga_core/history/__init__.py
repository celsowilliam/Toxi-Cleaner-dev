"""Historico compartilhado: schema, armazenamento local cifrado, fila e envio ao Supabase."""
from . import conexao
from .equipe import AcessoNegado, ClienteEquipe, ErroEquipe, LimiteExcedido, gcid_valido, nome_valido
from .erros import ErroEnvio, ErroPermanente, ErroTemporario
from .leitura import LeitorHistorico, SemPermissaoLeitura
from .legado import converter_item_garga, ler_historico_garga
from .nuvem import EnvioEmSegundoPlano, EnviadorSupabase, ajustar_limites, transporte_urllib
from .registro import MODULOS_HISTORICO, Registro, agora_utc, novo_registro
from .store import FilaEnvio, HistoricoStore

__all__ = [
    "AcessoNegado", "ClienteEquipe", "conexao", "gcid_valido", "nome_valido", "ErroEquipe", "LimiteExcedido", "LeitorHistorico", "SemPermissaoLeitura",
    "EnvioEmSegundoPlano", "EnviadorSupabase", "ErroEnvio", "ErroPermanente", "ErroTemporario",
    "FilaEnvio", "HistoricoStore", "MODULOS_HISTORICO", "Registro", "agora_utc",
    "ajustar_limites", "converter_item_garga", "ler_historico_garga", "novo_registro",
    "transporte_urllib",
]
