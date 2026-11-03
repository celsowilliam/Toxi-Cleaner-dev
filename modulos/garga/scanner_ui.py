"""Tela do Scanner: cada conta é um CARTÃO separado (lado a lado, com respiro entre eles) e as linhas ficam alinhadas
entre os cartões por altura fixa. Em cima, os dados das contas; embaixo, só o que elas dividem (Windows, hardware ou
nome de PC), com a ÚLTIMA vez que cada conta usou.

Cores só onde importa: verde = item que aparece em mais de uma conta; vermelho = conta banida (motivo e data). O resto
é neutro, para comparar à mão. Nada aqui clica no site; os links só abrem o perfil no navegador.
"""
import flet as ft

from . import scanner_matriz as sm
from .styles import BG_CARD, BG_INPUT, BORDER_COLOR, C

COL_ROTULO = 300
COL_CONTA = 250
ESPACO_CARTOES = 18
PAD_CARTAO = 12
VERDE = C.GREEN_400
FUNDO_VERDE = C.with_opacity(0.18, C.GREEN_400)
VERMELHO = C.RED_400
FUNDO_VERMELHO = C.with_opacity(0.20, C.RED_500)
LINHA = ft.border.only(bottom=ft.BorderSide(1, C.with_opacity(0.55, BORDER_COLOR)))
FONTE_ID = "Consolas"
ALTURA_CABECALHO = 54
ALTURA_INFO = 34
ALTURA_PARTIDAS = 74
ALTURA_BAN = 50
ALTURA_ITEM = 54
LIMITE_LINHAS = 30
MESES_PARTIDAS = 3

ESTADO_PADRAO = {"filtro": "windows", "tudo": False, "ordem": "acesso"}
TITULOS = {"windows": "Windows", "hardware": "Hardware", "pc": "Nome do PC", "voz": "Voz"}
ALTURA_VOZ = 54


def _rot(texto, cor=C.WHITE54, size=12):
    return ft.Text(texto, size=size, color=cor)


def _valor(texto, dica=None, cor=C.WHITE):
    texto = str(texto) if texto not in (None, "", "-") else "—"
    return ft.Text(texto, size=13, color=cor if texto != "—" else C.WHITE38, selectable=True, max_lines=1,
                   overflow=ft.TextOverflow.ELLIPSIS, tooltip=dica or (texto if texto != "—" else None))


def _nick(p):
    return p.get("nick") if p.get("nick") not in (None, "", "-") else p.get("steam_id", "?")


def chave_conta(p):
    """Identifica a conta na matriz (Steam64, senão ID da GC): é o que guarda a ordem das colunas."""
    for campo in ("steam_id", "gc_id"):
        if p.get(campo) not in (None, "", sm.SEM):
            return str(p[campo])
    return str(p.get("nick") or "?")


def ordenar_colunas(contas, ordem):
    """Aplica a ordem escolhida pelo staff (lista de chaves). Conta fora da lista fica depois, na ordem de sempre."""
    pos = {c: i for i, c in enumerate(ordem or [])}
    return sorted(contas, key=lambda p: pos.get(chave_conta(p), len(pos)))


def mover_coluna(ordem, contas, origem, destino):
    """Nova ordem depois de soltar a coluna `origem` em cima da coluna `destino`: ela assume o lugar do destino."""
    chaves = [chave_conta(p) for p in ordenar_colunas(contas, ordem)]
    if origem == destino or origem not in chaves or destino not in chaves:
        return chaves
    alvo = chaves.index(destino)
    chaves.remove(origem)
    chaves.insert(alvo, origem)
    return chaves


def _url_perfil(p):
    return f"https://gamersclub.com.br/player/{p['gc_id']}" if p.get("gc_id") not in (None, "", sm.SEM) else None


def _celula(conteudo, altura, fundo=None, centro=False, dica=None):
    """Uma célula de altura fixa: é isso que mantém as linhas alinhadas entre os cartões."""
    return ft.Container(content=conteudo, height=altura, bgcolor=fundo, border=LINHA, tooltip=dica,
                        padding=ft.padding.symmetric(horizontal=4), alignment=ft.alignment.center if centro else ft.alignment.center_left)


def _tabela(cabecalhos, linhas, bordas_vermelhas=None, envolver=None):
    """`cabecalhos` = um controle por conta; `linhas` = [(rótulo, altura, [célula por conta])].
    Rótulos à esquerda e um cartão por conta, todos com as mesmas alturas de linha."""
    bordas_vermelhas = bordas_vermelhas or [False] * len(cabecalhos)
    rotulos = ft.Column([ft.Container(height=ALTURA_CABECALHO),
                         *[ft.Container(content=r, height=h, alignment=ft.alignment.center_left) for r, h, _ in linhas]],
                        spacing=0, width=COL_ROTULO)
    cartoes = []
    altura = ALTURA_CABECALHO + sum(h for _, h, _ in linhas)
    for i, cab in enumerate(cabecalhos):
        cartao = ft.Container(
            content=ft.Column([ft.Container(content=cab, height=ALTURA_CABECALHO, alignment=ft.alignment.center_left),
                               *[celulas[i] for _, _, celulas in linhas]], spacing=0),
            width=COL_CONTA, bgcolor=BG_CARD, border_radius=14, padding=ft.padding.symmetric(horizontal=PAD_CARTAO),
            border=ft.border.all(1, VERMELHO) if bordas_vermelhas[i] else ft.border.all(1, BORDER_COLOR))
        cartoes.append(envolver(i, cartao, altura) if envolver else cartao)
    return ft.Row([rotulos, *cartoes], spacing=ESPACO_CARTOES, vertical_alignment=ft.CrossAxisAlignment.START)


def _cabecalho_conta(p, abrir_url):
    url = _url_perfil(p)
    banido = bool(p.get("banido"))
    status = ("Banido" + (f" · {p['motivo_ban']}" if p.get("motivo_ban") else "")) if banido else "Ativo"
    nome = ft.Container(
        content=ft.Text(_nick(p), size=16, weight=ft.FontWeight.BOLD, color=VERMELHO if banido else C.WHITE, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS, tooltip=f"{_nick(p)}\nAbrir o perfil na GC" if url else _nick(p)),
        on_click=(lambda e, u=url: abrir_url(u)) if url and abrir_url else None)
    return ft.Column([nome, ft.Text(status, size=11, color=VERMELHO if banido else C.WHITE54)], spacing=0,
                     alignment=ft.MainAxisAlignment.CENTER)


def _celula_partidas(p):
    meses = sm.partidas_ultimos_meses(p, MESES_PARTIDAS)
    if not meses:
        return _celula(_valor("—"), ALTURA_PARTIDAS)
    linhas = [ft.Row([ft.Text(m, size=12, color=C.WHITE54, width=52),
                      ft.Text(str(n) if n else "—", size=13, color=C.WHITE if n else C.WHITE38,
                              weight=ft.FontWeight.BOLD if n else None)], spacing=8) for m, n in meses]
    return _celula(ft.Column(linhas, spacing=1, tight=True), ALTURA_PARTIDAS)


def _celula_ban(p):
    ban = sm.ban_resumo(p)
    if ban is None:
        return _celula(_valor("—"), ALTURA_BAN)
    rotulo, data, dica = ban
    texto = ft.Column([ft.Text(rotulo, size=13, weight=ft.FontWeight.BOLD, color=VERMELHO),
                       ft.Text(data or "sem data", size=12, color=VERMELHO)], spacing=0, tight=True)
    caixa = ft.Container(content=texto, bgcolor=FUNDO_VERMELHO, border_radius=8, padding=ft.padding.symmetric(horizontal=8, vertical=4))
    return _celula(caixa, ALTURA_BAN, dica=dica)


def _celula_voz_resumo(p):
    texto, dica, confirmados = sm.voz_resumo(p)
    cor = VERMELHO if confirmados else (C.WHITE if texto.endswith(("par", "pares")) else C.WHITE38)
    partes = [ft.Text(texto, size=13, color=cor, selectable=True)]
    if confirmados:
        partes.append(ft.Text(f"{confirmados} smurf confirmado" + ("s" if confirmados > 1 else ""), size=11, color=VERMELHO))
    return _celula(ft.Column(partes, spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                   ALTURA_INFO + (14 if confirmados else 0), dica=dica)


def _arrastavel(fazer_cab, p, mover, cartao, altura):
    """O cartão inteiro da conta dá para segurar e soltar em cima de outra coluna para trocar a ordem (`fazer_cab` cria
    uma cópia do cabeçalho para acompanhar o mouse: o mesmo controle não pode estar em dois lugares)."""
    chave = chave_conta(p)
    fantasma = ft.Container(width=COL_CONTA, height=altura, bgcolor=BG_CARD, border_radius=14, opacity=0.25)
    return ft.DragTarget(
        group="coluna_scanner",
        content=ft.Draggable(group="coluna_scanner", data=chave, content=cartao,
                             content_feedback=ft.Container(fazer_cab(), width=COL_CONTA, bgcolor=BG_CARD, border_radius=14,
                                                           padding=ft.padding.symmetric(horizontal=PAD_CARTAO, vertical=6), opacity=0.9),
                             content_when_dragging=fantasma),
        on_accept=lambda e: mover(getattr(e.page.get_control(e.src_id), "data", None), chave))


def _envolver_arrasto(contas, mover):
    """Faz cada cartão da tabela de baixo (Windows/Hardware/Voz...) arrastável para trocar a ordem das colunas."""
    if not mover:
        return None
    return lambda i, cartao, altura: _arrastavel(
        lambda: ft.Text(_nick(contas[i]), size=14, weight=ft.FontWeight.BOLD, color=C.WHITE, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS), contas[i], mover, cartao, altura)


def _tabela_dados(contas, abrir_url):
    def emac(p, chave):
        return (p.get("emac") or {}).get(chave, "")

    def ligadas(p):
        outras = [c for c in emac(p, "contas") or [] if c.get("steam") != p.get("steam_id")]
        dica = "\n".join(f"{c.get('conta') or c.get('steam')}  ·  {c.get('ultimo', '')}" for c in outras[:40]) or None
        return (str(len(outras)) if emac(p, "contas") else "—"), dica

    campos = [
        ("ID GC", lambda p: (p.get("gc_id"), None)),
        ("Steam", lambda p: (p.get("steam_id"), None)),
        ("Login da Steam", lambda p: (sm.conta_steam(p), None)),
        ("Nome", lambda p: (p.get("nome"), None)),
        ("E-mail", lambda p: (p.get("email"), None)),
        ("Conta criada", lambda p: (p.get("criado_em"), None)),
        ("Horas de CS", lambda p: (p.get("horas_cs"), None)),
        ("Level · tipo", lambda p: (" · ".join(x for x in (emac(p, "level"), emac(p, "tipo_conta")) if x), None)),
        ("Último login", lambda p: (emac(p, "ultimo_login"), None)),
        ("Outras contas", ligadas),
    ]
    linhas = []
    if any(p.get("banido") for p in contas):   # só aparece quando alguma conta está banida
        linhas.append((_rot("Banimento", VERMELHO), ALTURA_BAN, [_celula_ban(p) for p in contas]))
    for rotulo, ler in campos:
        celulas = []
        for p in contas:
            valor, dica = ler(p)
            celulas.append(_celula(_valor(valor, dica), ALTURA_INFO))
        linhas.append((_rot(rotulo), ALTURA_INFO, celulas))
    linhas.append((_rot("Partidas"), ALTURA_PARTIDAS, [_celula_partidas(p) for p in contas]))
    if any(p.get("voz") is not None for p in contas):
        alt = ALTURA_INFO + (14 if any(sm.voz_resumo(p)[2] for p in contas) else 0)
        linhas.append((_rot("Voz detectada"), alt, [_celula_voz_resumo(p) for p in contas]))
    return _tabela([_cabecalho_conta(p, abrir_url) for p in contas], linhas, [bool(p.get("banido")) for p in contas])


def _linha_item(ln, filtro, contas):
    """Uma linha do que as contas dividem: código curto à esquerda e, em cada conta, a última vez que usou."""
    bate = ln.bate
    partes = [ft.Text(sm.curto(ln.tipo, ln.valor), size=15, color=VERDE if bate else C.WHITE70,
                      weight=ft.FontWeight.BOLD if bate else None, font_family=FONTE_ID if filtro == "windows" else None,
                      selectable=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, tooltip=ln.valor)]
    if filtro == "hardware":
        partes.insert(0, ft.Text(sm.ROTULOS_TIPO.get(ln.tipo, ln.tipo.title()), size=12, weight=ft.FontWeight.BOLD,
                                 color=C.WHITE54))
    if not bate and ln.generica and ln.contas > 1:
        partes.append(ft.Text("padrão de fábrica", size=11, color=C.WHITE38))
    celulas = []
    for i in range(len(contas)):
        cel = ln.celulas.get(i)
        if cel is None:
            celulas.append(_celula(ft.Text("", size=12), ALTURA_ITEM))
            continue
        pilula = ft.Container(
            content=ft.Text(sm.fmt_data(cel.ultima), size=13, selectable=True, color=C.WHITE if bate else C.WHITE70,
                            weight=ft.FontWeight.BOLD if bate else None),
            bgcolor=FUNDO_VERDE if bate else None, border_radius=8, padding=ft.padding.symmetric(horizontal=16, vertical=6))
        celulas.append(_celula(pilula, ALTURA_ITEM, centro=True,
                               dica="Última vez que esta conta usou" + (f"\n\n{cel.detalhe}" if cel.detalhe else "")))
    return (ft.Column(partes, spacing=0, tight=True), ALTURA_ITEM, celulas)


def _linha_voz(ln, contas):
    """Uma outra conta com voz parecida: nome à esquerda e, em cada conta varrida, a similaridade e a situação."""
    bate = ln.bate
    rotulo = ft.Column([
        ft.Text(ln.rotulo, size=14, color=VERDE if bate else C.WHITE70, weight=ft.FontWeight.BOLD if bate else None,
                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, selectable=True, tooltip=ln.parceiro),
        ft.Text("também está nesta busca" if ln.no_scan else ("aparece em " + str(len(ln.pares)) + " contas" if bate else "fora da busca"),
                size=10, color=VERDE if bate else C.WHITE38)], spacing=0, tight=True)
    celulas = []
    for i in range(len(contas)):
        par = ln.pares.get(i)
        if par is None:
            celulas.append(_celula(ft.Text("", size=12), ALTURA_VOZ))
            continue
        status = sm.status_voz(par)
        cor_status = VERMELHO if par.get("smurf") else C.WHITE54
        nota = f"{par['score']:.3f}" if par.get("score") is not None else "—"
        pilula = ft.Container(
            content=ft.Column([ft.Text(nota, size=13, weight=ft.FontWeight.BOLD if bate else None,
                                       color=C.WHITE if bate else C.WHITE70, selectable=True),
                               ft.Text(status, size=10, color=cor_status)], spacing=0, tight=True,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=FUNDO_VERDE if bate else None, border_radius=8, padding=ft.padding.symmetric(horizontal=16, vertical=5))
        extras = "".join(f"\n{t}" for t, ok in (("mesmo HWID", par.get("hwid")), ("mesmo IP", par.get("ip"))) if ok)
        celulas.append(_celula(pilula, ALTURA_VOZ, centro=True,
                               dica=f"Similaridade da voz (menor = mais parecida){extras}\nDetectado em {par.get('data') or '—'}"))
    return (rotulo, ALTURA_VOZ, celulas)


def _secao_voz(contas, estado, ao_mudar, mover=None):
    ln_voz = sm.linhas_voz(contas)
    controles = [ft.Text("Contas com voz parecida (detectada pelo EMAC). Menor número = voz mais parecida. Não mostra o áudio.",
                         size=11, color=C.WHITE54)]
    cabecalhos = [ft.Text(_nick(p), size=13, weight=ft.FontWeight.BOLD, color=VERMELHO if p.get("banido") else C.WHITE70,
                          max_lines=1, overflow=ft.TextOverflow.ELLIPSIS) for p in contas]
    if not any(p.get("voz") is not None for p in contas):
        controles.append(ft.Text("Não consegui ler a voz destas contas no EMAC.", size=12, color=C.WHITE54))
    elif not ln_voz:
        controles.append(ft.Container(ft.Text("Nenhuma voz parecida detectada para estas contas.", size=12, color=C.WHITE54),
                                      padding=ft.padding.symmetric(vertical=10, horizontal=4)))
    else:
        controles.append(_tabela(cabecalhos, [_linha_voz(ln, contas) for ln in ln_voz], [bool(p.get("banido")) for p in contas],
                                 _envolver_arrasto(contas, mover)))
    return controles


def _secao_itens(contas, estado, ao_mudar, mover=None):
    filtro = estado["filtro"]
    todas = sm.linhas(contas, filtro, ordem=estado["ordem"]) if filtro != "voz" else []
    batem = [ln for ln in todas if ln.bate]
    resto = [ln for ln in todas if not ln.bate]
    contagem = sm.contagem_batem(contas)

    abas = ft.Row([
        ft.TextButton(
            f"{TITULOS[k]}  {contagem[k]}" if contagem[k] else TITULOS[k], on_click=lambda e, k=k: ao_mudar("filtro", k),
            style=ft.ButtonStyle(color=C.WHITE if k == filtro else C.WHITE54,
                                 bgcolor=BG_CARD if k == filtro else None, shape=ft.RoundedRectangleBorder(radius=8)))
        for k in sm.FILTROS_CHAVES], spacing=4)
    ordem = ft.Row([ft.Text("Ordenar por", size=12, color=C.WHITE54), *[
        ft.TextButton(nome, on_click=lambda e, k=k: ao_mudar("ordem", k),
                      style=ft.ButtonStyle(color=C.WHITE if k == estado["ordem"] else C.WHITE54,
                                           bgcolor=BG_CARD if k == estado["ordem"] else None,
                                           shape=ft.RoundedRectangleBorder(radius=8)))
        for k, nome in sm.ORDENS]], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    explica = ft.Text("Só o que aparece em mais de uma conta. A data é a última vez que a conta usou."
                      + (" Agrupado por tipo e em ordem alfabética." if estado["ordem"] == "nome" else ""), size=11, color=C.WHITE54)
    # sem expand/wrap: a matriz fica dentro de uma Row com rolagem horizontal (largura sem limite) e um filho "expand"
    # ali dentro faz o Flutter desenhar a caixa cinza de erro
    controles = [ft.Container(height=14), ft.Row([abas, ft.Container(width=40), ordem],
                                                 vertical_alignment=ft.CrossAxisAlignment.CENTER)]
    if filtro == "voz":
        return controles + [ft.Container(height=6), *_secao_voz(contas, estado, ao_mudar, mover)]
    controles.append(ft.Container(content=explica, padding=ft.padding.only(left=4, bottom=8)))
    mostrar = batem + (resto[:LIMITE_LINHAS] if estado["tudo"] else [])
    cabecalhos = [ft.Text(_nick(p), size=13, weight=ft.FontWeight.BOLD, color=VERMELHO if p.get("banido") else C.WHITE70,
                          max_lines=1, overflow=ft.TextOverflow.ELLIPSIS) for p in contas]
    if mostrar:
        controles.append(_tabela(cabecalhos, [_linha_item(ln, filtro, contas) for ln in mostrar],
                                 [bool(p.get("banido")) for p in contas], _envolver_arrasto(contas, mover)))
    else:
        controles.append(ft.Container(ft.Text("Nada em comum entre as contas neste filtro.", size=12, color=C.WHITE54),
                                      padding=ft.padding.symmetric(vertical=10, horizontal=4)))
    if resto:
        controles.append(ft.TextButton(
            "Esconder o resto" if estado["tudo"] else f"Ver também os {len(resto)} que só uma conta tem",
            icon=ft.Icons.EXPAND_LESS_ROUNDED if estado["tudo"] else ft.Icons.EXPAND_MORE_ROUNDED,
            on_click=lambda e: ao_mudar("tudo", not estado["tudo"]), style=ft.ButtonStyle(color=C.WHITE54)))
    return controles


def _aviso(contas, limite, copiar=None):
    """Faixa no topo: quantas contas foram achadas, quantas estão ligadas (últimos 3 meses) e se vale subir o limite."""
    r = sm.resumo_ligadas(contas)
    if r["grupo"] <= 1:
        titulo = "Só foi identificada 1 conta para este jogador."
        extra = None
    else:
        lidas = f"{r['lidas']} lida" + ("s" if r["lidas"] > 1 else "")
        titulo = (f"{r['recentes']} conta" + ("s" if r["recentes"] > 1 else "") + f" com acesso nos últimos {r['meses']} meses ({lidas}"
                  + (f", faltam {r['pendentes_recentes']})" if r["pendentes_recentes"] else ", todas lidas)"))
        extra = (f"Para ler todas, suba o limite para {r['sugestao']}."
                 + (f" Limite atual: {limite}." if limite else "")) if r["pendentes_recentes"] else None
    linhas = [ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=C.WHITE, selectable=True)]
    if extra:
        linhas.append(ft.Text(extra, size=12, color=C.AMBER_400, selectable=True))
    corpo = ft.Column(linhas, spacing=2, tight=True)
    if copiar is not None:
        corpo = ft.Row([corpo, ft.Container(width=24),
                        ft.TextButton("Copiar resumo", icon=ft.Icons.CONTENT_COPY_ROUNDED, on_click=lambda e: copiar(),
                                      tooltip="Copia as contas, o que elas dividem e a voz, em texto",
                                      style=ft.ButtonStyle(color=C.WHITE70))],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER)
    return ft.Container(content=corpo, bgcolor=BG_CARD, border_radius=12,
                        padding=ft.padding.symmetric(horizontal=16, vertical=10), border=ft.border.all(1, BORDER_COLOR))


def construir(contas, estado, ao_mudar, abrir_url=None, limite=None, copiar=None):
    """`estado` = ESTADO_PADRAO (filtro, tudo); `ao_mudar(chave, valor)` muda um deles; `limite` = o limite da busca."""
    if not contas:
        return ft.Column([])
    estado = {**ESTADO_PADRAO, **(estado or {})}
    contas = ordenar_colunas(contas, estado.get("colunas"))

    def mover(origem, destino):
        if origem and destino and origem != destino:
            ao_mudar("colunas", mover_coluna(estado.get("colunas"), contas, origem, destino))

    corpo = ft.Column([_tabela_dados(contas, abrir_url), *_secao_itens(contas, estado, ao_mudar, mover)], spacing=4, tight=True)
    tabela = ft.Container(content=ft.Row([corpo], scroll=ft.ScrollMode.AUTO, vertical_alignment=ft.CrossAxisAlignment.START),
                          bgcolor=BG_INPUT, border_radius=14, padding=16)
    return ft.Column([_aviso(contas, limite, copiar), tabela], spacing=12)
