"""Ponte entre o Garga Intel e o núcleo compartilhado (toxigarga_core).

Se o pacote não estiver instalado, o Garga continua funcionando com os
mesmos valores (a configuração cai num leitor mínimo só com os padrões).
Nenhum segredo passa por aqui: SUPABASE_URL/SUPABASE_KEY seguem no .env.
"""
import logging

log = logging.getLogger("garga.nucleo")

# Valores que antes eram constantes em core.py (inalterados).
PADROES_GARGA = {
    "sheet_id": "1oGDXC-1kdDoBtykb8sooyIvaw061vXwonxlVVNedLFk",
    "aba_contagem": "contagem de banidos",
    "tabela_stats": "ban_stats",
}

# Nomes legados de ambiente aceitos na camada de variáveis (valores não são lidos aqui).
ALIASES_AMBIENTE = {
    ("garga", "supabase_url"): "SUPABASE_URL",
    ("garga", "supabase_key"): "SUPABASE_KEY",
}


class _ConfigMinima:
    """Substituto sem o núcleo: só os padrões."""

    def __init__(self, padroes):
        self._padroes = padroes

    def get(self, modulo, chave, padrao=None):
        return self._padroes.get(modulo, {}).get(chave, padrao)


def criar_config(app_dir):
    """Config do Garga: padrões < variáveis TOXIGARGA_GARGA__* (pasta de dados atual mantida)."""
    padroes = {"garga": dict(PADROES_GARGA)}
    try:
        from toxigarga_core.config import Config
    except ImportError:
        log.info("toxigarga_core não instalado; usando configuração mínima.")
        return _ConfigMinima(padroes)
    return Config(defaults=padroes, aliases=ALIASES_AMBIENTE,
                  pasta_dados=app_dir, pastas_modulo={"garga": app_dir})


def para_evento(tupla):
    """Tupla da fila atual -> Evento do contrato (ou None). Só para consumo opcional."""
    try:
        from toxigarga_core.events import garga_para_evento
    except ImportError:
        return None
    return garga_para_evento(tupla)
