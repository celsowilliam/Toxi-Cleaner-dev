"""Seção Toxicidade do dia (passo B do app único, ToxiCleaner): SÓ LEITURA. Ver LEIAME.md ao lado.

Lê o que o robô já salvou (CSV de histórico e `reports_arquivo.jsonl`) e devolve, por dia, os reports com número, resultado,
categoria, motivo, situação, hora e a marca de Revisão manual (com o id `c_` do Caso aberto). Também devolve a fila de
casos em revisão para o Punir.

Não cria arquivo (o `storage.garantir_arquivo` cria o CSV, então aqui NÃO é chamado), não grava, não abre navegador e não
importa `limpezas_por_dia` (ele puxa flet e o Selenium). A regra do card antigo está copiada aqui e tem teste de igualdade.

Qualquer falha de leitura vira 503 `nao_consegui_ler`: nunca zero no lugar de dado não lido.
"""
import csv
import json
import logging
import os
import re
from datetime import datetime

from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as caso_aberto
from modulos.toxi.bot import arquivo_reports, estatisticas
from modulos.toxi.caminhos import raiz_dados, recurso
from modulos.toxi.resumo import categoria_do_status

log = logging.getLogger("app_unico.toxicidade_dia")

DIAS_VISIVEIS = 14                  # igual à lista "Limpezas por dia" antiga
GRUPO_REVISAO = "revisao"           # mesma regra do Caso aberto
_DATA_BR = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_HORA_ISO = re.compile(r"T(\d{2}:\d{2})")
_LIMPEZAS = [                       # o que nunca sai no texto de resultado e motivo
    (re.compile(r"(?:https?://|www\.)\S+"), "[link]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b7656119\d{10}\b"), "[steam]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "[ip]"),
]

_fontes = {"itens": None,           # () -> lista no formato de arquivo_reports.combinar; None = leitura real
           "ultimo": None}          # () -> dict da nuvem (último dia limpo) ou None sem conexão com a equipe


def definir_fontes(**fontes):
    """Liga uma fonte falsa (testes). Chave desconhecida é recusada. Sem fonte: leitura real, só leitura."""
    for chave, valor in fontes.items():
        if chave not in _fontes:
            raise ValueError("fonte desconhecida")
        _fontes[chave] = valor


# ------------------------------------------------------------------ leitura real (sem criar nada)
def _config_local() -> dict:
    try:
        with open(recurso("config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["arquivo_log_csv"]                            # chave obrigatória
        return cfg
    except (OSError, ValueError, KeyError, TypeError):
        raise ErroDeRota(503, "nao_consegui_ler") from None


def _pode_ler(caminho: str) -> None:
    """Arquivo que existe mas não abre é erro (não é lista vazia)."""
    with open(caminho, "rb"):
        pass


def _itens_reais() -> list:
    cfg = _config_local()
    # sem `storage.garantir_arquivo`: CSV ausente é "não consegui ler", não um arquivo novo criado aqui
    csv_path = os.path.join(raiz_dados(), cfg["arquivo_log_csv"])
    if not os.path.isfile(csv_path):
        raise ErroDeRota(503, "nao_consegui_ler")
    _pode_ler(csv_path)
    with open(csv_path, "r", newline="", encoding="utf-8-sig") as f:
        base = estatisticas.unificar(list(csv.DictReader(f)))
    arquivo = os.path.join(os.path.dirname(csv_path), arquivo_reports.NOME_ARQUIVO)
    arquivados = {}
    if os.path.isfile(arquivo):                           # ausente = nenhum report arquivado (válido)
        _pode_ler(arquivo)
        arquivados = arquivo_reports.carregar(cfg)
    return arquivo_reports.combinar(base.unicos, arquivados)


def _itens() -> list:
    fonte = _fontes["itens"] or _itens_reais
    try:
        return list(fonte())
    except ErroDeRota:
        raise
    except Exception as e:                                # E2: só o tipo
        log.warning("leitura dos reports falhou (%s)", type(e).__name__)
        raise ErroDeRota(503, "nao_consegui_ler") from None


# ------------------------------------------------------------------ regras (cópias puras de limpezas_por_dia)
def _data(texto):
    try:
        return datetime.strptime(str(texto or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def _status(item):
    """(texto do card, motivo) como o card antigo mostra. Igual a limpezas_por_dia.status_do_item."""
    grupo = item.get("grupo")
    resultado = str(item.get("resultado") or "")
    motivo = str(item.get("motivo") or "")
    if grupo == "aprovados":
        return "válido ✅", motivo
    if grupo == "hack":
        return ("Inválido - Hack/Smurf ❌" if "smurf" in resultado.lower() else "Inválido - Hack ❌"), motivo
    if grupo == "smurf":
        return "Inválido - Smurf ❌", motivo
    if grupo == "revisao":
        return "Revisão Manual ⚠️", motivo
    if "erro de leitura" in resultado.lower():
        return "Erro de leitura", motivo
    if "cancelad" in resultado.lower():                  # não foi gravado: nem válido nem inválido
        return "Cancelado 🛑", motivo
    original = str((item.get("registro") or {}).get("duplicado_de") or "").strip() or str(item.get("duplicado_de") or "")
    detalhe = f"Duplicado do #{original}" if original else resultado
    return "inválido ❌", " · ".join(x for x in (detalhe, motivo) if x)


def _dias(itens, limite=DIAS_VISIVEIS):
    contagem = {}
    for item in itens:
        d = _data(item.get("data_report"))
        if d:
            contagem[d] = contagem.get(d, 0) + 1
    return [(d.strftime("%d/%m/%Y"), n) for d, n in sorted(contagem.items(), reverse=True)[:limite]]


def _do_dia(itens, data):
    escolhidos = [i for i in itens if str(i.get("data_report") or "")[:10] == data]
    return sorted(escolhidos, key=lambda i: int(i["id"]) if str(i.get("id", "")).isdigit() else 0)


def _limpo(texto) -> str:
    texto = str(texto or "")
    for padrao, troca in _LIMPEZAS:
        texto = padrao.sub(troca, texto)
    return texto


def _hora(ordem) -> str:
    """Hora do último tratamento: vem de datetime (CSV) ou do texto ISO (arquivo). Sem hora = ''."""
    instante = ordem[1] if isinstance(ordem, (tuple, list)) and len(ordem) > 1 else None
    if isinstance(instante, datetime):
        return instante.strftime("%H:%M")
    m = _HORA_ISO.search(str(instante or ""))
    return m.group(1) if m else ""


# ------------------------------------------------------------------ rotas
def _so_campos(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def dias(params: dict) -> dict:
    _so_campos(params, set())
    return {"dias": [{"data": d, "quantidade": n} for d, n in _dias(_itens())]}


def _reporte(item) -> dict:
    status, motivo = _status(item)
    categoria = "erro" if status.startswith("Cancelado") else categoria_do_status(status)
    em_revisao = item.get("grupo") == GRUPO_REVISAO
    return {
        "numero": str(item.get("id", "")),
        "resultado": _limpo(item.get("resultado")),
        "grupo": str(item.get("grupo", "")),
        "categoria": categoria,
        "situacao": status,
        "motivo": _limpo(motivo),
        "hora": _hora(item.get("ordem")),
        "em_revisao": em_revisao,
        "caso": caso_aberto._visao(item)["caso"] if em_revisao else None,
    }


def dia(params: dict) -> dict:
    _so_campos(params, {"data"})
    data = params["data"]
    if not isinstance(data, str) or not _DATA_BR.match(data) or _data(data) is None:
        raise ErroDeRota(400, "data_invalida")
    reports = [_reporte(i) for i in _do_dia(_itens(), data)]
    por_categoria: dict = {}
    for r in reports:
        por_categoria[r["categoria"]] = por_categoria.get(r["categoria"], 0) + 1
    return {"data": data,
            "contagens": {"total": len(reports), "revisao": sum(1 for r in reports if r["em_revisao"]),
                          "por_categoria": por_categoria},
            "reports": reports}


# até 07/12 a falha do robô era salva como revisão manual: essas continuam pendentes e não são julgamento
_FALHA_DO_ROBO = ("Ao ler o report:", "Ao gravar o Inválido:", "Erro ao ler:", "Erro ao gravar:")


def _etiqueta(item) -> str:
    porque = str((item.get("registro") or {}).get("porque_revisao") or "")
    if "IA achou" in porque:
        return "IA achou toxicidade"
    if "Drive" in porque:
        return "Drive não conferido"
    return _limpo(porque)[:60] or "Motivo não guardado"


def fila(params: dict) -> dict:
    _so_campos(params, set())
    casos = []
    for item in _itens():
        if item.get("grupo") != GRUPO_REVISAO or str(item.get("motivo") or "").startswith(_FALHA_DO_ROBO):
            continue
        visao = caso_aberto._visao(item)                  # mesma visão do Caso aberto (id, estado e letras)
        casos.append({**visao, "data": str(item.get("data_report") or ""), "etiqueta": _etiqueta(item)})
    # mais recente primeiro (data do report, depois número), sem depender da ordem da fonte
    casos.sort(key=lambda c: (_data(c["data"]) or datetime.min.date(), int(c["numero"]) if c["numero"].isdigit() else 0),
               reverse=True)
    return {"casos": casos}


def _ultimo_real():
    from toxigarga_core.history import conexao        # import só aqui: a seção não carrega a nuvem para ler reports
    cliente = conexao.cliente_equipe()                 # None se o PC não está conectado à equipe
    return None if cliente is None else cliente.ultimo_dia_limpo()


def _eh_limite(erro: Exception) -> bool:
    from toxigarga_core.history.equipe import LimiteExcedido
    return isinstance(erro, LimiteExcedido)


def _data_br(iso):
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return None


def _quando_br(texto):
    try:
        return datetime.fromisoformat(str(texto)).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return None


def ultimo(params: dict) -> dict:
    """Último dia limpo da equipe, lido da nuvem (B1). Sem conexão: 409. Falha de leitura: 503. Nunca 'não limpo' no
    lugar de uma falha: "limpo: false" só quando a nuvem respondeu que não há limpeza completa."""
    _so_campos(params, set())
    fonte = _fontes["ultimo"] or _ultimo_real
    try:
        r = fonte()
    except ErroDeRota:
        raise
    except Exception as e:                              # E2: só o tipo
        if _eh_limite(e):
            raise ErroDeRota(503, "limite_de_leituras") from None
        from toxigarga_core.history.erros import ErroEnvio
        detalhe = str(e)[:90] if isinstance(e, ErroEnvio) else ""      # só a frase do servidor (status HTTP ou código de erro)
        log.warning("último dia limpo indisponível (%s) %s", type(e).__name__, detalhe)
        if detalhe.startswith("HTTP 404"):               # o banco da equipe ainda não tem a função (migration 0007)
            raise ErroDeRota(409, "sem_ultimo_dia") from None   # não é falha do app: a tela só não mostra a linha
        raise ErroDeRota(503, "nao_consegui_ler") from None
    if r is None:
        raise ErroDeRota(409, "equipe_nao_conectada")
    if not isinstance(r, dict) or not isinstance(r.get("limpo"), bool):
        raise ErroDeRota(503, "nao_consegui_ler")
    if not r["limpo"]:
        return {"limpo": False, "dia": None, "por": "", "quando": None}
    dia_br = _data_br(r.get("dia"))
    if dia_br is None:
        raise ErroDeRota(503, "nao_consegui_ler")
    por = " ".join(str(r.get("por") or "").split())[:80]
    return {"limpo": True, "dia": dia_br, "por": por, "quando": _quando_br(r.get("quando"))}


def detalhe(params: dict) -> dict:
    """Um report, só no clique: o que foi enviado como prova e por que o robô não decidiu. Registro antigo traz só o que tem."""
    numero = _so_campos(params, {"numero"})["numero"]
    if not isinstance(numero, str) or not re.fullmatch(r"\d{1,12}", numero):
        raise ErroDeRota(400, "campos_invalidos")
    from app_unico.secoes.limpar_toxi import api as limpeza
    ficha = limpeza.ficha_lida(numero)
    if ficha is None:
        item = next((i for i in _itens() if str(i.get("id")) == numero), None)
        if item is None:
            raise ErroDeRota(404, "nao_encontrado")
        registro = item.get("registro") or {}
        ficha = {"provas": registro.get("provas") or " ".join(item.get("links") or []), "porque": registro.get("porque_revisao")}
    return {"numero": numero, "provas": str(ficha.get("provas") or "")[:2000], "porque": str(ficha.get("porque") or "")[:300]}


ROTAS_LER = {"dias": dias, "dia": dia, "fila": fila, "ultimo": ultimo, "detalhe": detalhe}
ROTAS_AGIR = {}      # passo B: nenhuma ação real aqui
