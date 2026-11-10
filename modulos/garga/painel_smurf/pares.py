"""Pares de voz do painel "Suspeitos de smurfing" do EMAC (ac.gcsys.ws/panel/smurfs), filtrados por intervalo.

Funções puras: o coletor só lê as páginas da API e entrega os itens brutos aqui.
A API devolve 200 pares por página, do mais novo para o mais antigo (`created_at`, em UTC). Ela não filtra por data
nem por HWID/IP: quem filtra é este módulo.
"""
import re
from datetime import datetime, timedelta, timezone

BRASILIA = timezone(timedelta(hours=-3))      # sem horário de verão desde 2019
POR_PAGINA = 200
MAX_PAGINAS = 80                              # 16 mil pares: um intervalo maior que isso precisa ser dividido
_STEAM = re.compile(r"7656\d{13}")


def _instante(texto):
    """'2026-09-22T23:50:01.000Z' -> datetime com fuso (UTC). None se não der para ler."""
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _local(instante):
    return instante.astimezone(BRASILIA).strftime("%Y-%m-%dT%H:%M:%S") if instante else ""


def ler_intervalo(desde, ate):
    """Datas digitadas no painel ('2026-09-18T00:00', horário de Brasília) -> (desde, ate) com fuso.
    Levanta ValueError se faltar data, se estiver fora de ordem ou se passar de 31 dias."""
    try:
        d = datetime.fromisoformat(str(desde)).replace(tzinfo=BRASILIA)
        a = datetime.fromisoformat(str(ate)).replace(tzinfo=BRASILIA)
    except (TypeError, ValueError):
        raise ValueError("Data inválida.")
    if a < d:
        raise ValueError("O fim do intervalo vem antes do começo.")
    if a - d > timedelta(days=31):
        raise ValueError("Intervalo maior que 31 dias: divida em partes.")
    return d, a


def normalizar(item):
    """Item bruto da API -> linha do painel, ou None se faltar alguma Steam válida. Não leva o áudio (o link dele é
    temporário e só o próprio painel do EMAC toca)."""
    if not isinstance(item, dict):
        return None
    a = item.get("suspectOne") or {}
    b = item.get("suspectTwo") or {}
    steam_a = str(item.get("steam_1") or a.get("steam64") or "")
    steam_b = str(item.get("steam_2") or b.get("steam64") or "")
    if not (_STEAM.fullmatch(steam_a) and _STEAM.fullmatch(steam_b)):
        return None
    try:
        score = float(item.get("score"))
    except (TypeError, ValueError):
        score = None
    try:
        pid = int(item.get("id"))
    except (TypeError, ValueError):
        pid = None
    return {
        "id": pid,
        "steam_a": steam_a,
        "steam_b": steam_b,
        "similaridade": score,
        "mesmo_hwid": bool(item.get("hwid_match")),
        "mesmo_ip": bool(item.get("ip_match")),
        "criado_em": _local(_instante(item.get("created_at"))),
        "atualizado_em": _local(_instante(item.get("updated_at"))),
        "login_a": _local(_instante(a.get("lastlogin"))),
        "login_b": _local(_instante(b.get("lastlogin"))),
        "categorizado": item.get("categorized_at") is not None,
    }


def no_intervalo(item, desde, ate):
    instante = _instante(item.get("created_at")) if isinstance(item, dict) else None
    return instante is not None and desde <= instante <= ate


def filtrar(itens, desde, ate, hwid=True, ip=True):
    """Linhas do intervalo (criado em), só com mesmo HWID e/ou mesmo IP quando pedido, sem repetir o par."""
    vistos, saida = set(), []
    for item in itens:
        if not no_intervalo(item, desde, ate):
            continue
        linha = normalizar(item)
        if linha is None or (hwid and not linha["mesmo_hwid"]) or (ip and not linha["mesmo_ip"]):
            continue
        chave = linha["id"] if linha["id"] is not None else (linha["steam_a"], linha["steam_b"])
        if chave in vistos:
            continue
        vistos.add(chave)
        saida.append(linha)
    return saida


def pode_parar(pagina, desde):
    """True quando não adianta pedir a próxima página: a página veio curta ou nenhum par dela chega ao começo do
    intervalo (a lista vem do mais novo para o mais antigo)."""
    if len(pagina) < POR_PAGINA:
        return True
    instantes = [i for i in (_instante(x.get("created_at")) for x in pagina if isinstance(x, dict)) if i]
    return not instantes or max(instantes) < desde
