"""Leitura dos arquivos de uma partida do Replay. Nada aqui grava, apaga ou executa.

- Só abre arquivo PARADO (sem mudar há `QUIETO_S` e sem `.tmp` recente), lê de uma vez e fecha antes de interpretar:
  no Windows, arquivo aberto faz o `os.replace` do Replay Clássico falhar.
- Recusa link simbólico, junção, link físico e tudo o que o `realpath` leva para fora da pasta de dados.
- Conteúdo de demo, chat e planilha é hostil: o JSON é interpretado e escrito de novo (nunca se repassa o arquivo).
"""
import csv
import datetime
import importlib.util
import io
import json
import os
import re
import threading
import time
from collections import OrderedDict

from app_unico import config
from app_unico.arquivos import _eh_link_ou_juncao

QUIETO_S = 1.0
TMP_RECENTE_S = 5.0
PRAZO_S = 3.0
PAUSA_S = 0.15
TENTATIVAS = 6
LIMITE_TEXTO = 80 * 1024 * 1024
LIMITE_MIDIA = 200 * 1024 * 1024
LIMITE_CACHE = 250 * 1024 * 1024
DEMO_DIAS = 7                      # a GC guarda a demo por cerca de 7 dias

_NUMERO = re.compile(r"\d{1,20}")
_IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")


class Falha(Exception):
    """`codigo`: ausente | em_uso | recusado | grande | ilegivel. Nunca leva caminho nem conteúdo."""

    def __init__(self, codigo):
        super().__init__(codigo)
        self.codigo = codigo


def pasta_dados():
    return os.environ.get("APP_UNICO_REPLAY_DADOS") or os.path.join(os.path.expanduser("~"), "ReplayGC", "dados")


def pasta_replay():
    return os.path.realpath(os.environ.get("APP_UNICO_REPLAY_DIR")
                            or os.path.join(config.RAIZ_REPOSITORIO, "..", "Replay GC"))


def sem_ip(texto):
    return _IPV4.sub("[ip]", texto)


# ---------------------------------------------------------------- arquivo
def _conferir(raiz, partes):
    atual = raiz
    for parte in partes:
        atual = os.path.join(atual, parte)
        if not os.path.lexists(atual):
            raise Falha("ausente")
        if _eh_link_ou_juncao(atual):
            raise Falha("recusado")
    raiz_real = os.path.realpath(raiz)
    if os.path.commonpath([os.path.realpath(atual), raiz_real]) != raiz_real or not os.path.isfile(atual):
        raise Falha("recusado")
    return atual


def _gravando(caminho):
    try:
        return time.time() - os.stat(caminho + ".tmp").st_mtime <= TMP_RECENTE_S
    except OSError:
        return False


def _bytes(caminho, limite):
    """A única abertura de arquivo da seção: abre, lê tudo e fecha."""
    with open(caminho, "rb") as f:
        return f.read(limite + 1)


class _Cache:
    def __init__(self):
        self.trava = threading.Lock()
        self.itens = OrderedDict()                 # (caminho, tipo) -> (assinatura, valor, tamanho)

    def pega(self, chave, assinatura):
        with self.trava:
            item = self.itens.get(chave)
            if item is None or item[0] != assinatura:
                return None
            self.itens.move_to_end(chave)
            return item[1]

    def guarda(self, chave, assinatura, valor, tamanho):
        with self.trava:
            self.itens[chave] = (assinatura, valor, tamanho)
            self.itens.move_to_end(chave)
            while len(self.itens) > 1 and sum(i[2] for i in self.itens.values()) > LIMITE_CACHE:
                self.itens.popitem(last=False)

    def limpa(self):
        with self.trava:
            self.itens.clear()


cache = _Cache()


def ler(raiz, partes, interpretar=None, tipo="bytes", limite=LIMITE_TEXTO, repetir=False):
    """Conteúdo de raiz/partes (interpretado). Levanta `Falha`. `repetir`: duas leituras têm de sair iguais (planilha)."""
    fim, falhas, motivo = time.monotonic() + PRAZO_S, 0, "em_uso"
    while falhas < TENTATIVAS:
        try:
            caminho = _conferir(raiz, partes)
            st = os.stat(caminho)
            if st.st_nlink > 1:
                raise Falha("recusado")
            if st.st_size > limite:
                raise Falha("grande")
            assinatura = (st.st_mtime_ns, st.st_size, st.st_ino)
            guardado = cache.pega((caminho, tipo), assinatura)
            if guardado is not None:
                return guardado
            if abs(time.time() - st.st_mtime) < QUIETO_S or _gravando(caminho):
                if time.monotonic() >= fim:
                    raise Falha("em_uso")
                time.sleep(PAUSA_S)
                continue
            dados = _bytes(caminho, limite)
            if repetir:
                time.sleep(PAUSA_S)
                if _gravando(caminho) or _bytes(caminho, limite) != dados:
                    falhas, motivo = falhas + 1, "em_uso"
                    continue
            depois = os.stat(caminho)
        except FileNotFoundError:
            raise Falha("ausente") from None
        except OSError:
            falhas, motivo = falhas + 1, "ilegivel"
            time.sleep(PAUSA_S)
            continue
        if (depois.st_mtime_ns, depois.st_size, depois.st_ino) != assinatura:
            falhas, motivo = falhas + 1, "em_uso"
            continue
        if len(dados) > limite:
            raise Falha("grande")
        try:
            valor = interpretar(dados) if interpretar else dados
        except (ValueError, TypeError, KeyError, AttributeError, csv.Error, RecursionError):
            raise Falha("ilegivel") from None
        cache.guarda((caminho, tipo), assinatura, valor, len(dados))
        return valor
    raise Falha(motivo)


def existe(partida, *partes):
    try:
        _conferir(pasta_dados(), [f"replay_{int(partida)}", *partes])
        return True
    except Falha:
        return False


def da_partida(partida, partes, **kw):
    return ler(pasta_dados(), [f"replay_{int(partida)}", *partes], **kw)


# ---------------------------------------------------------------- data.js
def _data(bruto):
    texto = bruto.decode("utf-8")
    if not texto.lstrip().startswith("window.DATA="):
        raise ValueError("formato")
    d = json.loads(texto[texto.index("{"):texto.rindex("}") + 1])
    # as páginas põem estes valores em atributos HTML sem escapar: só números passam
    ordem, jogadores = d["ordem"], d["jogadores"]
    if not isinstance(ordem, list) or not isinstance(jogadores, dict):
        raise ValueError("formato")
    if not all(isinstance(s, str) and _NUMERO.fullmatch(s) for s in [*ordem, *jogadores]):
        raise ValueError("jogador inválido")
    return d


def dados(partida):
    d = da_partida(partida, ["data.js"], interpretar=_data, tipo="data")
    if str(d.get("partida")) != str(int(partida)):
        raise Falha("recusado")
    return d


def _para_js(prefixo, obj):
    return (prefixo + sem_ip(json.dumps(obj, ensure_ascii=True, separators=(",", ":"))) + ";").encode("ascii")


def data_js(partida):
    return _para_js("window.DATA=", dados(partida))


def versao_js(partida):
    def interpretar(b):
        m = re.search(rb"q\s*:\s*(\d{1,15})", b)
        if not m:
            raise ValueError("formato")
        return int(m[1])

    try:
        q = da_partida(partida, ["versao.js"], interpretar=interpretar, tipo="versao")
    except Falha:
        q = 0
    return f"window.__VERSAO={{q:{q}}};".encode("ascii")


def app_js(partida):
    """`window.APP` PRÓPRIO. O `app.js` do Replay nunca é lido: tem o token do Clássico e o histórico com decisões de notas."""
    def interpretar(b):
        obj = json.loads(b.decode("utf-8-sig"))
        saida = {}
        for nome, link in obj.items():
            if link is None or link == "" or (isinstance(link, str) and link.startswith("https://")):
                saida[str(nome)] = link
        return saida

    try:
        provas = da_partida(partida, ["provas", "links.json"], interpretar=interpretar, tipo="links")
    except Falha:
        provas = {}
    return _para_js("window.APP=", {"drives": [], "provas": provas, "historico": {}})


# ---------------------------------------------------------------- voz e chat
def voz_da_partida(partida):
    """Mesmo formato do `voz_da_partida` do Replay."""
    d = dados(partida)
    falas = d.get("falas") or {}
    jogadores = [{"sid": s, "nome": j.get("nome", ""), "gc": j.get("gc"), "audio": existe(partida, "audio", f"{s}.mp3"),
                  "falas": [{"ini": f["ini"], "fim": f["fim"], "texto": f["texto"],
                             "palavras": [{"ini": t, "texto": w} for t, w in f.get("p", [])]}
                            for f in sorted(falas.get(s, []), key=lambda f: f["ini"])]}
                 for s, j in d["jogadores"].items()]
    return {"id": str(int(partida)), "jogadores": sorted(jogadores, key=lambda j: -len(j["falas"]))}


_log_gc = None
_trava_log = threading.Lock()


def _eventos(texto):
    """`log_gc.eventos` do Replay (módulo puro, só `re`). Sem o módulo, a aba Logs fica sem eventos."""
    global _log_gc
    with _trava_log:
        if _log_gc is None:
            caminho = os.path.join(pasta_replay(), "log_gc.py")
            if not os.path.isfile(caminho):
                return None
            spec = importlib.util.spec_from_file_location("replay_partida_log_gc", caminho)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            _log_gc = modulo
    return _log_gc.eventos(texto)


def _objeto(b):
    obj = json.loads(b.decode("utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("formato")
    return obj


def chat_da_partida(partida):
    d = dict(ler(pasta_dados(), ["chats", str(int(partida)), "chat.json"], interpretar=_objeto, tipo="chat"))
    texto = d.pop("logs", None)
    if texto:
        eventos = _eventos(str(texto))
        if eventos is not None:
            d["log"] = eventos
    return json.loads(sem_ip(json.dumps(d, ensure_ascii=False)))


def tem_chat(partida):
    try:
        _conferir(pasta_dados(), ["chats", str(int(partida)), "chat.json"])
        return True
    except Falha:
        return False


# ---------------------------------------------------------------- regras do inventário
def info(partida):
    try:
        return da_partida(partida, ["info.json"], interpretar=_objeto, tipo="info")
    except Falha as e:
        if e.codigo == "ausente":
            return {}
        raise


def demo(nome, hoje=None):
    """Idade da demo pela data no nome (`AAAA-MM-DD__...`). `vencida`: passou dos 7 dias. Sem data no nome: None."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})__", os.path.basename(str(nome or "")))
    try:
        dia = datetime.date(*map(int, m.groups())) if m else None
    except ValueError:
        dia = None
    if dia is None:
        return {"data": None, "dias": None, "vencida": None}
    dias = ((hoje or datetime.date.today()) - dia).days
    return {"data": dia.isoformat(), "dias": dias, "vencida": dias > DEMO_DIAS}


def tom(decisao):
    """A mesma conta de cor do cartão do `report.html`."""
    d = str(decisao or "")
    if re.match(r"nada\b", d, re.I):
        return "nada"
    if re.search(r"\bban", d, re.I):
        return "grave"
    if re.match(r"alerta", d, re.I):
        return "alerta"
    if re.search(r"cart[aã]o\s*[3-9]", d, re.I):
        return "forte"
    return "cartao"


def _planilha(b):
    texto = b.decode("utf-8-sig")
    if texto and not texto.endswith(("\n", "\r")):
        raise ValueError("planilha cortada")
    linhas = list(csv.reader(io.StringIO(texto, newline=""), delimiter=";", strict=True))
    cab = linhas[0] if linhas else []
    if not {"Semana", "IDGC", "idPartida", "Motivo"} <= set(cab) or any(l and len(l) != len(cab) for l in linhas[1:]):
        raise ValueError("formato")
    return [dict(zip(cab, l)) for l in linhas[1:] if l]


def vereditos_por_partida():
    """{partida: {"vereditos": [{decisao, tom}], "pendentes": n, "desfocar": bool}}. Sem ID de jogador na saída.

    O Clássico desfoca o cartão (jogador, partida) que tem veredito salvo. Aqui a partida só desfoca quando nenhum
    reportado (toxicidade/antijogo) dela está sem veredito. Planilha ou vereditos ilegíveis levantam `Falha`."""
    try:
        todos = ler(pasta_dados(), ["vereditos_report.json"], interpretar=_objeto, tipo="vereditos")
    except Falha as e:
        if e.codigo != "ausente":
            raise
        todos = {}
    try:
        linhas = ler(pasta_dados(), ["partidas_report_toxi.csv"], interpretar=_planilha, tipo="planilha", repetir=True)
    except Falha as e:
        if e.codigo != "ausente":
            raise
        linhas = []
    feitos = {}
    for chave, v in todos.items():
        partes = str(chave).split("|")
        if len(partes) == 3 and isinstance(v, dict) and v.get("decisao"):
            feitos[tuple(partes)] = str(v["decisao"])
    esperados = {(l["Semana"], l["IDGC"], l["idPartida"]) for l in linhas if re.search(r"TOXI|ANTIJOGO", l["Motivo"], re.I)}
    saida = {}
    for partida in {k[2] for k in [*feitos, *esperados]}:
        vs = [{"decisao": d, "tom": tom(d)} for k, d in sorted(feitos.items()) if k[2] == partida]
        pendentes = sum(1 for k in esperados if k[2] == partida and k not in feitos)
        saida[partida] = {"vereditos": vs, "pendentes": pendentes, "desfocar": bool(vs) and not pendentes}
    return saida


SEM_VEREDITO = {"vereditos": [], "pendentes": 0, "desfocar": False}

