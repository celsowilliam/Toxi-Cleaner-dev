"""Garga > Registros (F1/F7) e o log das punições (F8): SÓ LEITURA dos arquivos locais deste PC.

Mesmas fontes da tela antiga: o placar do dia (`garga_data.json`), o histórico local (`garga_history.json`) e o fim do
`garga_system.log` já mascarado. Nada fala com a nuvem, a planilha ou a GC. Arquivo que existe e não abre é erro, nunca
zero ou lista vazia. "Corrigir número" e "Enviar" gravam (nuvem e planilha): não existem aqui.
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime

from app_unico.contrato import ErroDeRota
from modulos.garga import core, security
from toxigarga_core.acoes.registro import RegistroIndisponivel, pendencias

# os mesmos de `modulos/garga/main.py` (o teste confere); importar o main traria a janela antiga junto
PLANILHAS = ["Celso", "Caue", "Bob", "Gui", "Johansson", "Kauê", "Guh"]
GRUPO_TOXICIDADE = ("Toxicidade", "Alerta")
MAX_LINKS = 500
MAX_LINHAS_LOG = 500
_INICIO = datetime.now().replace(microsecond=0)         # "Sessão" = o que foi registrado desde que o app abriu
_ILEGIVEL = {"__ilegivel__": True}
_CHAVE_MANUAL = re.compile(r"^alt:garga-([a-z_]+)-([0-9]{4})([0-9]{2})([0-9]{2})$")
_agora = datetime.now


def _ler(caminho: str, padrao):
    dado = security.carregar_criptografado(caminho, core.APP_DIR, _ILEGIVEL) if os.path.exists(caminho) else padrao
    if dado == _ILEGIVEL or not isinstance(dado, type(padrao)):
        raise ErroDeRota(503, "nao_consegui_ler")
    return dado


def _data(item):
    try:
        return datetime.strptime(str(item.get("data", "")), "%d/%m/%Y %H:%M:%S")
    except ValueError:
        return None


def rotulo_nivel(nivel) -> str:
    return "Banido" if str(nivel) == core.NIVEL_BAN else dict(core.NIVEIS_PUNICAO).get(str(nivel), f"Cartão {nivel}")


def resumo_toxicidade(historico, agora) -> dict:
    hoje = agora.strftime("%d/%m/%Y")
    por_nivel = {n: 0 for n in [*(v for v, _ in core.NIVEIS_PUNICAO), core.NIVEL_BAN, "sem"]}
    punidos = banidos = alertas = 0
    for item in historico:
        if not str(item.get("data", "")).startswith(hoje):
            continue
        if item.get("tipo") == "Alerta":
            alertas += 1
        elif item.get("tipo") == "Toxicidade":
            if item.get("status") == "Banida":
                banidos += 1
                por_nivel[core.NIVEL_BAN] += 1
            else:
                punidos += 1
                nivel = str(item.get("nivel") or "sem")
                por_nivel[nivel if nivel in por_nivel else "sem"] += 1
    return {"punidos": punidos, "banidos": banidos, "alertas": alertas, "por_nivel": por_nivel}


def _link(item) -> dict:
    nivel = str(item.get("nivel") or "")
    prova = str(item.get("prova") or "")
    return {"id": str(item.get("id", "")), "tipo": str(item.get("tipo", "")), "status": str(item.get("status", "")),
            "data": str(item.get("data", "")), "nivel": rotulo_nivel(nivel) if nivel else "",
            "prova": prova if prova.startswith(("http://", "https://")) else "",
            "perfil": f"{core.GC_BASE}/player/{item.get('id', '')}"}


def incertas_manuais():
    """Punições sem report que ficaram "incertas" (de qualquer dia): modalidade, dia e letras, sem conta nenhuma. A
    chave do registro vale só no dia, então sem esta lista elas sumiriam sem ninguém ver. None = registro ilegível."""
    try:
        achadas = pendencias()
    except RegistroIndisponivel:
        return None
    saida = []
    for x in achadas:
        m = _CHAVE_MANUAL.match(str(x["report"]))
        if m:
            saida.append({"id": x["id"], "tipo": x["tipo"], "modalidade": m.group(1),
                          "dia": f"{m.group(4)}/{m.group(3)}/{m.group(2)}", "letras": x["letras"],
                          "desde": time.strftime("%d/%m %H:%M", time.localtime(x["desde"]))})
    return saida[::-1]


def registros(params: dict) -> dict:
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    prefs = _ler(core.LOCAL_PREFS_FILE, {})
    historico = [x for x in _ler(core.LOCAL_HISTORY_FILE, []) if isinstance(x, dict)]
    admin = str(prefs.get("admin_id", "")).strip()
    placar = None                                      # sem ID Admin salvo não há de quem mostrar o placar
    if admin:
        dia = _ler(core.LOCAL_DATA_FILE, {}).get("scores", {}).get(_agora().strftime("%Y-%m-%d"), {}).get(admin, {})
        placar = {"smurfs": int(dia.get("smurfs", 0)), "principais": int(dia.get("principais", 0)),
                  "corrigido": bool(dia.get("corrigido"))}
    saida = {}
    for grupo in ("smurf", "toxicidade"):
        itens = [x for x in historico if (x.get("tipo") in GRUPO_TOXICIDADE) == (grupo == "toxicidade")]
        itens.reverse()                                # mais novo primeiro, como na tela antiga
        saida[grupo] = {
            "total_links": len(itens), "links": [_link(x) for x in itens[:MAX_LINKS]],
            "sessao": [_link(x) for x in itens if (_data(x) or datetime.min) >= _INICIO],
        }
    saida["toxicidade"]["resumo"] = resumo_toxicidade(historico, _agora())
    planilha = str(prefs.get("planilha", ""))
    return {"admin_id": admin, "placar": placar, "planilhas": PLANILHAS,
            "planilha": planilha if planilha in PLANILHAS else PLANILHAS[0],
            "lido_em": time.strftime("%H:%M"), "incertas": incertas_manuais(), **saida}


def log(params: dict) -> dict:
    if set(params) - {"linhas"}:
        raise ErroDeRota(400, "campos_invalidos")
    linhas = params.get("linhas", 200)
    if type(linhas) is not int or not 1 <= linhas <= MAX_LINHAS_LOG:
        raise ErroDeRota(400, "linhas_invalidas")
    if os.path.exists(core.LOG_PATH) and not os.access(core.LOG_PATH, os.R_OK):
        raise ErroDeRota(503, "nao_consegui_ler")
    return {"texto": core.ultimas_linhas_do_log(linhas), "existe": os.path.exists(core.LOG_PATH)}
