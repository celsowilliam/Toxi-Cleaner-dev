"""Histórico do ToxiCleaner na fila local cifrada do núcleo (toxigarga_core.history) e envio à nuvem.

Conectado à equipe (Configurações > Equipe): envia pela RPC com o código da equipe e o admin (GCID + nome). Sem conexão,
cai no INSERT antigo com a chave publicável do `.env` (SUPABASE_URL/SUPABASE_KEY, nunca logadas). Sem o pacote, sem URL/chave ou offline: o app segue igual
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
            from toxigarga_core.history import EnvioEmSegundoPlano, FilaEnvio, HistoricoStore, conexao

            base = raiz_dados()
            load_dotenv(dotenv_path=os.path.join(base, ".env"))
            caminho_chave = os.path.join(base, ARQUIVO_CHAVE)
            try:
                cofre = Cofre.abrir_ou_criar(caminho_chave)
            except Exception:
                cofre = Cofre.abrir_ou_criar(caminho_chave, proteger=False)
            store = HistoricoStore(os.path.join(base, ARQUIVO_FILA), cofre)
            bg = None
            enviador = conexao.criar_enviador(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
            if enviador is not None:
                bg = EnvioEmSegundoPlano(FilaEnvio(store, enviador))
                bg.iniciar()
            else:
                log.info("Histórico na nuvem desativado: PC não conectado à equipe e sem SUPABASE_URL/SUPABASE_KEY (fila local ativa).")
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


def reiniciar():
    """A conexão com a equipe mudou: refaz o envio na próxima gravação (pendentes ficam na fila local)."""
    global _estado, _tentado
    with _lock:
        estado, _estado, _tentado = _estado, None, False
    if estado and estado[1]:
        try:
            estado[1].parar(2.0)
        except Exception:
            log.exception("Falha ao parar o envio do histórico")
    iniciar()


try:
    from toxigarga_core.history import conexao as _conexao
    _conexao.ao_mudar(reiniciar)
except ImportError:
    pass
