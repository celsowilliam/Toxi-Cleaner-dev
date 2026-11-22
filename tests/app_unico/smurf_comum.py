"""Apoio dos testes da seção Smurf: partidas reais anonimizadas (gc_real) e fichas falsas. Sem navegador, rede ou login."""
import json
import os
import re
from datetime import datetime, timedelta

from modulos.garga.painel_smurf import partidas

REAL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures", "gc_real"))
GC = "9000000"
HOJE = datetime(2026, 11, 26)          # dia da captura das amostras (datas já deslocadas)
STEAM_A, STEAM_B, STEAM_C = "76561198000000001", "76561198000000002", "76561198000000003"


class _Resposta:
    def __init__(self, url, corpo, status=200):
        self.url, self.status, self._corpo = url, status, corpo

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        return self._corpo


class _PaginaLobby:
    def __init__(self, por_mes):
        self.por_mes, self.context, self.request = por_mes, self, self

    def get(self, url, timeout=None):
        m = re.search(r"/lobby-results/(\d+)(?:/(\d{4}-\d{2}))?$", url)
        if not m or m.group(2) is None:
            return _Resposta(url, None, 404)
        return _Resposta(url, self.por_mes.get(m.group(2)) or {"success": True, "message": None, "filters": [], "lista": []})


def _json(nome):
    with open(os.path.join(REAL, nome), encoding="utf-8") as f:
        return json.load(f)


def partidas_reais():
    por_mes = dict(_json("admin_lobby_results_3_meses.json"))
    por_mes["2026-11"] = _json("admin_lobby_results_mes_vazio.json")
    return partidas.ler_partidas(_PaginaLobby(por_mes), GC, meses=14, hoje=HOJE)


def copia(lista, id_prefixo="9", deslocar_min=0):
    """Outra conta: mesmos horários (ou deslocados), IDs de partida diferentes."""
    saida = []
    for p in lista:
        ini = datetime.fromisoformat(p["inicio"]) + timedelta(minutes=deslocar_min)
        fim = datetime.fromisoformat(p["fim"]) + timedelta(minutes=deslocar_min) if p["fim"] else None
        saida.append({**p, "id": id_prefixo + p["id"], "inicio": ini.strftime("%Y-%m-%dT%H:%M:%S"),
                      "fim": fim.strftime("%Y-%m-%dT%H:%M:%S") if fim else None})
    return saida


def na_janela(lista, meses=4):
    from app_unico.secoes.smurf import sinais_jogo
    corte = sinais_jogo._menos_meses(HOJE, meses)
    return [p for p in lista if datetime.fromisoformat(p["inicio"]) >= corte]


UUID_REAL = "3F2504E0-4F89-11D3-9A0C-0305E82C3301"       # no formato de verdade (o UUID genérico é descartado)


def ficha(steam, uuid=UUID_REAL, hw=None, nome="contaum", nome_steam="Fulano", desde="2024-01-10 10:00:00", v=10, d=10, emac=True):
    """Bloco 'Conta' de uma ficha lida (formato de `leitor_par.para_pagina`), com dados falsos."""
    return {"steam": steam, "falhas": [], "admin": {"membro_desde": desde},
            "perfil_publico": {"lobby_partidas": v + d, "vitorias": v, "derrotas": d},
            "emac": {"system_uuid": uuid, "system_uuids": [uuid] if uuid else [], "nome_steam": nome_steam,
                     "hardware": hw if hw is not None else {"GPU": [{"valor": "RTX 4060", "generico": False}]},
                     "contas": [{"steam": steam, "conta": nome, "ultimo": "x"}]} if emac else None}
