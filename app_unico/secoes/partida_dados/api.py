"""Rotas do módulo (contrato do passo 0: funções puras `rota_x(params) -> dict`).

Nenhuma é ação real na GC/EMAC. `ROTAS_LER` só lê o banco; `importar` ESCREVE no banco do app, então fica em `ROTAS_AGIR`
(token `acao`; até o passo 8 o servidor responde 501 e não chama a função, que continua testada direto).

`importar_ao_abrir()` não é rota: é o `__main__` do app que chama, uma vez. Importar este módulo não importa nada.
"""

import logging
import threading

from app_unico import replay_exe

from . import importador, leitura

log = logging.getLogger("app_unico.partida_dados")

_trava = threading.Lock()
_estado = {"situacao": "nunca", "erro": None, "tipos": {}, "avisos": [], "retencao": {}}
_thread = None


def _banco():
    return replay_exe.variavel("APP_UNICO_PARTIDA_DADOS_DB")


def _importa_em_segundo_plano():
    try:
        rel = importador.importar(banco=_banco())
        with _trava:
            _estado.update(situacao="concluida", tipos=rel["tipos"], avisos=rel["avisos"], retencao=rel.get("retencao", {}))
    except Exception as e:      # E2: código curto ou só o tipo; o app segue
        codigo = str(e) if isinstance(e, importador.DestinoInvalido) else type(e).__name__
        with _trava:
            _estado.update(situacao="falhou", erro=codigo)
        log.warning("importação ao abrir falhou (%s)", codigo)


def importar_ao_abrir():
    """Importa os dados do Replay em segundo plano, uma vez por processo. Volta na hora e nunca levanta.
    Devolve a thread criada, ou None (já tinha sido chamada, ou a thread não pôde nascer)."""
    global _thread
    with _trava:
        if _thread is not None:
            return None
        _estado.update(situacao="importando", erro=None)
        # daemon: fechar o app não espera; a importação é uma transação só, interrompida não deixa nada pela metade
        _thread = threading.Thread(target=_importa_em_segundo_plano, name="importa-replay", daemon=True)
        try:
            _thread.start()
        except Exception as e:
            _estado.update(situacao="falhou", erro=type(e).__name__)
            log.warning("importação ao abrir não começou (%s)", type(e).__name__)
            return None
        return _thread


def rota_lista(params):
    try:
        return {"ok": True, "partidas": leitura.partidas(_banco())}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


def rota_importacao(params):
    with _trava:
        estado = dict(_estado)
    try:
        ultima = leitura.ultima_importacao(_banco())
        return {"ok": True, **estado, "tem_dados": ultima is not None, "ultima_importacao": ultima}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


def rota_importar(params):
    try:
        return {"ok": True, **importador.importar(banco=_banco())}
    except importador.DestinoInvalido as e:
        return {"ok": False, "erro": str(e)}
    except Exception as e:      # E2: só o tipo do erro, nunca a mensagem
        return {"ok": False, "erro": type(e).__name__}


def rota_contagens(params):
    try:
        return {"ok": True, "contagens": leitura.contagens(_banco())}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


def rota_partida(params):
    ident = str((params or {}).get("partida", ""))
    if not ident.isdigit():
        return {"ok": False, "erro": "partida_invalida"}
    try:
        b = _banco()
        fora = leitura.fora_do_app(b).get(ident)
        if fora:        # apagada no Replay ou vencida: o detalhe não volta pelos vereditos nem pelo quadro
            return {"ok": True, "vereditos": [], "rascunhos": [], "quadro": [], "fora": fora}
        return {"ok": True, "vereditos": leitura.vereditos_da_partida(ident, b),
                "rascunhos": leitura.rascunhos_da_partida(ident, b), "quadro": leitura.quadro_da_partida(ident, b)}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


ROTAS_LER = {"contagens": rota_contagens, "partida": rota_partida, "lista": rota_lista, "importacao": rota_importacao}
ROTAS_AGIR = {"importar": rota_importar}
