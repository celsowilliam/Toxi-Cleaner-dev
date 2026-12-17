"""Ponte para os módulos do Replay GC que limpam arquivos e diagnosticam partidas. Nenhuma regra do Replay é reescrita.

Carrega por nome (`pastas`, `analise_voz_chat`, `banidos`, `report_dados`, `limpeza`, `diagnostico_partida`), na pasta do Replay
(dada por `app_unico.replay_exe`; no executável, a embutida), do mesmo jeito da seção smurf_voz (sem trocar o `subprocess` do app).
Por cima deles, SÓ por atribuição de atributo (o Replay não é alterado), este adaptador impõe quatro travas do app único:

1. Nada de notas externas: a lista de cofres do `report_dados` é esvaziada, então as decisões vêm só dos vereditos do Replay.
2. Nunca apaga partida sem resumo: a prévia da semana (`limpeza.previa_semana`) é filtrada para só deixar partida com `data.js`
   ou `resumo.json`; o `limpar_semana` do Replay usa essa prévia e já grava o resumo antes de apagar.
3. Demo de comparação do Smurf aberta nunca é "solta": `limpeza.demos_soltas` ignora as demos das comparações do app e, se não der
   para saber quais são, devolve vazio.
4. A rotina de "Arquivos antigos" não usa o `limpeza.apagar` do Replay, que apaga a pasta INTEIRA da partida (provas e info.json
   juntos): aqui sai só o pesado, depois de guardar o resumo (`antigos_executar`).

Para testes: `APP_UNICO_REPLAY_DADOS` e `APP_UNICO_REPLAY_DEMOS` apontam os módulos para pastas falsas ANTES de qualquer rota.
"""
import contextlib
import http.client
import importlib
import io
import json
import os
import re
import shutil
import socket
import sys
import threading
import types
import urllib.error
import urllib.request

from app_unico import replay_exe
from app_unico.secoes.smurf_voz import adaptador as base

MODULOS = ("pastas", "analise_voz_chat", "banidos", "report_dados", "limpeza", "diagnostico_partida")
PORTA_PADRAO_CLASSICO = 8771

_trava = threading.RLock()
_mods = None
_trava_saida = threading.Lock()


class ReplayAusente(Exception):
    pass


class ClassicoIlegivel(Exception):
    pass


# ---------------------------------------------------------------- carga
def definir_modulos(obj):
    """Testes: troca o conjunto de módulos (`None` volta ao carregamento normal)."""
    global _mods
    with _trava:
        _mods = obj


def modulos():
    global _mods
    with _trava:
        if _mods is None:
            _mods = _carregar()
        base.isolar_subprocess_do_replay()
        return _mods


def _carregar():
    pasta = base.pasta_replay()
    if not os.path.isfile(os.path.join(pasta, "limpeza.py")):
        raise ReplayAusente()
    if pasta not in sys.path:
        sys.path.append(pasta)                       # no fim: nunca esconde um módulo do ToxiBot com o mesmo nome
    with base.sem_trocar_o_popen():
        mods = types.SimpleNamespace(**{nome: importlib.import_module(nome) for nome in MODULOS})
    _redirecionar(mods)
    _travar(mods)
    return mods


def _redirecionar(m):
    """Aponta os módulos do Replay para outra pasta de dados/demos (só testes e desenvolvimento)."""
    dados, demos = replay_exe.variavel("APP_UNICO_REPLAY_DADOS"), replay_exe.variavel("APP_UNICO_REPLAY_DEMOS")
    if dados:
        m.pastas.DADOS = dados
        csv_path = os.path.join(dados, "partidas_report_toxi.csv")
        for mod in (m.analise_voz_chat, m.report_dados, m.limpeza, m.banidos):
            mod.CSV_PATH = csv_path
        m.report_dados.ARQ_VEREDITOS = os.path.join(dados, "vereditos_report.json")
        m.report_dados.ARQ_RASCUNHOS = os.path.join(dados, "rascunhos_report.json")
        m.report_dados.ARQ_FINAIS = os.path.join(dados, "finais_report.json")
        m.banidos.ARQ = os.path.join(dados, "status_report.json")
        m.banidos.DADOS = dados
    if demos:
        for mod in (m.analise_voz_chat, m.report_dados, m.limpeza):
            mod.DEMOS_ROOT = demos


def _protegidas():
    """Realpath das demos de comparações do Smurf do app (smurf_voz). Levanta se não souber: quem chama fica no lado seguro."""
    from app_unico.secoes.smurf_voz import adaptador as sv
    return {os.path.realpath(d) for c in sv.replay().lista() for d in c.get("demos", [])}


def _travar(m):
    m.report_dados.COFRES = []                       # trava 1: o app único não lê notas externas (regra I1)
    limpeza = m.limpeza
    previa_original, soltas_original = limpeza.previa_semana, limpeza.demos_soltas

    def previa_guardada(semana, ocupadas=(), *args, **kwargs):     # trava 2; o resto (ex.: `jogador`) é repassado como veio
        r = previa_original(semana, ocupadas, *args, **kwargs)
        mantidos, bloqueadas = [], []
        for item in r["partidas"]:
            pasta = m.pastas.pasta_partida(item["id"])
            if os.path.exists(os.path.join(pasta, "data.js")) or os.path.exists(os.path.join(pasta, "resumo.json")):
                mantidos.append(item)
            else:
                bloqueadas.append(item["id"])
        livres = [i for i in mantidos if not i["ocupada"]]
        mb = lambda itens: sum(i["demo_mb"] + i["replay_mb"] for i in itens)
        return {**r, "partidas": mantidos, "bloqueadas_sem_resumo": bloqueadas, "ocupadas": sum(i["ocupada"] for i in mantidos),
                "sem_veredito": sum(not i["decidida"] for i in livres), "mb_decididas": mb([i for i in livres if i["decidida"]]),
                "mb_sem_veredito": mb([i for i in livres if not i["decidida"]])}

    def soltas_guardadas(ocupadas=()):                # trava 3
        try:
            protegidas = _protegidas()
        except Exception:
            return []
        return [d for d in soltas_original(ocupadas) if os.path.realpath(d["caminho"]) not in protegidas]

    limpeza.previa_semana, limpeza.demos_soltas = previa_guardada, soltas_guardadas


# ---------------------------------------------------------------- Replay clássico aberto? (partidas na fila ou gerando)
def _alguem_escuta(porta):
    """Sondagem rápida na própria máquina: no Windows, uma porta fechada leva ~2 s para recusar, e aqui basta 0,5 s. Quem escuta
    aceita a conexão na hora (mesmo ocupado), então timeout ou recusa quer dizer "ninguém"."""
    with socket.socket() as s:
        s.settimeout(0.5)
        try:
            s.connect(("127.0.0.1", porta))
            return True
        except OSError:
            return False


def ocupadas_do_classico():
    """(situação, {ids}). "fechado" = ninguém escuta na porta (sondagem); "aberto" = respondeu com a fila; levanta ClassicoIlegivel se
    respondeu algo que não dá para entender (quem apaga não segue às cegas)."""
    porta = int(replay_exe.variavel("APP_UNICO_REPLAY_PORTA") or PORTA_PADRAO_CLASSICO)
    if not _alguem_escuta(porta):
        return "fechado", set()
    url = f"http://127.0.0.1:{porta}/api/estado"
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):  # alguém escuta mas não respondeu direito: não é "fechado"
        raise ClassicoIlegivel() from None
    if not isinstance(dados, dict) or not isinstance(dados.get("fila", []), list):
        raise ClassicoIlegivel()
    atual = dados.get("atual")
    ids = {str(f["id"]) for f in dados.get("fila", []) if isinstance(f, dict) and "id" in f}
    if isinstance(atual, dict) and "id" in atual:
        ids.add(str(atual["id"]))
    return "aberto", ids


# ---------------------------------------------------------------- arquivos antigos (sem o `apagar` do Replay)
def _pasta(m, ident):
    return m.pastas.pasta_partida(ident)


def _tem_resumo_ou_gera(m, ident):
    """True se a partida tem `resumo.json` (ou ele pôde ser gravado agora a partir do `data.js`). Sem os dois, False."""
    pasta = _pasta(m, ident)
    if os.path.exists(os.path.join(pasta, "resumo.json")):
        return True
    return os.path.exists(os.path.join(pasta, "data.js")) and m.limpeza._escreve_resumo(pasta, ident)


def antigos_alvos(ocupadas=()):
    """O que a rotina de arquivos antigos apagaria, já sem as partidas sem resumo. Sem caminhos de arquivo na saída."""
    m = modulos()
    atual = m.limpeza.pendentes(ocupadas=ocupadas)
    demos, bloqueadas = [], []
    for d in atual["demos"]:
        pasta = _pasta(m, d["id"])
        ok = os.path.exists(os.path.join(pasta, "resumo.json")) or os.path.exists(os.path.join(pasta, "data.js"))
        (demos if ok else bloqueadas).append({"id": d["id"], "nome": d["nome"], "mb": d["mb"], "motivo": d["motivo"], "_caminho": d["caminho"]})
    return {"demos": demos, "partidas": [dict(p) for p in atual["partidas"]], "bloqueadas_sem_resumo": [b["id"] for b in bloqueadas]}


def antigos_executar(demos_ids, partidas_ids, ocupadas=()):
    """Apaga só o que está nas duas listas E continua na lista do prazo. Antes de qualquer arquivo de uma partida, garante o resumo;
    se não der, a partida fica como está. Nunca toca provas, info.json, vereditos, rascunhos nem a planilha."""
    m = modulos()
    alvos = antigos_alvos(ocupadas)
    raiz_demos = m.limpeza.DEMOS_ROOT
    feitos = {"demos": 0, "partidas": 0, "mb": 0, "sem_resumo": []}
    for d in alvos["demos"]:
        if d["id"] not in demos_ids:
            continue
        if not _tem_resumo_ou_gera(m, d["id"]):
            feitos["sem_resumo"].append(d["id"])
            continue
        caminho = d["_caminho"]
        if os.path.isfile(caminho) and m.limpeza._dentro(caminho, raiz_demos):
            os.remove(caminho)
            feitos["demos"] += 1
            feitos["mb"] += d["mb"]
    for p in alvos["partidas"]:
        if p["id"] not in partidas_ids:
            continue
        if not _tem_resumo_ou_gera(m, p["id"]):
            feitos["sem_resumo"].append(p["id"])
            continue
        for caminho in m.limpeza._pesado_do_replay(_pasta(m, p["id"])):
            shutil.rmtree(caminho, ignore_errors=True) if os.path.isdir(caminho) else os.remove(caminho)
        feitos["partidas"] += 1
        feitos["mb"] += p["mb"]
    return feitos


def partidas_sem_demo(ids):
    """Das partidas pedidas, as que NÃO têm a demo no PC (nem guardada pelo app) e também não têm o replay pronto. Só leitura:
    a demo traz o número da partida no nome (`..._28320103_de_dust2_...`)."""
    m = modulos()
    nomes = set(m.report_dados.demos_no_pc()) | set(m.report_dados.nomes_guardados())
    sem = set()
    for i in dict.fromkeys(str(x) for x in ids if str(x).isdigit()):
        if any(f"_{i}_" in n for n in nomes):
            continue
        if os.path.exists(os.path.join(m.pastas.pasta_partida(i), "data.js")):
            continue
        sem.add(i)
    return sem


# ---------------------------------------------------------------- diagnóstico de voz
def diagnostico(ident):
    """Roda o `diagnostico_partida.main` do Replay e devolve o texto. Só leitura; a consulta à fila do Replay clássico (que ele faria
    pela rede) é trocada por uma linha fixa. Steam64 que sobrar no texto é mascarado."""
    m = modulos()
    dp = m.diagnostico_partida
    buf = io.StringIO()
    with _trava_saida:
        original = dp._fila
        dp._fila = lambda: print("Programa: fila não consultada pelo app único.")
        try:
            with contextlib.redirect_stdout(buf):
                dp.main(str(ident))
        finally:
            dp._fila = original
    return re.sub(r"\d{15,20}", "<steam>", buf.getvalue())
