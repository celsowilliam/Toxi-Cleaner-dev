"""Registra na nuvem da equipe quem limpou o dia (execuções de limpeza): início e conclusão, com o admin (GCID + nome).

Só roda quando este PC está conectado à equipe (Configurações > Equipe); sem conexão ou offline não faz nada e nunca
atrapalha o robô. Não identifica o PC: o servidor grava o admin informado no app. Uma execução 'completo' nunca muda;
uma 'incompleto' pode ser concluída por outro admin depois.
"""
import logging
import threading
import uuid
from datetime import date, datetime, timezone

log = logging.getLogger("toxi.execucoes")


def _cliente_padrao():
    from toxigarga_core.history import conexao

    return conexao.cliente_equipe()


def _dia(data_str):
    """'dd/mm/aaaa' (ou ISO) -> 'aaaa-mm-dd'; se não entender, hoje."""
    texto = str(data_str or "").strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date().isoformat()
        except ValueError:
            pass
    return date.today().isoformat()


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _versao():
    try:
        from app import tema

        return str(tema.VERSAO_APP)
    except Exception:
        return ""


def _enviar_async(criar_cliente, execucao, sincrono):
    def _fazer():
        try:
            cliente = criar_cliente()
            if cliente is not None:
                cliente.registrar_execucoes([execucao])
        except Exception as e:      # nunca atrapalha o robô; o texto do erro não leva código nem chave
            log.warning("Não foi possível registrar a execução na nuvem (%s)", type(e).__name__)

    if sincrono:
        _fazer()
    else:
        threading.Thread(target=_fazer, daemon=True, name="toxi-execucao").start()


def iniciar(data_str, criar_cliente=None, sincrono=False):
    """Marca o início de uma limpeza. Devolve o dict da execução (para concluir depois)."""
    execucao = {"id": str(uuid.uuid4()), "dia": _dia(data_str), "status": "incompleto", "iniciada_em": _agora(),
                "numeros": {}, "app_versao": _versao()}
    _enviar_async(criar_cliente or _cliente_padrao, execucao, sincrono)
    return execucao


def concluir(execucao, total, completo, criar_cliente=None, sincrono=False):
    """Fim da limpeza: 'completo' só se o dia inteiro foi tratado; parada antes disso segue 'incompleto'."""
    if not execucao:
        return None
    final = {**execucao, "status": "completo" if completo else "incompleto", "numeros": {"total": int(total or 0)}}
    if completo:
        final["finalizada_em"] = _agora()
    _enviar_async(criar_cliente or _cliente_padrao, final, sincrono)
    return final
