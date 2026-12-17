"""Ferramentas do Replay (passo 4): Arquivos antigos, Demos da semana e Diagnóstico de voz. JSON combinado com o Front: LEIAME.md.

Leitura (`ROTAS_LER`): `estado`, `antigos_previa`, `semana_previa`, `diagnostico`. O que APAGA (`ROTAS_AGIR`): `antigos_apagar` e
`semana_limpar`, que só rodam com token `acao` (até o passo 8 o servidor responde 501 e nem chama a função; elas estão testadas direto).

Regras de quem apaga:
- Prévia primeiro: a prévia devolve um `previa_id` (assinatura da lista exata). A ação só roda se mandar o mesmo `previa_id`; se a lista
  mudou entre a tela e o clique, 409 `previa_mudou` e nada é apagado.
- O servidor recalcula tudo (como o Replay): a tela manda a semana (ou IDs que estavam na prévia), nunca um caminho de arquivo.
- Replay clássico aberto: partida na fila ou gerando não entra. Se a porta responde algo ilegível, quem apaga recusa (503).
- Nunca apaga partida sem resumo; nunca toca provas, info.json, vereditos, rascunhos nem a planilha (travas em adaptador.py).
- Respostas sem caminho de arquivo, sem nick e sem Steam; log só com o tipo do erro.
"""
import hashlib
import json
import logging
import re
import secrets
import threading
import time

from app_unico import config
from app_unico.contrato import ErroDeRota

from . import adaptador

log = logging.getLogger("app_unico.ferramentas_replay")

RE_SEMANA = re.compile(r"Semana \d{1,3}(?:_\d{1,2})?")
RE_ID = re.compile(r"\d{1,12}")
MAX_ITENS = 1000
MAX_TEXTO = 20000


# ---------------------------------------------------------------- utilidades
def _dict(params):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    return params


def _mods():
    try:
        return adaptador.modulos()
    except adaptador.ReplayAusente:
        raise ErroDeRota(503, "replay_ausente") from None
    except Exception as e:                         # E2: só o tipo
        log.warning("não carregou o Replay (%s)", type(e).__name__)
        raise ErroDeRota(503, "replay_nao_carregou") from None


def _classico(rigido):
    """(situação, ocupadas). `rigido`: quem apaga recusa se a resposta do Replay clássico for ilegível."""
    try:
        return adaptador.ocupadas_do_classico()
    except adaptador.ClassicoIlegivel:
        if rigido:
            raise ErroDeRota(503, "replay_classico_ilegivel") from None
        return "ilegivel", set()


def _assinatura(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _publico(itens):
    return [{k: v for k, v in i.items() if not k.startswith("_")} for i in itens]


def _flag(params, nome):
    valor = params.get(nome, False)
    if not isinstance(valor, bool):
        raise ErroDeRota(400, "campo_invalido")
    return valor


def _semana(params):
    semana = _dict(params).get("semana")
    if not isinstance(semana, str) or not RE_SEMANA.fullmatch(semana):
        raise ErroDeRota(400, "semana_invalida")
    return semana


def _ids(valor):
    if not isinstance(valor, list) or len(valor) > MAX_ITENS or not all(isinstance(x, str) and RE_ID.fullmatch(x) for x in valor):
        raise ErroDeRota(400, "ids_invalidos")
    return set(valor)


def _previa_semana(m, semana, ocupadas):
    try:
        return m.limpeza.previa_semana(semana, ocupadas)
    except ValueError as e:                         # a mensagem do Replay é fixa ("Semana não encontrada"), mas só o código sai
        raise ErroDeRota(404 if "encontrada" in str(e) else 400, "semana_nao_encontrada" if "encontrada" in str(e) else "semana_invalida") from None


def _itens_semana(previa, com_sem_veredito):
    itens = []
    for i in previa["partidas"]:
        apagara = (not i["ocupada"]) and (i["decidida"] or com_sem_veredito)
        itens.append({"id": i["id"], "decidida": i["decidida"], "ocupada": i["ocupada"], "demo_mb": i["demo_mb"],
                      "replay_mb": i["replay_mb"], "apagara": apagara})
    return itens


def _visao_semana(semana, previa, com_sem_veredito, com_soltas):
    itens = _itens_semana(previa, com_sem_veredito)
    soltas_n, soltas_mb = (previa["soltas"], previa["mb_soltas"]) if com_soltas else (0, 0)
    return {"semana": semana, "com_sem_veredito": com_sem_veredito, "com_soltas": com_soltas, "partidas": itens,
            "bloqueadas_sem_resumo": list(previa.get("bloqueadas_sem_resumo", [])), "soltas": previa["soltas"], "mb_soltas": previa["mb_soltas"],
            "sem_veredito": previa["sem_veredito"], "ocupadas": previa["ocupadas"], "mb_decididas": previa["mb_decididas"],
            "mb_sem_veredito": previa["mb_sem_veredito"],
            "mb_total": sum(i["demo_mb"] + i["replay_mb"] for i in itens if i["apagara"]) + soltas_mb,
            "previa_id": _assinatura({"semana": semana, "sv": com_sem_veredito, "sl": com_soltas,
                                      "ids": sorted(i["id"] for i in itens if i["apagara"]), "soltas": [soltas_n, soltas_mb]})}


# ---------------------------------------------------------------- ROTAS_LER
def rota_estado(params):
    """Replay clássico aberto? Quais partidas estão na fila ou gerando (essas nunca entram numa limpeza)."""
    _dict(params)
    situacao, ocupadas = _classico(False)
    return {"ok": True, "replay_classico": situacao, "ocupadas": sorted(ocupadas)}


def rota_antigos_previa(params):
    _dict(params)
    m = _mods()
    situacao, ocupadas = _classico(False)
    alvos = adaptador.antigos_alvos(ocupadas)
    demos, partidas = _publico(alvos["demos"]), _publico(alvos["partidas"])
    return {"ok": True, "replay_classico": situacao, "demos": demos, "partidas": partidas,
            "bloqueadas_sem_resumo": alvos["bloqueadas_sem_resumo"], "total_mb": sum(d["mb"] for d in demos) + sum(p["mb"] for p in partidas),
            "previa_id": _assinatura({"d": sorted(d["id"] for d in demos), "p": sorted(p["id"] for p in partidas)})}


def rota_semana_previa(params):
    params = _dict(params)
    semana = _semana(params)
    com_sem, com_soltas = _flag(params, "com_sem_veredito"), _flag(params, "com_soltas")
    m = _mods()
    situacao, ocupadas = _classico(False)
    previa = _previa_semana(m, semana, ocupadas)
    return {"ok": True, "replay_classico": situacao, **_visao_semana(semana, previa, com_sem, com_soltas)}


def rota_diagnostico(params):
    ident = str(_dict(params).get("partida", ""))
    if not RE_ID.fullmatch(ident):
        raise ErroDeRota(400, "partida_invalida")
    _mods()
    try:
        texto = adaptador.diagnostico(ident)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise ErroDeRota(422, "partida_ilegivel") from None
    return {"ok": True, "partida": ident, "texto": texto[:MAX_TEXTO], "linhas": texto[:MAX_TEXTO].splitlines()}




# ---------------------------------------------------------------- ROTAS_AGIR (apagam; token `acao`)
# ---- Arquivos antigos: o X de cada item e o "Excluir todas" (15/12). Dois passos: `antigos_preparar` (leitura, devolve o pedido que o
# servidor troca por um token `acao` de uso único) e `antigos_apagar` (agir, só com esse token e os MESMOS ids).
_trava = threading.Lock()
_pedidos = {}                                     # ident -> (ids pedidos, vencimento)


def _pedido_antigos(params):
    """(demos, partidas) pedidos; `todos` pega tudo o que a prévia lista agora. Só ids: nunca caminho."""
    params = _dict(params)
    if set(params) - {"demos", "partidas", "todos"}:
        raise ErroDeRota(400, "campo_invalido")
    if params.get("todos") is True:
        if params.get("demos") or params.get("partidas"):
            raise ErroDeRota(400, "campo_invalido")
        _mods()
        _, ocupadas = _classico(True)
        alvos = adaptador.antigos_alvos(ocupadas)
        return {d["id"] for d in alvos["demos"]}, {p["id"] for p in alvos["partidas"]}
    return _ids(params.get("demos", [])), _ids(params.get("partidas", []))


def rota_antigos_preparar(params):
    demos, partidas = _pedido_antigos(params)
    if not demos and not partidas:
        raise ErroDeRota(400, "nada_selecionado")
    _mods()
    _, ocupadas = _classico(True)
    alvos = adaptador.antigos_alvos(ocupadas)
    atuais_d, atuais_p = {d["id"]: d for d in alvos["demos"]}, {p["id"]: p for p in alvos["partidas"]}
    if not demos <= set(atuais_d) or not partidas <= set(atuais_p):
        raise ErroDeRota(409, "item_fora_da_previa")
    ident = secrets.token_hex(12)
    with _trava:
        agora = time.time()
        for k in [k for k, v in _pedidos.items() if v[1] < agora]:
            del _pedidos[k]
        _pedidos.clear()                          # um pedido por vez
        _pedidos[ident] = ((frozenset(demos), frozenset(partidas)), agora + config.VALIDADE_S["acao"])
    mb = sum(atuais_d[i]["mb"] for i in demos) + sum(atuais_p[i]["mb"] for i in partidas)
    return {"ok": True, "pedido": ident, "demos": len(demos), "partidas": len(partidas), "mb": mb}


def rota_antigos_apagar(params, pedido=None):
    demos, partidas = _pedido_antigos(params)
    if not demos and not partidas:
        raise ErroDeRota(400, "nada_selecionado")
    with _trava:
        guardado = _pedidos.get(str(pedido))
        if guardado is None or guardado[1] < time.time():
            raise ErroDeRota(401, "pedido_vencido")
        if guardado[0] != (frozenset(demos), frozenset(partidas)):
            raise ErroDeRota(403, "pedido_diferente")
        _pedidos.clear()                          # uso único
    _mods()
    _, ocupadas = _classico(True)
    alvos = adaptador.antigos_alvos(ocupadas)
    if not demos <= {d["id"] for d in alvos["demos"]} or not partidas <= {p["id"] for p in alvos["partidas"]}:
        raise ErroDeRota(409, "item_fora_da_previa")
    feito = adaptador.antigos_executar(demos, partidas, ocupadas)
    return {"ok": True, **feito}


def rota_semana_limpar(params):
    params = _dict(params)
    semana = _semana(params)
    com_sem, com_soltas = _flag(params, "com_sem_veredito"), _flag(params, "com_soltas")
    previa_id = params.get("previa_id")
    if not isinstance(previa_id, str) or not previa_id:
        raise ErroDeRota(400, "previa_obrigatoria")
    m = _mods()
    _, ocupadas = _classico(True)
    atual = _visao_semana(semana, _previa_semana(m, semana, ocupadas), com_sem, com_soltas)
    if atual["previa_id"] != previa_id:
        raise ErroDeRota(409, "previa_mudou")
    try:
        feito = m.limpeza.limpar_semana(semana, com_sem, ocupadas, com_soltas)
    except (ValueError, OSError) as e:
        log.warning("limpeza da semana falhou (%s)", type(e).__name__)
        raise ErroDeRota(500, "limpeza_falhou") from None
    return {"ok": True, "partidas": feito["partidas"], "mb": feito["mb"], "sem_resumo": list(feito["sem_resumo"]), "soltas": feito["soltas"]}


ROTAS_LER = {"estado": rota_estado, "antigos_previa": rota_antigos_previa, "semana_previa": rota_semana_previa, "diagnostico": rota_diagnostico,
             "antigos_preparar": rota_antigos_preparar}
ROTAS_AGIR = {"antigos_apagar": rota_antigos_apagar, "semana_limpar": rota_semana_limpar}
