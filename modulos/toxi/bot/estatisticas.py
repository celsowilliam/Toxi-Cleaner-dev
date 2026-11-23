"""Estatísticas do Histórico GC: cada REPORT conta UMA vez, não importa quantas rodadas o robô fez.

Fonte: logs/processed_reports.csv (uma linha por report processado em cada rodada). Regras:

1. Chave única = ID do report (`report_numero`, só dígitos). Rodadas repetidas do mesmo ID não somam.
2. STATUS = o da linha mais RECENTE do ID. Motivo: o último veredito é o estado atual do report
   (ex.: caiu em "Revisão manual" numa rodada e foi validado na seguinte).
3. DATA = o dia em que o REPORTE foi feito (coluna `data_report`, DD/MM/AAAA). Reportes dos dias 5 e 6
   tratados no dia 10 contam nos dias 5 e 6, não acumulam no dia 10. Só há fallback para o dia em que o ID foi
   tratado pela PRIMEIRA vez (o `timestamp` do CSV, hora local) quando a linha não tem `data_report` legível
   (dados antigos); esses casos ficam contados em `Base.sem_data_report`. Refazer o mesmo report depois não
   pode inflar um dia nem puxá-lo para outro dia.
4. IDs de teste são ignorados: IDs com menos de 4 dígitos (os reports reais da GC têm 6). O CSV atual tem dois
   deles (301 e 302, com link fictício) que respondiam por ~30% das linhas.
5. Categorias: o `resultado` gravado mudou de formato ao longo das versões ("válido ✅", "Válido", "inválido ❌",
   "Inválido - Hack/Smurf ❌", "Revisão Manual ⚠️"...). Aqui ele é normalizado (sem acento/emoji/caixa) e
   mapeado; "Outros" fica só com o que não tem motivo específico (ex.: "inválido" sem detalhe, "cancelado").
"""
from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from modulos.toxi.bot import storage

# (chave, rótulo, o que entra). A ordem é a da pilha de cada barra (de baixo para cima) e a dos chips.
GRUPOS: List[Tuple[str, str, str]] = [
    ("aprovados", "Aprovados", "Reports válidos"),
    ("smurf", "Smurf", "Smurf sem toxicidade"),
    ("sem_prova", "Sem prova", "Sem prova ou sem descrição"),
    ("hack", "Hack", "Hack ou Hack/Smurf"),
    ("link", "Link inválido ou sem acesso", "Provas com link inválido ou sem acesso"),
    ("duplicado", "Duplicado", "Report repetido de outro"),
    ("revisao", "Revisão manual", "Pendente de revisão humana"),
    ("outros", "Outros", "Invalidado sem motivo específico, cancelado e o que não classifica"),
]
CHAVES = [g[0] for g in GRUPOS]

PERIODOS = [
    ("dia", "Dia"),
    ("semana", "Semana"),
    ("mes", "Mês"),
    ("trimestre", "Últimos 3 meses"),
    ("ano", "Ano"),
]

MIN_DIGITOS_ID_REAL = 4   # abaixo disso o ID é de teste (os reais têm 6 dígitos)


def _norm(texto: Any) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z/ ]", " ", t)).strip()


def normalizar_grupo(resultado: Any) -> str:
    """Resultado gravado no CSV (qualquer versão do app) -> chave de grupo."""
    n = _norm(resultado)
    if "hack" in n:
        return "hack"
    if "smurf" in n:
        return "smurf"
    if "sem prova" in n:
        return "sem_prova"
    if "link" in n:
        return "link"
    if "duplicad" in n:
        return "duplicado"
    if "revisao" in n:
        return "revisao"
    if n.startswith("valido"):
        return "aprovados"
    return "outros"


@dataclass(frozen=True)
class ReportUnico:
    id: str
    grupo: str
    resultado: str           # texto original da linha mais recente
    primeira: datetime       # 1ª vez tratado (hora local)
    ultima: datetime         # linha mais recente
    rodadas: int             # quantas linhas o CSV tem desse ID
    mudou: bool              # o resultado mudou entre rodadas
    data_report: Optional[date] = None   # dia em que o reporte foi feito; None = dado antigo sem a data
    staff: str = ""          # quem tratou (linha mais recente)
    motivo: str = ""         # motivo/tags gravados na linha mais recente
    links: tuple = ()        # links de prova encontrados (linha mais recente)


@dataclass
class Base:
    unicos: List[ReportUnico]
    linhas: int = 0
    linhas_invalidas: int = 0
    linhas_de_teste: int = 0
    ids_de_teste: int = 0
    sem_data_report: int = 0     # reports únicos sem data do reporte (usam a data de tratamento)


def _parse_ts(texto: Any) -> Optional[datetime]:
    try:
        return datetime.strptime(str(texto).strip()[:19], "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return None


def _parse_data_report(texto: Any) -> Optional[date]:
    try:
        return datetime.strptime(str(texto).strip()[:10], "%d/%m/%Y").date()
    except (ValueError, TypeError):
        return None


def ler_csv(config) -> List[Dict[str, str]]:
    path = storage.garantir_arquivo(config)
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def unificar(registros: Iterable[Dict[str, Any]], ignorar_teste: bool = True) -> Base:
    """Colapsa as linhas do CSV em um `ReportUnico` por ID (regras no topo do módulo)."""
    por_id: Dict[str, List[Tuple[Any, ...]]] = {}
    base = Base(unicos=[])
    ids_teste = set()
    for ordem, r in enumerate(registros):
        base.linhas += 1
        rid = re.sub(r"\D", "", str(r.get("report_numero", "")))
        ts = _parse_ts(r.get("timestamp"))
        if not rid or ts is None:
            base.linhas_invalidas += 1
            continue
        if ignorar_teste and len(rid) < MIN_DIGITOS_ID_REAL:
            base.linhas_de_teste += 1
            ids_teste.add(rid)
            continue
        por_id.setdefault(rid, []).append((ts, ordem, str(r.get("resultado", "")), _parse_data_report(r.get("data_report")),
                                           str(r.get("staff", "") or ""), str(r.get("motivo", "") or ""),
                                           tuple(l.strip() for l in str(r.get("links_encontrados", "") or "").split(" | ") if l.strip())))
    base.ids_de_teste = len(ids_teste)
    for rid, linhas in por_id.items():
        linhas.sort(key=lambda x: (x[0], x[1]))          # cronológico; empate: ordem do arquivo
        primeira, ultima = linhas[0][0], linhas[-1][0]
        resultado = linhas[-1][2]
        # data do reporte: a da linha mais recente que a tem legível (o mesmo ID não muda de dia)
        data_rep = next((l[3] for l in reversed(linhas) if l[3] is not None), None)
        if data_rep is None:
            base.sem_data_report += 1
        base.unicos.append(ReportUnico(
            id=rid, grupo=normalizar_grupo(resultado), resultado=resultado, primeira=primeira, ultima=ultima, data_report=data_rep,
            staff=linhas[-1][4], motivo=linhas[-1][5], links=linhas[-1][6],
            rodadas=len(linhas), mudou=len({normalizar_grupo(l[2]) for l in linhas}) > 1))
    base.unicos.sort(key=lambda u: (u.primeira, u.id))
    return base


def carregar(config, ignorar_teste: bool = True) -> Base:
    return unificar(ler_csv(config), ignorar_teste=ignorar_teste)


def auditoria(registros: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Números para explicar de onde vêm os totais (sem nicks nem links)."""
    todas = unificar(registros, ignorar_teste=False)
    reais = unificar(registros, ignorar_teste=True)
    return {
        "linhas": todas.linhas, "linhas_invalidas": todas.linhas_invalidas,
        "ids_unicos": len(todas.unicos), "ids_unicos_reais": len(reais.unicos),
        "linhas_extras_repetidas": todas.linhas - todas.linhas_invalidas - len(todas.unicos),
        "ids_de_teste": reais.ids_de_teste, "linhas_de_teste": reais.linhas_de_teste,
        "ids_em_varios_dias": sum(1 for u in reais.unicos if u.primeira.date() != u.ultima.date()),
        "ids_com_status_mudado": sum(1 for u in reais.unicos if u.mudou),
    }


def _janela(periodo: str, hoje: date):
    """(chaves, rótulos, função que mapeia o instante de 1ª vez -> chave|None)."""
    if periodo == "dia":
        chaves = list(range(24))
        rotulos = [f"{h:02d}h" for h in range(24)]
        return chaves, rotulos, lambda ts: ts.hour if ts.date() == hoje else None
    if periodo in ("semana", "mes"):
        dias = [hoje - timedelta(days=i) for i in range(6 if periodo == "semana" else 29, -1, -1)]
        return dias, [d.strftime("%d/%m") for d in dias], lambda ts: ts.date()
    if periodo == "trimestre":
        inicio = hoje - timedelta(days=89)
        chaves = list(range(13))
        rotulos = [(inicio + timedelta(days=7 * i)).strftime("%d/%m") for i in range(13)]

        def chave(ts):
            delta = (ts.date() - inicio).days
            return delta // 7 if 0 <= delta < 91 else None
        return chaves, rotulos, chave
    meses = []
    ano, mes = hoje.year, hoje.month
    for _ in range(12):
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            mes, ano = 12, ano - 1
    meses.reverse()
    return meses, [f"{m:02d}/{str(a)[2:]}" for a, m in meses], lambda ts: (ts.year, ts.month)


def serie_periodo(unicos: Sequence[ReportUnico], periodo: str = "mes",
                  hoje: Optional[date] = None) -> List[Tuple[str, Dict[str, int]]]:
    """[(rótulo, {grupo: qtd})] do mais antigo ao mais recente; cada report cai na barra do dia em que o REPORTE
    foi feito (fallback: 1ª vez tratado). Na visão "dia" (barras por hora) a hora é a do tratamento."""
    hoje = hoje or datetime.now().date()
    chaves, rotulos, mapear = _janela(periodo, hoje)
    serie = {c: {g: 0 for g in CHAVES} for c in chaves}
    for u in unicos:
        ref = datetime.combine(u.data_report, u.primeira.time()) if u.data_report else u.primeira
        c = mapear(ref)
        if c in serie:
            serie[c][u.grupo] += 1
    return [(rot, serie[c]) for c, rot in zip(chaves, rotulos)]


def resumo_serie(serie: Sequence[Tuple[str, Dict[str, int]]], visiveis: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """KPIs do cabeçalho, sempre derivados dos reports ÚNICOS da série. Total, média e % de aprovados valem para
    todos os grupos; o pico e as barras respeitam os grupos ligados nos chips (`visiveis`)."""
    visiveis = set(CHAVES if visiveis is None else visiveis)
    por_grupo = {g: 0 for g in CHAVES}
    barras = []
    for rotulo, grupos in serie:
        valores = {}
        for g in CHAVES:
            v = int(grupos.get(g, 0))
            por_grupo[g] += v
            valores[g] = v if g in visiveis else 0
        barras.append((rotulo, valores, sum(valores.values())))
    total = sum(por_grupo.values())
    n = len(barras)
    pico_rotulo, pico_valor = max(((r, t) for r, _v, t in barras), key=lambda x: x[1], default=("—", 0))
    # PASSARAM = aprovados + revisão manual. O robô não invalidou a revisão manual: ela segue para a staff, então conta
    # como válida. As barras continuam separando os dois grupos; "aprovados" segue sendo só o grupo puro.
    passaram = por_grupo["aprovados"] + por_grupo["revisao"]
    return {
        "total": total, "media": (total / n if n else 0.0), "pico_valor": pico_valor, "pico_rotulo": pico_rotulo,
        "por_grupo": por_grupo, "aprovados": por_grupo["aprovados"],
        "passaram": passaram, "em_revisao": por_grupo["revisao"],
        "pct_aprovados": round(passaram * 100 / total) if total else 0,
        "maximo": max([t for _r, _v, t in barras] + [1]), "barras": barras,
    }
