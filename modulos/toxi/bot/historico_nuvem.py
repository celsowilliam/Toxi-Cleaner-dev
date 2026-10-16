"""Histórico do ToxiCleaner na fila local cifrada do núcleo (toxigarga_core.history) e envio à nuvem.

Só INSERT na tabela `historico` com a chave publicável do `.env` (SUPABASE_URL/SUPABASE_KEY, lidas do
ambiente em tempo de execução e nunca logadas). Sem o pacote, sem URL/chave ou offline: o app segue igual
e os registros ficam na fila local (arquivo cifrado ao lado do app, ignorado no git). Nunca levanta.
"""
import logging
import os
import threading

from modulos.toxi.caminhos import raiz_dados

log = logging.getLogger("toxi.historico")

ARQUIVO_FILA = "toxi_historico_nuvem.dat"
ARQUIVO_CHAVE = "toxi_historico.key"

_lock = threading.Lock()
_estado = None        # (store, bg) quando ativo
_tentado = False


def iniciar():
    """Prepara a fila local e, se houver credenciais, a thread de envio. Idempotente."""
    global _estado, _tentado
    with _lock:
        if _tentado:
            return _estado
        _tentado = True
        try:
            from dotenv import load_dotenv
            from toxigarga_core.cofre import Cofre
            from toxigarga_core.history import EnvioEmSegundoPlano, EnviadorSupabase, FilaEnvio, HistoricoStore

            base = raiz_dados()
            load_dotenv(dotenv_path=os.path.join(base, ".env"))
            caminho_chave = os.path.join(base, ARQUIVO_CHAVE)
            try:
                cofre = Cofre.abrir_ou_criar(caminho_chave)
            except Exception:
                cofre = Cofre.abrir_ou_criar(caminho_chave, proteger=False)
            store = HistoricoStore(os.path.join(base, ARQUIVO_FILA), cofre)
            bg = None
            url, chave = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
            if url and chave:
                bg = EnvioEmSegundoPlano(FilaEnvio(store, EnviadorSupabase(url, chave)))
                bg.iniciar()
            else:
                log.info("Histórico na nuvem desativado: SUPABASE_URL/SUPABASE_KEY ausentes (fila local ativa).")
            _estado = (store, bg)
        except ImportError:
            log.info("toxigarga_core/dotenv não instalado; histórico na nuvem desativado.")
        except Exception:
            log.exception("Falha ao preparar o histórico (o app segue normalmente)")
        return _estado


def registrar(tipo, alvo, payload=None, admin_id=""):
    """Guarda o registro na fila local e acorda o envio. Devolve True/False; nunca levanta."""
    try:
        estado = iniciar()
        if not estado:
            return False
        from toxigarga_core.history import novo_registro

        store, bg = estado
        store.adicionar(novo_registro("toxi", str(tipo), admin_id=str(admin_id or ""), alvo=str(alvo),
                                      payload=dict(payload or {})))
        if bg:
            bg.acordar()
        return True
    except Exception:
        log.exception("Falha ao registrar no histórico")
        return False
