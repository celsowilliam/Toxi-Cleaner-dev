"""Racismo sem link (10/12): a limpeza deixa passar como válido, sem marcar nada e sem notificar, e anota o número do
report e da partida em `racismo_sem_prova.json` (pasta de dados do Toxi). Aqui o staff vê a lista, pede para baixar a
partida (o mesmo `gerar` do Replay, sem transcrição) e marca como checado. Só número de report e de partida: nada de nick,
Steam, IP ou texto do jogador. Nada é gravado no site, na planilha ou no Drive."""
import json
import os
import re
import tempfile

from app_unico.contrato import ErroDeRota

from . import motor
from .campos import RE_JOGADOR, RE_PARTIDA, campos as _campos, ok as _ok

RE_NUMERO = re.compile(r"[0-9]{1,12}")


def _arquivo() -> str:
    from modulos.toxi.caminhos import raiz_dados
    return os.path.join(str(raiz_dados()), "racismo_sem_prova.json")


def _ler() -> list:
    try:
        with open(_arquivo(), encoding="utf-8") as f:
            lista = json.load(f)
    except (OSError, ValueError):
        return []
    saida = []
    for x in lista if isinstance(lista, list) else []:
        if isinstance(x, dict) and isinstance(x.get("numero"), str) and RE_NUMERO.fullmatch(x["numero"]):
            partida = x.get("partida") if isinstance(x.get("partida"), str) and RE_PARTIDA.fullmatch(x.get("partida") or "") else ""
            rep = x.get("reportado") if isinstance(x.get("reportado"), str) and RE_JOGADOR.fullmatch(x.get("reportado") or "") else ""
            saida.append({"numero": x["numero"], "partida": partida, "reportado": rep, "checado": x.get("checado") is True, "baixada": x.get("baixada") is True})
    return saida


def _gravar(lista: list) -> None:
    destino = _arquivo()
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False)
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def rota_racismo_lista(params):
    _campos(params, ())
    return _ok(itens=_ler())


def _achar(lista, numero):
    item = next((x for x in lista if x["numero"] == numero), None)
    if item is None:
        raise ErroDeRota(404, "nao_esta_na_lista")
    return item


def rota_racismo_marcar(params):
    p = _campos(params, ("numero", "checado"))
    if not (isinstance(p["numero"], str) and RE_NUMERO.fullmatch(p["numero"])) or type(p["checado"]) is not bool:
        raise ErroDeRota(400, "pedido_invalido")
    lista = _ler()
    _achar(lista, p["numero"])["checado"] = p["checado"]
    _gravar(lista)
    return _ok()


def rota_racismo_baixar(params):
    """Pede ao Replay para baixar e montar a partida do report (sem transcrever). Sem número de partida, recusa."""
    p = _campos(params, ("numero",))
    if not (isinstance(p["numero"], str) and RE_NUMERO.fullmatch(p["numero"])):
        raise ErroDeRota(400, "pedido_invalido")
    lista = _ler()
    item = _achar(lista, p["numero"])
    if not item["partida"] or not item["reportado"]:
        raise ErroDeRota(409, "sem_partida")
    # time do reportado (5 vozes) e transcrição SÓ do reportado, pela Groq se a chave existir (o Replay corta os silêncios)
    motor.mandar("gerar", {"ids": item["partida"], "alvo": item["reportado"], "modelo": "large-v3-turbo", "abrir": False, "so_alvo": True})
    item["baixada"] = True
    _gravar(lista)
    return _ok()


def rota_racismo_chat(params):
    """Lê o chat da partida no admin (a mesma leitura da função Chat) e deixa salvo."""
    p = _campos(params, ("numero",))
    if not (isinstance(p["numero"], str) and RE_NUMERO.fullmatch(p["numero"])):
        raise ErroDeRota(400, "pedido_invalido")
    item = _achar(_ler(), p["numero"])
    if not item["partida"]:
        raise ErroDeRota(409, "sem_partida")
    motor.mandar("chat_ler", {"id": item["partida"]})
    return _ok()


ROTAS_LOCAIS = {"racismo_chat": rota_racismo_chat, "racismo_lista": rota_racismo_lista, "racismo_marcar": rota_racismo_marcar, "racismo_baixar": rota_racismo_baixar}
