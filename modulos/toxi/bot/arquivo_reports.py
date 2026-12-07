"""Arquivo permanente dos reports limpos: cada report que o robô trata fica salvo COM os dados, para abrir depois.

O CSV `processed_reports.csv` guarda só o resumo (número, data, resultado, motivo, links) e alimenta os gráficos. Aqui
fica o resto, em `reports_arquivo.jsonl` (uma linha JSON por report tratado, ao lado do CSV, na pasta de logs):
tipo e modo do report, reportante, partida, reportado(s) com nick, descrição completa, provas, de quem é duplicado e o
TEXTO COMPLETO da página (para reprocessar/analisar depois sem reabrir a GC). Não guarda e-mail do reportante.

- só acrescenta linhas (nada é reescrito); se o mesmo report for tratado de novo, vale a linha mais recente;
- leitura tolerante: linha quebrada é ignorada, arquivo ausente = vazio;
- `combinar` junta o arquivo com o CSV: reports limpos antes deste arquivo existir aparecem só com o resumo.
"""
import json
import os
import re
import threading
from datetime import datetime

from modulos.toxi.bot import estatisticas, storage

NOME_ARQUIVO = "reports_arquivo.jsonl"
LIMITE_CORPO = 30000        # caracteres do texto da página guardados por report
LIMITE_DESCRICAO = 8000
_lock = threading.Lock()


def caminho(config):
    """Mesma pasta do CSV de histórico."""
    return os.path.join(os.path.dirname(storage._log_path(config)), NOME_ARQUIVO)


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _sem_email(texto):
    """E-mails (do reportante, por ex.) não vão para o arquivo: viram ***@***."""
    return _EMAIL.sub("***@***", texto or "")


def _links(texto):
    return re.findall(r"https?://\S+|(?:www\.)?[\w.-]+\.\w{2,}/\S+", texto or "")


def montar_registro(numero, resultado, categoria, motivo, links, data_report, staff, dados=None, corpo=""):
    """Dict pronto para gravar. `dados` = o que o scraper leu; `corpo` = texto da página do report (opcional)."""
    from modulos.toxi import analise_report

    dados = dados or {}
    extraidos = {}
    if corpo:
        try:
            extraidos = analise_report.extrair_dados_report(corpo)
        except Exception:
            extraidos = {}
    provas = _sem_email(dados.get("texto_provas") or extraidos.get("provas") or "")
    descricao = _sem_email(dados.get("descricao_completa") or extraidos.get("descricao") or "")
    corpo = _sem_email(corpo)
    return {
        "id": re.sub(r"\D", "", str(numero)),
        "salvo_em": datetime.now().isoformat(timespec="seconds"),
        "data_report": str(data_report or ""),
        "staff": str(staff or ""),
        "resultado": str(resultado or ""),
        "grupo": estatisticas.normalizar_grupo(resultado),
        "categoria": str(categoria or ""),
        "motivo": str(motivo or ""),
        "porque_revisao": str(dados.get("porque_revisao") or "")[:200],
        "links": list(links or []) or _links(provas),
        "tipo_report": extraidos.get("tipo_report", ""),
        "modo_jogo": extraidos.get("modo_jogo", ""),
        "reportante": extraidos.get("perfil_reportante") or dados.get("id_reportante", ""),
        "partida": dados.get("id_partida") or extraidos.get("id_partida", ""),
        "jogadores": extraidos.get("jogadores") or ([{"id": "", "nick": dados["nick_reportado"]}] if dados.get("nick_reportado") else []),
        "duplicado_de": str(dados.get("id_original") or ""),
        "duplicado_motivo": str(dados.get("motivo_duplicado") or "") if dados.get("id_original") else "",
        "provas": provas,
        "descricao": descricao[:LIMITE_DESCRICAO],
        "corpo": (corpo or "")[:LIMITE_CORPO],
    }


def salvar(config, registro):
    """Acrescenta o registro ao arquivo (thread-safe). Devolve True se gravou."""
    if not registro.get("id"):
        return False
    linha = json.dumps(registro, ensure_ascii=False)
    with _lock:
        with open(caminho(config), "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    return True


def carregar(config):
    """{id: registro mais recente}. Linhas quebradas são ignoradas; sem arquivo = vazio."""
    saida = {}
    try:
        with open(caminho(config), "r", encoding="utf-8") as f:
            for linha in f:
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    r = json.loads(linha)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("id"):
                    saida[r["id"]] = r          # a linha mais recente do mesmo report vale
    except OSError:
        pass
    return saida


def combinar(unicos, arquivados):
    """Lista para a tela: um item por report (CSV + arquivo), mais novo primeiro.
    Cada item: dict(id, grupo, resultado, data_report, staff, motivo, links, detalhes(bool), registro(dict|None))."""
    itens = {}
    for u in unicos:
        itens[u.id] = {"id": u.id, "grupo": u.grupo, "resultado": u.resultado,
                       "data_report": u.data_report.strftime("%d/%m/%Y") if u.data_report else u.primeira.strftime("%d/%m/%Y"),
                       "ordem": (u.data_report or u.primeira.date(), u.ultima), "staff": u.staff, "motivo": u.motivo,
                       "links": list(u.links),
                       "detalhes": False, "registro": None}
    for rid, r in arquivados.items():
        item = itens.setdefault(rid, {"id": rid, "ordem": (None, None), "registro": None})
        item.update({"grupo": r.get("grupo") or estatisticas.normalizar_grupo(r.get("resultado")),
                     "resultado": r.get("resultado", ""), "staff": r.get("staff", ""), "motivo": r.get("motivo", ""),
                     "links": r.get("links", []), "detalhes": True, "registro": r,
                     "data_report": r.get("data_report") or item.get("data_report", "")})
        if item["ordem"] == (None, None):
            item["ordem"] = (_data(r.get("data_report")), r.get("salvo_em", ""))
    lista = list(itens.values())
    lista.sort(key=lambda i: (_chave_ordem(i["ordem"]), int(i["id"]) if i["id"].isdigit() else 0), reverse=True)
    return lista


def _data(texto):
    try:
        return datetime.strptime(str(texto)[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def _chave_ordem(ordem):
    dia, instante = ordem
    return (dia.toordinal() if dia else 0, str(instante))
