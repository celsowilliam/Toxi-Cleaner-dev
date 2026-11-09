"""Reports limpos compartilhados pela equipe (Histórico > Limpezas por dia), quase em tempo real.

Cada PC conectado à equipe envia, em segundo plano, o mínimo de cada report que limpou (número, dia reportado, grupo,
resultado, motivo curto e o original, se for duplicado) e baixa o que os outros limparam. Nada de descrição, provas,
texto da página ou dados de jogadores. Sem conexão com a equipe ou sem internet, nada acontece e o robô nunca espera:
o que não foi enviado fica marcado como pendente e sai na próxima volta (o arquivo local é a fonte).
"""
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timedelta

log = logging.getLogger("toxi.reports_equipe")

GRUPOS = {"aprovados", "smurf", "sem_prova", "hack", "link", "duplicado", "revisao", "outros"}
LOTE = 200
DIAS_ENVIO = 119            # o servidor aceita 120 dias (horário de Brasília): um dia de folga para o relógio do PC
DIAS_LEITURA = 60
INTERVALO_SEG = 60          # volta de sincronização; um report recém-limpo antecipa a volta (avisar)
MINIMO_SEG = 20             # nunca menos que isto entre voltas: a leitura tem limite por hora para a equipe toda
NOME_ESTADO = "reports_enviados.json"
FUSO = "-03:00"             # horário de Brasília (sem horário de verão desde 2019)

_cache = {"itens": []}
_acordar = threading.Event()
_thread = {"t": None}
_trava_estado = threading.Lock()


def _hoje():
    return date.today()


def _data(texto):
    try:
        return datetime.strptime(str(texto or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def _limpo_em(item):
    """Quando o report foi limpo, com fuso: do arquivo (salvo_em) ou, nos reports antigos, do CSV."""
    registro = item.get("registro") or {}
    bruto = registro.get("salvo_em")
    if not bruto:
        ordem = item.get("ordem") or (None, None)
        bruto = ordem[1].isoformat(timespec="seconds") if isinstance(ordem[1], datetime) else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", str(bruto)):
        return ""
    return f"{bruto}{FUSO}"


def para_nuvem(item, hoje=None):
    """Item da lista local -> linha para o servidor, ou None se não dá para enviar (sem data, grupo desconhecido...)."""
    hoje = hoje or _hoje()
    rid = str(item.get("id") or "")
    dia = _data(item.get("data_report"))
    grupo = item.get("grupo")
    limpo_em = _limpo_em(item)
    if not re.fullmatch(r"\d{1,12}", rid) or dia is None or grupo not in GRUPOS or not limpo_em:
        return None
    if dia < hoje - timedelta(days=DIAS_ENVIO) or dia > hoje + timedelta(days=1):
        return None
    original = re.sub(r"\D", "", str((item.get("registro") or {}).get("duplicado_de") or ""))[:12]
    return {"report_id": rid, "dia": dia.isoformat(), "grupo": grupo, "resultado": str(item.get("resultado") or "")[:60],
            "motivo": str(item.get("motivo") or "")[:200], "duplicado_de": original, "limpo_em": limpo_em}


def da_nuvem(linha):
    """Linha do servidor -> item no formato da lista local (sem detalhes: eles ficam só no PC que limpou)."""
    try:
        dia = date.fromisoformat(str(linha["dia"])[:10]).strftime("%d/%m/%Y")
    except (KeyError, ValueError):
        return None
    return {"id": str(linha.get("report_id") or ""), "grupo": linha.get("grupo"), "resultado": linha.get("resultado") or "",
            "motivo": linha.get("motivo") or "", "data_report": dia, "staff": linha.get("limpo_por_nome") or "",
            "links": [], "detalhes": False, "registro": None, "duplicado_de": linha.get("duplicado_de") or "",
            "nuvem": True}


def juntar(locais, nuvem):
    """Os reports deste PC (com detalhes) e, dos outros PCs, os que não estão aqui."""
    ids = {str(i.get("id")) for i in locais}
    return list(locais) + [i for i in nuvem if i and i.get("id") and i["id"] not in ids]


def itens_da_nuvem():
    return list(_cache["itens"])


# ------------------------------------------------------------------ envio
def _caminho_estado(config):
    from modulos.toxi.bot import arquivo_reports
    return os.path.join(os.path.dirname(arquivo_reports.caminho(config)), NOME_ESTADO)


def _ler_estado(config):
    try:
        with open(_caminho_estado(config), encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_estado(config, estado):
    caminho = _caminho_estado(config)
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False)
    os.replace(temporario, caminho)


def pendentes(itens, enviados, hoje=None):
    """Linhas ainda não enviadas (ou que mudaram desde o último envio)."""
    saida = []
    for item in itens:
        linha = para_nuvem(item, hoje)
        if linha and enviados.get(linha["report_id"]) != linha["limpo_em"]:
            saida.append(linha)
    return saida


def _itens_locais(config):
    from modulos.toxi.bot import arquivo_reports, estatisticas
    return arquivo_reports.combinar(estatisticas.carregar(config).unicos, arquivo_reports.carregar(config))


def sincronizar(config, cliente, carregar_itens=None, hoje=None):
    """Envia os pendentes em lotes e baixa o que a equipe limpou. Devolve quantos reports foram enviados."""
    enviados_agora = 0
    with _trava_estado:
        estado = _ler_estado(config)
        fila = pendentes((carregar_itens or (lambda: _itens_locais(config)))(), estado, hoje)
        for i in range(0, len(fila), LOTE):
            lote = fila[i:i + LOTE]
            cliente.registrar_reports(lote)
            estado.update({linha["report_id"]: linha["limpo_em"] for linha in lote})
            _gravar_estado(config, estado)      # a cada lote: se cair no meio, o que já foi não é reenviado
            enviados_agora += len(lote)
    hoje = hoje or _hoje()
    linhas = cliente.ler_reports(hoje - timedelta(days=DIAS_LEITURA), hoje + timedelta(days=1))
    _cache["itens"] = [i for i in (da_nuvem(l) for l in linhas) if i]
    return enviados_agora


def avisar():
    """Um report acabou de ser limpo: antecipa a próxima volta (não bloqueia o robô)."""
    _acordar.set()


def _cliente_padrao():
    from toxigarga_core.history import conexao
    return conexao.cliente_equipe()


def iniciar(config, ao_atualizar=None, criar_cliente=None):
    """Liga a sincronização em segundo plano (uma só por app). Sem equipe conectada, cada volta não faz nada."""
    if _thread["t"] is not None and _thread["t"].is_alive():
        return _thread["t"]
    criar_cliente = criar_cliente or _cliente_padrao

    def _assinatura():
        """Tamanho e data dos arquivos locais: sem mudança, a volta só baixa o que a equipe limpou."""
        from modulos.toxi.bot import arquivo_reports
        partes = []
        for caminho in (arquivo_reports.caminho(config), config.get("arquivo_log_csv") or ""):
            try:
                st = os.stat(caminho)
                partes.append((st.st_size, st.st_mtime))
            except OSError:
                partes.append(None)
        return tuple(partes)

    def _laco():
        _acordar.wait(5)
        ultima = None
        while True:
            _acordar.clear()
            try:
                cliente = criar_cliente()
                if cliente is not None:
                    agora = _assinatura()
                    n = sincronizar(config, cliente, carregar_itens=None if agora != ultima else (lambda: []))
                    ultima = agora
                    if n:
                        log.info("Reports enviados para a equipe: %d", n)
                    if ao_atualizar:
                        ao_atualizar()
            except Exception as e:      # sem internet, limite, servidor fora: tenta na próxima volta
                log.warning("Sincronização dos reports com a equipe falhou (%s)", type(e).__name__)
            time.sleep(MINIMO_SEG)
            _acordar.wait(INTERVALO_SEG - MINIMO_SEG)

    _thread["t"] = threading.Thread(target=_laco, daemon=True, name="toxi-reports-equipe")
    _thread["t"].start()
    return _thread["t"]
