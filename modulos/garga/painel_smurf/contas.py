"""Ficha de uma conta para o Painel de Smurf: EMAC, perfil público da GC e painel admin da GC. SÓ LEITURA.

`ler_conta(pagina, steam64)` usa a página (API síncrona do Playwright) do perfil que o chamador já abriu. Não clica em
nada que grave: as únicas interações são abrir as abas de leitura do admin (Observações, Punições e Partidas), por uma
lista fechada de âncoras (`_abrir_aba`). Nunca toca em "Remover", "Adicionar", "Banir", "Desbanir" nem em "Detalhes".

Cada bloco (emac, perfil_publico, admin) que falhar vira None e não derruba os outros; o motivo curto (sem texto da
página) fica em `erros`. Antes de ler, cada página PROVA que é a do jogador pedido (URL com o ID inteiro e o Steam64 que
a própria página mostra); sem essa prova o bloco vira None. O e-mail e o IP nunca entram no retorno.
"""
import logging
import re

from .. import core
from ..scanner_matriz import partidas_por_mes, valor_generico
from . import partidas

log = logging.getLogger("garga.painel_smurf")

ESPERA_ABA_MS = 700
ESPERA_URL_ALVO_PASSOS = 20      # x 500 ms: redirecionamentos do admin antes de chegar à página do membro
TENTATIVAS_LISTA = 16            # x 500 ms: tempo máximo esperando uma lista do admin carregar
ABAS_DE_LEITURA = ("#historicoOBS", "#historicoPunicoes", "#historicoPartidasLobby")
# motivos que costumam ser da página lenta e não do jogador: valem uma segunda tentativa. "login", "inexistente" e
# "steam_nao_confere" NÃO entram: repetir não resolve e a conferência do alvo não pode ser contornada.
FALHAS_PASSAGEIRAS = ("pagina_de_outro_alvo", "lista_nao_carregou", "partidas_nao_carregaram", "TimeoutError")


Falha = partidas.Falha      # bloco que não deu para ler; o texto é um motivo curto, sem conteúdo da página


# ------------------------------------------------------------------ JS: devolvem o texto cru; o Python interpreta
_LIMPA = "const l = s => (s || '').replace(/\\s+/g, ' ').trim();"

JS_PERFIL_PUBLICO = "() => {" + _LIMPA + r"""
    // steam: só o link do próprio dono do perfil (a.steam-link). steam_solto: o primeiro link Steam qualquer da página
    // (pode ser de amigo ou lista): serve só para CONFERIR um Steam já conhecido, nunca para descobrir um.
    const a = document.querySelector('a.steam-link[href*="steamcommunity.com/profiles/"]');
    const solto = a ? null : document.querySelector('a[href*="steamcommunity.com/profiles/"]');
    const item = document.querySelector('#cs2-history-list .gc-card-history-item-lobby');
    let lobby = null;
    if (item) {
        const t = item.querySelector('.gc-card-history-text');
        const d = item.querySelector('.gc-card-history-detail');
        lobby = { partidas: t ? l(t.textContent) : '', detalhe: d ? l(d.textContent) : '' };
    }
    return { steam: a ? a.href.split('/').filter(Boolean).pop() : '',
             steam_solto: solto ? solto.href.split('/').filter(Boolean).pop() : '', lobby: lobby };
}"""

JS_ADMIN_CONTA = "() => {" + _LIMPA + r"""
    const a = document.querySelector('a[href*="steamcommunity.com/profiles/"]');
    const linha = (document.body.innerText || '').split('\n').map(l).find(t => /BANIDO/i.test(t) && /(est[aá]|j[aá] foi)/i.test(t)) || '';
    // steams: os do campo de dados do membro (não o primeiro link da página, que pode ser de uma observação ou lista)
    const doCampo = Array.from(new Set(Array.from(
        document.querySelectorAll('p.form-control-static a[href*="steamcommunity.com/profiles/"]'))
        .map(x => x.href.split('/').filter(Boolean).pop())));
    // conta na GC: mesmas regras do Scanner (core.JS_ADMIN)
    const txt = document.body.innerText || '';
    const mCriado = txt.match(/(?:Conta criada em:|Membro desde:?)\s*([^\n]+)/i);
    const mHoras = txt.match(/Horas jogadas na Steam\s*:?\s*([\d.,]+|Ainda não coletado)/i);
    const assinatura = txt.includes('Premium') ? 'Premium' : txt.includes('Plus') ? 'Plus'
        : txt.includes('É assinante: Sim') ? 'Assinante' : 'Não';
    return { steam: a ? a.href.split('/').filter(Boolean).pop() : '', steams: doCampo,
             alertas: Array.from(document.querySelectorAll('.alert')).map(e => l(e.textContent)),
             linha_ban: linha, membro_desde: mCriado ? l(mCriado[1]) : '', horas_steam: mHoras ? l(mHoras[1]) : '',
             verificado: !!document.querySelector('button#unlinkMeuID') || txt.includes('Conta Verificada'), assinatura };
}"""

# `:scope > tbody > tr`: só as linhas da tabela de fora (a linha "Detalhes" da punição tem uma tabela dentro)
_LINHAS = "(sel) => {" + _LIMPA + r"""
    const t = document.querySelector(sel);
    if (!t) return null;
    return Array.from(t.querySelectorAll(':scope > tbody > tr')).map(tr => ({
        id: tr.id || '',
        celulas: Array.from(tr.children).map(td => ({ texto: l(td.textContent), colspan: td.colSpan || 1 })) }));
}"""
SEL_OBS = "#listaHistoricoOBS table.footable"
SEL_PUNICOES = "#listaHistoricoPunicoes table.footable"

# Steam64 que o perfil admin do membro mostra no campo de dados (não o das listas de baixo): só os distintos
JS_STEAMS_DO_MEMBRO = r"""() => Array.from(new Set(Array.from(
    document.querySelectorAll('p.form-control-static a[href*="steamcommunity.com/profiles/"]'))
    .map(a => a.href.split('/').filter(Boolean).pop())))"""

JS_PERIODOS = r"""() => {
    const s = document.getElementById('period');
    return s ? Array.from(s.options).map(o => (o.textContent || '').replace(/\s+/g, ' ').trim()) : null;
}"""


# ------------------------------------------------------------------ navegação
def _abrir(pagina, url, alvo):
    """Abre a URL e só devolve se é mesmo a página do alvo, existe e não pede login."""
    try:
        pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
    pagina.wait_for_timeout(core.ESPERA_ESTABILIZAR_INICIAL)
    # o admin passa por redirecionamentos (beta -> login da GC -> página do membro): espera a URL do alvo aparecer,
    # sem nunca aceitar outra página
    for _ in range(ESPERA_URL_ALVO_PASSOS):
        if core._url_e_do_alvo(pagina.url, alvo):
            break
        pagina.wait_for_timeout(500)
    if not core._url_e_do_alvo(pagina.url, alvo):
        # sem sessão, o EMAC manda para o login da Steam: é "login" (o staff entra), não "página de outro"
        texto, titulo, _ = core._estado_sync(pagina)
        raise Falha("login" if core._precisa_login(titulo, pagina.url.lower(), texto) else "pagina_de_outro_alvo")
    texto, titulo, _ = core._estado_sync(pagina)
    if core._pagina_inexistente(texto, titulo):
        raise Falha("inexistente")
    if core._precisa_login(titulo, pagina.url.lower(), texto):
        raise Falha("login")


def _abrir_aba(pagina, href):
    """Clica só na âncora de uma aba de leitura do admin."""
    if href not in ABAS_DE_LEITURA:
        raise ValueError(f"aba não permitida: {href}")
    pagina.evaluate("(h) => { const a = document.querySelector('a[href=\"' + h + '\"]'); if (a) a.click(); }", href)
    pagina.wait_for_timeout(ESPERA_ABA_MS)


def _esperar_linhas(pagina, seletor):
    """Linhas da tabela depois de carregada. A lista chega por AJAX: espera a tabela existir e ficar igual em duas
    leituras seguidas (uma lista vazia só vale depois disso). Sem tabela no prazo, Falha."""
    anterior = None
    for _ in range(TENTATIVAS_LISTA):
        atual = pagina.evaluate(_LINHAS, seletor)
        if atual is not None and atual == anterior:
            return atual
        anterior = atual
        pagina.wait_for_timeout(500)
    raise Falha("lista_nao_carregou")


# ------------------------------------------------------------------ interpretação (Python puro, testável)
def _numero(texto):
    digitos = "".join(c for c in str(texto or "") if c.isdigit())
    return int(digitos) if digitos else None


def lobby_do_card(card):
    """{lobby_partidas, vitorias, derrotas} do card Histórico > Lobby (CS2). Sem o detalhe, o jogador não tem partidas."""
    partidas = _numero((card or {}).get("partidas"))
    if partidas is None:
        raise Falha("card_lobby_ilegivel")
    detalhe = (card or {}).get("detalhe") or ""
    v, d = re.search(r"(\d+)\s*vit", detalhe, re.I), re.search(r"(\d+)\s*derrot", detalhe, re.I)
    if v or d:
        return {"lobby_partidas": partidas, "vitorias": int(v.group(1)) if v else 0, "derrotas": int(d.group(1)) if d else 0}
    if partidas == 0:
        return {"lobby_partidas": 0, "vitorias": 0, "derrotas": 0}
    return {"lobby_partidas": partidas, "vitorias": None, "derrotas": None}


def observacoes_das_linhas(linhas):
    """[{data, texto}] da tabela de observações (Data | Por | OBS | botão). "Nenhum registro" vira lista vazia."""
    saida = []
    for linha in linhas:
        c = linha["celulas"]
        if len(c) < 3 or c[0]["colspan"] > 1:
            continue
        saida.append({"data": c[0]["texto"], "texto": c[2]["texto"]})
    return saida


def punicoes_das_linhas(linhas):
    """[{id, por, motivo, partida, rep, nivel, punido_ate, visivel_ate, aplicado_em}] da tabela de punições."""
    saida = []
    for linha in linhas:
        c = linha["celulas"]
        if linha["id"].startswith("punishment_detail") or len(c) < 9 or c[0]["colspan"] > 1:
            continue
        t = [x["texto"] for x in c]
        saida.append({"id": t[0], "por": t[1], "motivo": t[2], "partida": t[3], "rep": t[4], "nivel": t[5],
                      "punido_ate": t[6], "visivel_ate": t[7], "aplicado_em": t[8]})
    return saida


_NAO_COLETADO = re.compile(r"ainda n[aã]o coletado|^n/?a$|^-$", re.I)


def _texto_curto(v, n=60):
    t = " ".join(str(v or "").split())[:n]
    return "" if _NAO_COLETADO.search(t) else t


def conta_do_admin(dados):
    """Dados da conta na GC lidos do perfil admin: criação, horas na Steam, verificado e assinatura (texto curto)."""
    assinatura = _texto_curto(dados.get("assinatura"), 20) or "Não"
    return {"membro_desde": _texto_curto(dados.get("membro_desde")), "horas_steam": _texto_curto(dados.get("horas_steam"), 20),
            "verificado": dados.get("verificado") is True, "assinatura": assinatura}


# Campos rotulados do EMAC que interessam para a análise (lista branca: e-mail, nome, IP e localização nunca entram)
CAMPOS_DA_CONTA = (("tempo de conta", "tempo_steam"), ("registrado", "registrado_em"), ("horas jogadas", "horas_cs"))
PCS_MAX = 8


def campos_da_conta(campos):
    saida = {}
    for rotulo, valor in (campos or {}).items():
        r = str(rotulo or "").lower()
        if any(x in r for x in ("mail", "ip", "localiza", "nome")):
            continue
        for trecho, chave in CAMPOS_DA_CONTA:
            if trecho in r and chave not in saida and _texto_curto(valor):
                saida[chave] = _texto_curto(valor)
    return saida


def email_do_emac(campos):
    """E-mail da conta como o EMAC mostra (minúsculo), ou "". O Celso liberou em 10/12 para comparar contas: aparece só na
    tela da comparação; nunca vai para log, arquivo ou commit."""
    for rotulo, valor in (campos or {}).items():
        texto = " ".join(str(valor or "").split()).lower()
        if "mail" in str(rotulo or "").lower() and re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,120}", texto):
            return texto
    return ""


def pcs_do_emac(pcs):
    """Computadores que o EMAC mostra (CPU, GPU, RAM, Windows, nome do PC, data), sem repetir e limitado."""
    saida, vistos = [], set()
    for pc in pcs or []:
        item = {k: _texto_curto(pc.get(k), 120) for k in ("cpu", "gpu", "ram", "windows", "nome", "data")}
        chave = tuple(item[k].lower() for k in ("cpu", "gpu", "windows", "nome"))
        if not any(item[k] for k in ("cpu", "gpu", "windows", "nome")) or chave in vistos:
            continue
        vistos.add(chave)
        saida.append(item)
        if len(saida) >= PCS_MAX:
            break
    return saida


def ban_do_admin(dados):
    """{banido, ja_foi_banido, motivo_ban, motivo_tipo} do aviso do perfil admin.
    "Player está BANIDO: <motivo> por <staff> em <data> até <data>" ou "Player já foi banido: ... e foi desbanido por ..."."""
    textos = [t for t in (dados.get("alertas") or []) if re.search(r"banido", t, re.I)]
    aviso = next((t for t in textos if re.search(r"est[aá]\s+banido", t, re.I)), "")
    antigo = next((t for t in textos if re.search(r"j[aá]\s+foi\s+banido", t, re.I)), "")
    if not aviso and not antigo and re.search(r"est[aá]\s+banido", dados.get("linha_ban") or "", re.I):
        aviso = dados["linha_ban"]
    if aviso:
        info = core.interpretar_ban(aviso[aviso.upper().find("BANIDO"):])
        return {"banido": True, "ja_foi_banido": True, "motivo_ban": info["ban_detalhe"], "motivo_tipo": info["motivo_ban"]}
    return {"banido": False, "ja_foi_banido": bool(antigo), "motivo_ban": "", "motivo_tipo": ""}


# ------------------------------------------------------------------ blocos
# Hardware do EMAC para comparar contas (Windows, GPU, placa-mãe, disco...). MAC, MODEM MAC e IP ficam de fora: são
# identificadores de rede/dispositivo, e o contrato do Painel nunca devolve IP. SYSTEM UUID já vem em `system_uuid`.
HARDWARE_FORA = {"MAC", "MODEM MAC", "IP", "IPS", "SYSTEM UUID"}
HARDWARE_MAX_TIPOS = 14
HARDWARE_MAX_VALORES = 6
HARDWARE_MAX_TEXTO = 120


def ban_do_emac(dados):
    """{banido, motivo_ban} do aviso vermelho do perfil no EMAC ("Player está BANIDO: <motivo> por ... em ... até ...").
    Sem aviso: banido False (o EMAC mostra o aviso em toda conta banida)."""
    if not dados.get("banido"):
        return {"banido": False, "motivo_ban": ""}
    texto = str(dados.get("ban_texto") or "")
    i = texto.upper().find("BANIDO")
    motivo = core.interpretar_ban(texto[i:])["ban_detalhe"] if i >= 0 else ""
    return {"banido": True, "motivo_ban": _texto_curto(motivo, 120)}


def core_parse(texto):
    """Data do EMAC como número para comparar (None se não entender)."""
    from modulos.garga.scanner_matriz import parse_data
    dt = parse_data(texto)
    return dt.timestamp() if dt else None


def hardware_do_emac(hwids):
    """{TIPO: [{"valor", "generico"}]} do que o EMAC mostra, sem rede/IP e limitado em tamanho. `generico` usa a MESMA regra
    do Scanner (`scanner_matriz.valor_generico`): padrão de fábrica ("Default string", serial zerado...) aparece, mas nunca
    conta como vínculo, porque bate em PCs que não têm nada a ver um com o outro."""
    saida = {}
    for h in hwids or []:
        tipo = str(h.get("tipo") or "").strip().upper()
        valor = " ".join(str(h.get("valor") or "").split())[:HARDWARE_MAX_TEXTO]
        if not tipo or not valor or tipo in HARDWARE_FORA:
            continue
        if tipo not in saida and len(saida) >= HARDWARE_MAX_TIPOS:
            continue
        lista = saida.setdefault(tipo, [])
        primeiro, ultimo = _texto_curto(h.get("primeiro"), 40), _texto_curto(h.get("ultimo"), 40)
        igual = next((x for x in lista if x["valor"] == valor), None)
        if igual is not None:           # o mesmo hardware de novo: vale o último login mais recente
            if ultimo and (not igual["ultimo"] or (core_parse(ultimo) or 0) > (core_parse(igual["ultimo"]) or 0)):
                igual["ultimo"] = ultimo
            continue
        if len(lista) < HARDWARE_MAX_VALORES:
            lista.append({"valor": valor, "generico": bool(valor_generico(tipo, valor)), "primeiro": primeiro, "ultimo": ultimo})
    return saida


def _ler_emac(pagina, steam):
    _abrir(pagina, f"{core.EMAC_BASE}/user/{steam}", steam)
    try:
        pagina.wait_for_function("document.querySelectorAll('.card-body .mb-2 span.text-muted').length > 0", timeout=8000)
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
    d = pagina.evaluate(core.JS_EMAC_COMPLETO) or {}
    vista = core._RE_STEAM.search(str(d.get("steam") or ""))
    if not vista or vista.group(1) != steam:      # falha fechada: sem o Steam da página igual ao pedido, não vale
        raise Falha("steam_nao_confere")
    contas = [{"steam": c.get("steam", ""), "conta": c.get("conta", ""), "ultimo": c.get("ultimo", "")}
              for c in d.get("contas") or []]
    uuids = list(dict.fromkeys(h["valor"] for h in d.get("hwids") or []
                               if str(h.get("tipo") or "").upper() == "SYSTEM UUID" and h.get("valor")))
    gc = str(d.get("gc_id") or "")
    return {**ban_do_emac(d), "gc_id": gc if gc.isdigit() else "", "nick": d.get("nick", ""), "level": d.get("level", ""),
            "tipo_conta": d.get("tipo_conta", ""), "ultimo_login": d.get("ultimo_login", ""),
            "n_contas": len(contas), "contas": contas,
            "n_hwids": len(d.get("hwids") or []), "n_ips": len(d.get("ips") or []),
            "system_uuid": uuids[0] if uuids else "", "system_uuids": uuids,
            "system_uuid_generico": bool(uuids) and bool(valor_generico("SYSTEM UUID", uuids[0])),
            "hardware": hardware_do_emac(d.get("hwids")), "pcs": pcs_do_emac(d.get("pcs")),
            "nome_steam": "" if str(d.get("nome") or "").strip() in ("", "-") else _texto_curto(d.get("nome")),
            "email": email_do_emac(d.get("campos")), **campos_da_conta(d.get("campos"))}


def _ler_perfil_publico(pagina, steam, gc):
    _abrir(pagina, f"{core.GC_LINK_PUBLICO}/player/{gc}", gc)
    d = pagina.evaluate(JS_PERFIL_PUBLICO) or {}
    if steam not in (d.get("steam"), d.get("steam_solto")):      # confere um Steam JÁ conhecido: o link solto basta
        raise Falha("steam_nao_confere")
    if not d.get("lobby"):
        raise Falha("card_lobby_ausente")
    # em_partida vem do JSON ao vivo do admin (lobby-live-match); sem prova (erro, formato estranho) fica None
    return {**lobby_do_card(d["lobby"]), "em_partida": partidas.em_partida(pagina, gc)}


def _subbloco(erros, nome, funcao):
    try:
        return funcao()
    except core.NavegadorFechado:
        raise
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
        erros[nome] = str(e) if isinstance(e, Falha) else type(e).__name__
        # o motivo é um código curto (sem texto da página nem dados do jogador): vai para o registro para dar para investigar
        log.warning("Painel de Smurf: bloco %s não leu (%s)", nome, erros[nome])
        return None


def _ler_admin(pagina, steam, gc, erros):
    _abrir(pagina, f"{core.GC_BASE}/admins/membros/view/{gc}", gc)
    d = pagina.evaluate(JS_ADMIN_CONTA) or {}
    # a página prova o dono pelo campo de dados do membro (a URL já traz o ID da GC inteiro). Esse campo pode ter mais de
    # um Steam: vale se o da conta está entre eles. Sem o campo falha fechado (o primeiro link da página pode ser de outro).
    do_campo = d.get("steams")
    confere = isinstance(do_campo, list) and steam in do_campo
    if not confere:
        raise Falha("steam_nao_confere")
    admin = {**ban_do_admin(d), **conta_do_admin(d)}

    def obs():
        _abrir_aba(pagina, "#historicoOBS")
        return observacoes_das_linhas(_esperar_linhas(pagina, SEL_OBS))

    def pun():
        _abrir_aba(pagina, "#historicoPunicoes")
        return punicoes_das_linhas(_esperar_linhas(pagina, SEL_PUNICOES))

    def meses():
        _abrir_aba(pagina, "#historicoPartidasLobby")
        for _ in range(TENTATIVAS_LISTA):
            periodos = pagina.evaluate(JS_PERIODOS)
            if periodos is not None:
                return [{"mes": m, "partidas": n} for m, n in partidas_por_mes({"partidas_lista": periodos})]
            pagina.wait_for_timeout(500)
        raise Falha("partidas_nao_carregaram")

    admin["observacoes"] = _subbloco(erros, "admin.observacoes", obs)
    admin["punicoes"] = _subbloco(erros, "admin.punicoes", pun)
    admin["partidas_por_mes"] = _subbloco(erros, "admin.partidas_por_mes", meses)
    return admin


def _tentando(funcao):
    """Roda a leitura: falha curta (Falha) em qualquer erro, e navegador fechado sobe."""
    try:
        return funcao()
    except core.NavegadorFechado:
        raise
    except Falha:
        raise
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
        raise Falha(type(e).__name__) from e


def _steam_do_admin(pagina, gc):
    _abrir(pagina, f"{core.GC_BASE}/admins/membros/view/{gc}", gc)
    steams = [x for x in pagina.evaluate(JS_STEAMS_DO_MEMBRO) or [] if core.eh_id_steam(x)]
    if len(steams) > 1:
        raise Falha("steam_ambiguo")          # mais de um Steam no campo: não escolhe
    if not steams:
        raise Falha("steam_nao_encontrado")
    return steams[0]


def _steam_do_perfil(pagina, gc):
    _abrir(pagina, f"{core.GC_LINK_PUBLICO}/player/{gc}", gc)
    steam = (pagina.evaluate(JS_PERFIL_PUBLICO) or {}).get("steam")
    if not core.eh_id_steam(steam):
        raise Falha("steam_nao_encontrado")
    return steam


def resolver_steam(pagina, gc):
    """Steam64 da conta `gc` (ID da GC), lido do que a própria página do membro mostra: primeiro o perfil admin, e se
    ele não mostrar nenhum Steam, o link do dono do perfil público (nunca um link solto da página). Com 2 ou mais
    Steams no admin falha `steam_ambiguo` e o perfil não desempata. SÓ LEITURA. Sem prova, Falha curta (login, pagina_de_outro_alvo,
    steam_ambiguo, steam_nao_encontrado...): nunca chuta. Quem usa o resultado deve conferir depois que o EMAC desse
    Steam aponta para o mesmo `gc` (ler_conta devolve emac.gc_id)."""
    gc = str(gc or "").strip()
    if not gc.isdigit():
        raise ValueError("ID da GC inválido")
    try:
        return _tentando(lambda: _steam_do_admin(pagina, gc))
    except Falha as e:
        motivo = str(e)
        if motivo in ("login", "steam_ambiguo"):      # na dúvida entre contas, falha fechado: o perfil não desempata
            raise
    try:
        return _tentando(lambda: _steam_do_perfil(pagina, gc))
    except Falha as e:
        if str(e) == "login":
            raise
    raise Falha(motivo)


def ler_conta(pagina, steam64):
    """Ficha da conta `steam64`: {steam64, emac, perfil_publico, admin, erros}. Bloco que falhar vira None (motivo em
    `erros`). NavegadorFechado sobe: sem navegador não há o que continuar."""
    steam = str(steam64 or "").strip()
    if not core.eh_id_steam(steam):
        raise ValueError("Steam64 inválido")
    erros = {}
    emac = _subbloco(erros, "emac", lambda: _ler_emac(pagina, steam))
    gc = (emac or {}).get("gc_id") or ""
    if gc:
        perfil = _subbloco(erros, "perfil_publico", lambda: _ler_perfil_publico(pagina, steam, gc))
        admin = _subbloco(erros, "admin", lambda: _ler_admin(pagina, steam, gc, erros))
        if admin is None and erros.get("admin") in FALHAS_PASSAGEIRAS:
            # página lenta ou redirecionamento que não terminou: leitura só de leitura, então tenta uma vez de novo
            for chave in [k for k in erros if k == "admin" or k.startswith("admin.")]:
                erros.pop(chave)
            admin = _subbloco(erros, "admin", lambda: _ler_admin(pagina, steam, gc, erros))
    else:
        perfil = admin = None
        erros.setdefault("perfil_publico", "sem_gc")
        erros.setdefault("admin", "sem_gc")
    return {"steam64": steam, "emac": emac, "perfil_publico": perfil, "admin": admin, "erros": erros}
