"""Análise de report (Limpar Toxi): -REP, resultado sugerido e comentário. Lógica pura, sem robô nem interface.

Decisões do Celso (docs/analise_report_spec.md): nível N = Cartão N; o resultado é UM por report e o dropdown
da plataforma só vai até Cartão 3 (C4/C5 ficam em Cartão 3 e o comentário especifica); Ban é ação própria.
"""

BAN = "ban"
ALERTA = "alerta"
NADA = "nada"
NIVEIS = (1, 2, 3, 4, 5)
MAX_CARTAO_DROPDOWN = 3
MODO_DETALHADO = "detalhado"
MODO_COMPACTO = "compacto"

_REP_POR_NIVEL = {1: 15, 2: 15, 3: 30, 4: 45, 5: 45}


def rep_automatico(nivel):
    """-REP padrão do nível (editável pelo admin): C1/C2 = 15, C3 = 30, C4/C5 = 45."""
    if nivel not in _REP_POR_NIVEL:
        raise ValueError(f"Nível inválido: {nivel!r} (use 1 a 5)")
    return _REP_POR_NIVEL[nivel]


def _norm(acao):
    """Ação -> 'ban' | 'alerta' | 'nada' | int 1..5. Aceita 3, '3', 'C3'."""
    if isinstance(acao, str):
        a = acao.strip().lower()
        if a in (BAN, ALERTA, NADA):
            return a
        if a.startswith("c"):
            a = a[1:]
        acao = int(a) if a.isdigit() else acao
    if isinstance(acao, int) and not isinstance(acao, bool) and acao in NIVEIS:
        return acao
    raise ValueError(f"Ação inválida: {acao!r}")


def _peso(acao):
    """Maior punição primeiro: Ban > C5 > ... > C1 > alerta > nada."""
    if acao == BAN:
        return 100
    if acao == ALERTA:
        return 0
    if acao == NADA:
        return -1
    return acao


def _rotulo(acao):
    if acao == BAN:
        return "Ban"
    if isinstance(acao, int):
        return f"C{acao}"
    return acao


def resultado_sugerido(acoes):
    """Dropdown do resultado a partir das ações. None = sem punição/alerta (admin escolhe Inválido/Insuficiente)."""
    normas = [_norm(a) for a in acoes]
    if BAN in normas:
        return "Banido"
    niveis = [a for a in normas if isinstance(a, int)]
    if niveis:
        return f"Cartão {min(max(niveis), MAX_CARTAO_DROPDOWN)}"
    if ALERTA in normas:
        return "Alerta"
    return None


def _ordenar(jogadores):
    itens = [(str(j).strip(), _norm(a)) for j, a in jogadores]
    return sorted(itens, key=lambda it: -_peso(it[1]))  # estável: mantém a ordem informada dentro do mesmo valor


def _grupos(itens):
    grupos = []
    for jid, acao in itens:
        if grupos and grupos[-1][0] == acao:
            grupos[-1][1].append(jid)
        else:
            grupos.append((acao, [jid]))
    return grupos


def gerar_comentario(nome, jogadores, modo=MODO_DETALHADO):
    """`<nome> - <ação> no <id>, ...`. `jogadores` = lista de (id, ação) na ordem do report.

    Detalhado: cada jogador por extenso; o 'no' aparece no primeiro de cada valor
      (`Celso - C5 no 398232, C1 no 34893, C1 340934`).
    Compacto: lista o de maior valor e agrupa os demais; 'em todos' só se todos os restantes têm o mesmo valor
      (`Celso - C5 no 398232, C1 em todos`).
    """
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("Nome do admin é obrigatório")
    if modo not in (MODO_DETALHADO, MODO_COMPACTO):
        raise ValueError(f"Modo inválido: {modo!r}")
    itens = _ordenar(jogadores)
    if not itens:
        raise ValueError("Informe ao menos um jogador")
    if any(not jid for jid, _ in itens):
        raise ValueError("ID de jogador obrigatório")

    partes = []
    if modo == MODO_DETALHADO:
        for acao, ids in _grupos(itens):
            partes.append(f"{_rotulo(acao)} no {ids[0]}")
            partes.extend(f"{_rotulo(acao)} {jid}" for jid in ids[1:])
    else:
        topo, resto = itens[0], itens[1:]
        partes.append(f"{_rotulo(topo[1])} no {topo[0]}")
        grupos_resto = _grupos(resto)
        if len(grupos_resto) == 1 and len(resto) >= 2:
            partes.append(f"{_rotulo(grupos_resto[0][0])} em todos")
        else:
            for acao, ids in grupos_resto:
                partes.append(f"{_rotulo(acao)} no {ids[0]}" if len(ids) == 1
                              else f"{_rotulo(acao)} nos {', '.join(ids)}")
    return f"{nome} - {', '.join(partes)}"


def validar_envio(nome, comentario, report_id, jogadores):
    """Lista de problemas que impedem salvar (vazia = ok): nome, ID do report, jogadores e comentário."""
    erros = []
    nome = (nome or "").strip()
    comentario = (comentario or "").strip()
    if not nome:
        erros.append("Nome do admin é obrigatório")
    if not str(report_id or "").strip():
        erros.append("ID do report é obrigatório")
    if not jogadores:
        erros.append("Informe ao menos um jogador")
    elif any(not str(j).strip() for j, _ in jogadores):
        erros.append("ID de jogador obrigatório")
    if not comentario:
        erros.append("Comentário é obrigatório")
    elif nome and not comentario.startswith(nome):
        erros.append("O comentário deve começar com o nome do admin")
    return erros


# ---- Dados do report (texto da página cx.gamersclub.com.br/admin/toxicidade/analisar/<ID>) ----
import re

# (chave, rótulos aceitos) na ordem em que aparecem na página
_ROTULOS = (
    ("email_reportante", ("Email do Reportante", "E-mail do Reportante")),
    ("perfil_reportante", ("Perfil do Reportante",)),
    ("modo_jogo", ("Modo de Jogo",)),
    ("tipo_report", ("Tipo de Report",)),
    ("id_partida", ("Link da Partida",)),
    ("provas", ("Provas",)),
    ("descricao", ("Descrição do Report", "Descricao do Report")),
    ("jogadores", ("Jogadores reportados",)),
    ("_fim", ("Resultado da analise", "Resultado da análise")),
)
OBS_PROVA_REPORT = "report"
OBS_PROVA_OUTRA = "outra"
OBS_PROVA_AMBAS = "ambas"


def _achar(texto_baixo, rotulos, ini):
    achados = [(texto_baixo.find(r.lower(), ini), r) for r in rotulos]
    achados = [(p, r) for p, r in achados if p != -1]
    return min(achados) if achados else (-1, "")


def extrair_dados_report(texto):
    """Texto da página da análise -> dict com os campos do report. Campo ausente vem vazio (nunca inventado).

    Chaves: email_reportante, perfil_reportante, modo_jogo, tipo_report, id_partida, provas, descricao,
    jogadores (lista de {'id', 'nick'}). Os rótulos são procurados em sequência, na ordem da página.
    """
    texto = texto or ""
    baixo = texto.lower()
    achados, pos = [], 0
    for chave, rotulos in _ROTULOS:
        p, r = _achar(baixo, rotulos, pos)
        if p != -1:
            achados.append((chave, p, p + len(r)))
            pos = p + len(r)
    dados = {c: "" for c, _ in _ROTULOS if c != "_fim"}
    dados["jogadores"] = []
    for i, (chave, _, fim) in enumerate(achados):
        if chave == "_fim":
            continue
        proximo = achados[i + 1][1] if i + 1 < len(achados) else len(texto)
        bloco = texto[fim:proximo].strip().lstrip(":").strip()
        if chave == "jogadores":
            dados["jogadores"] = _jogadores(bloco)
        else:
            dados[chave] = bloco
    # a página costuma trazer só o ID do reportante; se vier "ID - nick", o nick fica à parte (só para identificar o report)
    primeira = (dados["perfil_reportante"].splitlines() or [""])[0]
    m_nick = re.match(r"\s*\d+\s*[-–:]\s*(\S.*)$", primeira)
    dados["nick_reportante"] = m_nick.group(1).strip() if m_nick else ""
    for chave in ("perfil_reportante", "id_partida"):
        m = re.search(r"\d+", dados[chave])
        dados[chave] = m.group(0) if m else ""
    for chave in ("modo_jogo", "tipo_report", "email_reportante"):
        dados[chave] = dados[chave].splitlines()[0].strip() if dados[chave] else ""
    # número do report que a página MOSTRA (pode não ser o que foi pedido: quem usa confere antes de agir)
    m_id = re.search(r"ANALISANDO REPORT ID\D{0,4}(\d+)", texto, re.IGNORECASE)
    dados["report_id_pagina"] = m_id.group(1) if m_id else ""
    return dados


def _jogadores(bloco):
    vistos, saida = set(), []
    achou = re.findall(r"Jogador:\s*(\d+)(?:\s*-\s*([^\n]+))?", bloco)
    pares = achou or [(n, "") for n in re.findall(r"\b\d{3,}\b", bloco)]
    for jid, nick in pares:
        if jid not in vistos:
            vistos.add(jid)
            saida.append({"id": jid, "nick": (nick or "").strip()})
    return saida


def montar_observacao(provas_report, descricao, reportantes, modo_prova=OBS_PROVA_REPORT, outra_prova=""):
    """Observação interna: `<link(s) da prova> - <o que foi falado> <IDs de quem reportou>` (tudo editável depois)."""
    if modo_prova not in (OBS_PROVA_REPORT, OBS_PROVA_OUTRA, OBS_PROVA_AMBAS):
        raise ValueError(f"Modo de prova inválido: {modo_prova!r}")
    report, outra = (provas_report or "").strip(), (outra_prova or "").strip()
    if modo_prova != OBS_PROVA_REPORT and not outra:
        raise ValueError("Informe o link da outra prova")
    provas = {OBS_PROVA_REPORT: [report], OBS_PROVA_OUTRA: [outra], OBS_PROVA_AMBAS: [report, outra]}[modo_prova]
    provas = " ".join(p for p in provas if p)
    if isinstance(reportantes, str):
        reportantes = [reportantes]
    ids = " ".join(str(r).strip() for r in reportantes or [] if str(r).strip())
    fala = " ".join((descricao or "").split())
    return " ".join(p for p in (f"{provas} -" if provas else "-", fala, ids) if p)


# ---- Aviso de dia limpo (só informa; nunca bloqueia o Analisar) ----
# "Limpo" = há registro de execução COMPLETA do nosso software (runlog) para o dia. Limpeza manual na
# plataforma ou em outro PC conta como "não limpo" (re-limpar é rápido e idempotente).
ESTADO_LIMPO = "limpo"
ESTADO_NAO_LIMPO = "nao_limpo"


def texto_aviso_dia(limpeza, data_str):
    """`limpeza` = (quem, quando) da última limpeza completa do dia, ou None. Sem autor não inventa nome."""
    if limpeza is None:
        return f"Dia {data_str} ainda NÃO foi limpo neste PC."
    quem, quando = limpeza
    por = f" por {quem}" if quem else " (autor não identificado)"
    return f"Dia {data_str} já foi limpo{por}" + (f" em {quando}." if quando else ".")


# ---- Links de prova (Copiar / Abrir) ----
_RE_LINK = re.compile(r"https?://\S+|www\.\S+|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+/\S*", re.IGNORECASE)


def extrair_links(texto):
    """Links do campo Provas, na ordem e sem repetir. Aceita com ou sem https:// (ex.: gamersclub.com.br/highlight/1)."""
    vistos, saida = set(), []
    for m in _RE_LINK.findall(texto or ""):
        link = m.rstrip(".,;)")
        if link and link.lower() not in vistos:
            vistos.add(link.lower())
            saida.append(link)
    return saida


def url_abrivel(link):
    """Link -> URL que o navegador abre (acrescenta https:// quando falta)."""
    link = (link or "").strip()
    return link if re.match(r"https?://", link, re.IGNORECASE) else f"https://{link.lstrip('/')}"
