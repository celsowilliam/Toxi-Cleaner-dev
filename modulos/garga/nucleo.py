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


# ==========================================
# HISTÓRICO NA NUVEM (fila local cifrada + envio em segundo plano)
# ==========================================
# Só INSERT na tabela public.historico, com a chave publicável do .env
# (SUPABASE_URL/SUPABASE_KEY lidas do ambiente em tempo de execução; nunca logadas).
# Sem o pacote, sem URL/chave ou offline: o app segue igual e os registros ficam na fila local.
import os
import threading

_hist_lock = threading.Lock()
_hist = None          # (store, bg) quando ativo
_hist_tentado = False

ARQUIVO_FILA_HISTORICO = "garga_historico_nuvem.dat"


def iniciar_historico():
    """Prepara a fila local e, se houver credenciais, a thread de envio. Idempotente; nunca levanta."""
    global _hist, _hist_tentado
    with _hist_lock:
        if _hist_tentado:
            return _hist
        _hist_tentado = True
        try:
            from . import core  # tardio: core importa este módulo
            from dotenv import load_dotenv
            from toxigarga_core.cofre import Cofre, caminho_chave_garga
            from toxigarga_core.history import EnvioEmSegundoPlano, FilaEnvio, HistoricoStore, conexao

            load_dotenv(dotenv_path=core.ENV_PATH)
            cofre = Cofre.abrir_ou_criar(caminho_chave_garga(core.APP_DIR), proteger=False)
            store = HistoricoStore(os.path.join(core.APP_DIR, ARQUIVO_FILA_HISTORICO), cofre)
            bg = None
            # Conectado à equipe: RPC com o código do cofre (e o admin GCID+nome). Senão, o envio antigo pelo .env.
            enviador = conexao.criar_enviador(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
            if enviador is not None:
                bg = EnvioEmSegundoPlano(FilaEnvio(store, enviador))
                bg.iniciar()
            else:
                log.info("Histórico na nuvem desativado: PC não conectado à equipe e sem SUPABASE_URL/SUPABASE_KEY.")
            _hist = (store, bg)
        except ImportError:
            log.info("toxigarga_core não instalado; histórico na nuvem desativado.")
        except Exception:
            log.exception("Falha ao preparar o histórico na nuvem (o app segue normalmente)")
        return _hist


def registrar_historico(tipo, alvo, status="", admin_id="", payload_extra=None):
    """Guarda o registro na fila local e acorda o envio. Nunca levanta."""
    try:
        estado = iniciar_historico()
        if not estado:
            return False
        from toxigarga_core.history import novo_registro

        store, bg = estado
        store.adicionar(novo_registro("garga", str(tipo), admin_id=str(admin_id or ""),
                                      alvo=str(alvo),
                                      payload={"status": str(status), **(payload_extra or {})}))
        if bg:
            bg.acordar()
        return True
    except Exception:
        log.exception("Falha ao registrar no histórico da nuvem")
        return False


def reiniciar_historico():
    """A conexão com a equipe mudou (conectou, trocou o código ou desconectou): refaz o envio na próxima gravação.
    Os registros pendentes ficam na fila local cifrada e seguem depois."""
    global _hist, _hist_tentado
    with _hist_lock:
        estado, _hist, _hist_tentado = _hist, None, False
    if estado and estado[1]:
        try:
            estado[1].parar(2.0)
        except Exception:
            log.exception("Falha ao parar o envio do histórico")
    iniciar_historico()


try:  # o app avisa quando a conexão com a equipe muda
    from toxigarga_core.history import conexao as _conexao
    _conexao.ao_mudar(reiniciar_historico)
except ImportError:
    pass
