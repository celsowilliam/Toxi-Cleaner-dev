"""Aplica DE VERDADE as punições decididas na Análise (cartões C1..C5 e ban), pelo mesmo motor do Garga.

A Análise só decide (jogador -> punição, prova, motivo). Aqui a decisão vira a configuração do `GargaEnforcer` em modo
Toxicidade, que abre o navegador, entra no perfil de cada jogador e preenche o formulário de punição/ban do admin.
O "Alerta" usa a ferramenta de alertas do Garga (modo Alerta): o tipo é escolhido no cartão de cada jogador (a mesma
lista do Garga; o motivo da punição só sugere o padrão, Antijogo -> "Toxicidade por antijogo"). A mensagem sai pelo
envelope do perfil, com print salvo no Drive e observação no perfil.
Num mesmo report, primeiro rodam os cartões/bans e depois os alertas, uma etapa por tipo de alerta (um navegador por vez).
Por último vem o resultado do report: o Resultado da análise (o maior cartão dado, Banido ou Alerta) e o Comentário da
Staff ("<nome> - Ban no 1, C2 no 2, alerta no 3") são gravados na página do report da GC, na MESMA abertura do navegador
da última etapa (sem reabrir). Só grava se nada falhou antes.
Cada punição concluída fica registrada em `punicoes_aplicadas`; quem já recebeu neste report não é punido de novo
(a não ser que o staff peça de propósito para repetir).
Regras de segurança:
- nada roda sem `executar(...)`, e a tela só o chama quando o staff clica em Concluir, com todos os jogadores conferidos;
- "nada" não é aplicado;
- a configuração é validada antes de abrir o navegador (motivo, prova, jogadores), sem tocar na rede;
- os eventos do motor chegam por uma fila própria e são repassados ao `ao_evento` da tela.
"""
import logging
import queue
import re
import threading
import unicodedata
from urllib.parse import urlparse

from modulos.toxi import punicoes_aplicadas
from toxigarga_core.acoes import classico

log = logging.getLogger("toxi.aplicar")

ACAO_ALERTA = "alerta"
NIVEL_BAN = "ban"
NIVEIS_CARTAO = (1, 2, 3, 4, 5)
_ID = re.compile(r"\d{1,12}")          # IDs da GC são só números: nada de "/", "?" ou texto na URL do admin
_URL_PROVA = r"https?://[^\s<>\"']{4,500}"
_PROVA = re.compile(rf"{_URL_PROVA}(?:\s+{_URL_PROVA})*", re.IGNORECASE)   # um ou mais links (prints, Drive, vídeo) separados por espaço
LIMITE_TEXTO = 2000
RESULTADOS_SEM_PUNICAO = ("Inválido", "Insuficiente")   # report concluído sem punir ninguém (igual ao painel)
LIMITE_OBS_RESULTADO = 300
URL_REPORT_PADRAO = "https://cx.gamersclub.com.br/admin/toxicidade/analisar/{id}"


# Motivo da punição (id do site) -> mensagem de `modulos.garga.alertas`. Motivo fora da lista usa o alerta padrão.
ALERTA_PADRAO = "padrao"
ALERTA_POR_MOTIVO = {
    "4": "toxicidade_antijogo",     # Antijogo
    "22": "toxicidade_antijogo",    # Antijogo (4fun)
    "7": "avatar_nick",             # Apelido inapropriado
    "8": "avatar_nick",             # Texto ou imagens ofensivas no perfil
    "24": "avatar_nick",            # Tag ofensiva
    "27": "avatar_nick",            # Avatar inapropriado
    "30": "denuncia_falsa",         # Denúncia falsa
}


class ErroAplicacao(ValueError):
    """Dados da análise que impedem aplicar (mensagem pronta para mostrar ao staff)."""


def jogadores_aplicaveis(payload):
    """[(id, nivel)] dos jogadores que realmente recebem punição: nivel = '1'..'5' ou 'ban'. Ignora nada/alerta."""
    saida = []
    for j in payload.get("jogadores", []):
        if j.get("ja_aplicado"):
            continue
        acao = j.get("acao")
        if acao == NIVEL_BAN:
            saida.append((str(j["id"]), NIVEL_BAN))
        elif isinstance(acao, int) and acao in NIVEIS_CARTAO:
            saida.append((str(j["id"]), str(acao)))
    return saida


ALERTA_REPORTANTE = "denuncia_ok"      # mensagem "Denúncia bem-sucedida" (modulos.garga.alertas)


def reportante_a_avisar(payload):
    """ID do denunciante que recebe o alerta "Denúncia bem-sucedida", ou None. Só quando o staff marcou a opção, alguém
    foi punido/alertado neste report e o denunciante ainda não foi avisado (reaplicação não repete). ID inválido: None
    aqui (a tela segue) e `montar_configs` recusa a aplicação inteira, para o robô não mandar nada na dúvida."""
    if not payload.get("alertar_reportante") or payload.get("reportante_ja_alertado"):
        return None
    rid = str(payload.get("reportante_id") or "").strip()
    if not _ID.fullmatch(rid):
        return None
    jogadores = payload.get("jogadores", [])
    if not any(j.get("acao") not in (None, "nada") for j in jogadores):
        return None          # ninguém punido/alertado: não houve denúncia bem-sucedida
    if rid in {str(j["id"]) for j in jogadores}:
        return None          # denunciante também é reportado: não recebe o aviso
    return rid


def jogadores_alerta(payload):
    """[id] dos jogadores que recebem a mensagem de alerta (e, se marcado, o denunciante, no fim)."""
    ids = [str(j["id"]) for j in payload.get("jogadores", []) if j.get("acao") == ACAO_ALERTA and not j.get("ja_aplicado")]
    rid = reportante_a_avisar(payload)
    return ids + [rid] if rid else ids


def _rotulo_acao(acao):
    return "Ban" if acao == NIVEL_BAN else "Alerta" if acao == ACAO_ALERTA else f"C{acao}"


def repetidos(payload):
    """{id: {"acao", "quando", "quem"}} dos jogadores que o staff quer punir/alertar de novo e que JÁ receberam algo
    neste report (segundo o registro de punições aplicadas)."""
    anteriores = punicoes_aplicadas.consultar(payload.get("report_id"))
    agora = {str(j["id"]) for j in payload.get("jogadores", []) if j.get("acao") not in (None, "nada")}
    return {jid: anteriores[jid] for jid in agora if jid in anteriores}


def marcar_ja_aplicados(payload, repetir=False):
    """Cópia do payload em que os jogadores que já receberam neste report ficam marcados `ja_aplicado` (não entram
    nas etapas, só no comentário/resultado). Com `repetir=True` nada é marcado: o staff pediu para aplicar de novo."""
    novo = dict(payload)
    if repetir:
        return novo
    ja = repetidos(payload)
    rid = str(payload.get("reportante_id") or "").strip()
    if rid and rid in punicoes_aplicadas.consultar(payload.get("report_id")):
        novo["reportante_ja_alertado"] = True     # o denunciante já foi avisado neste report
    # (o alerta do denunciante é gravado no registro com o ID dele, igual aos jogadores)
    novo["jogadores"] = [dict(j, ja_aplicado=True) if str(j["id"]) in ja else dict(j) for j in payload.get("jogadores", [])]
    return novo


def alvos_da_aplicacao(payload):
    """[(id, nivel)] de tudo o que a aplicação toca: cartões/ban e alertas (nivel = 'alerta')."""
    return jogadores_aplicaveis(payload) + [(jid, ACAO_ALERTA) for jid in jogadores_alerta(payload)]


def ignorados(payload):
    """[(id, rotulo)] dos jogadores que a aplicação não toca (nada), para a tela avisar."""
    return [(str(j["id"]), "Nada") for j in payload.get("jogadores", []) if j.get("acao") == "nada"]


def alerta_do_motivo(motivo_id):
    """Mensagem de alerta (dict de `modulos.garga.alertas.ALERTAS`) que o motivo da punição sugere."""
    from modulos.garga import alertas
    chave = ALERTA_POR_MOTIVO.get(str(motivo_id or ""), ALERTA_PADRAO)
    return next(a for a in alertas.ALERTAS if a["chave"] == chave)


def alertas_por_jogador(payload):
    """{id: mensagem de alerta} de cada jogador em Alerta: o tipo escolhido no cartão (`alerta`) ou, na falta dele, o
    sugerido pelo motivo. Levanta `ErroAplicacao` se o tipo escolhido não existir."""
    from modulos.garga import alertas
    por_chave = {a["chave"]: a for a in alertas.ALERTAS}
    saida = {}
    for j in payload.get("jogadores", []):
        if j.get("acao") != ACAO_ALERTA:
            continue
        chave = str(j.get("alerta") or "")
        if chave and chave not in por_chave:
            raise ErroAplicacao("Tipo de alerta desconhecido.")
        saida[str(j["id"])] = por_chave[chave] if chave else alerta_do_motivo(payload.get("motivo_id"))
    rid = reportante_a_avisar(payload)
    if rid:
        saida[rid] = por_chave[ALERTA_REPORTANTE]
    return saida


def montar_config(payload, admin_id="", invisivel=False, staff=""):
    """Payload da Análise -> kwargs do `GargaEnforcer` (modo Toxicidade). Levanta `ErroAplicacao` se faltar algo."""
    from modulos.garga import core

    alvos = jogadores_aplicaveis(payload)
    if any(not _ID.fullmatch(jid) for jid, _ in alvos):
        raise ErroAplicacao("ID de jogador inválido (use só números).")
    if not alvos:
        raise ErroAplicacao("Nenhum jogador com cartão ou ban para aplicar.")
    prova = " ".join((payload.get("prova") or "").split())      # vários links: espaços e quebras viram um espaço só
    if not prova:
        raise ErroAplicacao("Informe o link da prova.")
    if not _PROVA.fullmatch(prova):
        raise ErroAplicacao("Cada link da prova precisa começar com http:// ou https:// (separe vários por espaço).")
    niveis = {jid: nivel for jid, nivel in alvos}
    if len(niveis) != len(alvos):
        raise ErroAplicacao("Há jogador repetido na análise.")
    motivo = str(payload.get("motivo_id") or "")
    if any(n != NIVEL_BAN for n in niveis.values()) and motivo not in dict(core.MOTIVOS_PUNICAO):
        raise ErroAplicacao("Escolha o motivo da punição.")
    partida = str(payload.get("partida") or "").strip()
    reportante = str(payload.get("reportante_id") or "").strip()
    if (partida and not _ID.fullmatch(partida)) or (reportante and not _ID.fullmatch(reportante)):
        raise ErroAplicacao("ID de partida ou de reportante inválido (use só números).")
    descricao = ((payload.get("descricao") or "").strip() or (payload.get("motivo") or "").strip() or "Toxicidade")[:LIMITE_TEXTO]
    # só o app novo manda o motivo do banimento; sem ele (Clássico) vale o padrão do motor
    motivo_ban = str(payload.get("motivo_ban") or "")
    if motivo_ban and motivo_ban not in dict(core.MOTIVOS_BAN):
        raise ErroAplicacao("Motivo de banimento desconhecido.")
    extra = {"motivo_ban": motivo_ban} if motivo_ban and NIVEL_BAN in niveis.values() else {}
    return dict(
        **extra,
        modo=core.MODO_TOXICIDADE, main_id="", smurfs_ids=[jid for jid, _ in alvos], obs_principal="", obs_smurfs="",
        admin_id=str(admin_id or ""), nivel_punicao=core.NIVEL_PADRAO, main_inativa=False, invisivel=bool(invisivel),
        nivel_por_alvo=niveis, prova=prova,
        contexto={"origem": "analise", "report_id": str(payload.get("report_id") or ""), "staff": str(staff or "")},
        # a observação interna da punição leva só "<prova> - <descrição>": partida e reportante já vão nos campos próprios
        # no BAN a observação é "<prova> - <descrição> - <URL da partida> - <URL do perfil do reportante>" (core._nota_ban)
        toxicidade={"motivo_id": motivo, "descricao": descricao, "partida_id": partida, "partida_txt": "",
                    "reportante_id": reportante, "reportante_txt": "",
                    "partida_url": f"https://gamersclub.com.br/lobby/partida/{partida}" if partida else "",
                    "reportante_url": f"https://gamersclub.com.br/player/{reportante}" if reportante else ""},
    )


ANTIJOGO_MOTIVOS = {"4", "22", "28"}     # Antijogo, Antijogo (4fun), Antijogo + Mau uso de chat (valores do site)


def partida_para_devolver_rp(payload):
    """ID da partida quando a análise puniu por antijogo (motivo do cartão ou tipo do report) e a partida é conhecida;
    senão None. Serve para oferecer, ao fim da aplicação, a devolução dos pontos daquela partida."""
    partida = str(payload.get("partida") or "").strip()
    if not _ID.fullmatch(partida):
        return None
    try:
        alertas_antijogo = any(j.get("acao") == ACAO_ALERTA and not j.get("ja_aplicado")
                               and str(j.get("alerta") or "") == "toxicidade_antijogo" for j in payload.get("jogadores", []))
        alertas_do_motivo = any(j.get("acao") == ACAO_ALERTA and not j.get("ja_aplicado") and not j.get("alerta")
                                for j in payload.get("jogadores", []))
        if not jogadores_aplicaveis(payload) and not alertas_antijogo and not alertas_do_motivo:
            return None
    except Exception:
        return None
    motivos = {str(j.get("motivo_id") or "") for j in payload.get("jogadores", [])} | {str(payload.get("motivo_id") or "")}
    tipo = unicodedata.normalize("NFKD", str(payload.get("motivo") or "")).encode("ascii", "ignore").decode().lower()
    if alertas_antijogo or motivos & ANTIJOGO_MOTIVOS or re.search(r"anti[\s-]?jogo", tipo):
        return partida
    return None


def grupos_de_punicao(payload):
    """Divide os jogadores com cartão/ban em grupos que têm o MESMO motivo, link da prova e descrição (cada jogador pode ter
    os seus; o que vem vazio usa o padrão do payload). Devolve payloads parciais, um por grupo, na ordem de chegada: cada
    um vira uma execução do motor. Sem diferenças entre os jogadores, é um grupo só (como sempre foi)."""
    padrao = (str(payload.get("motivo_id") or ""), (payload.get("prova") or "").strip(), (payload.get("descricao") or "").strip())
    grupos = []   # [chave, [jogadores]]

    def _grupo(chave):
        return next((g for g in grupos if g[0] == chave), None)

    aplicaveis = {jid for jid, _ in jogadores_aplicaveis(payload)}
    restantes = [j for j in payload.get("jogadores", []) if str(j["id"]) in aplicaveis]
    for j in restantes:
        if j.get("acao") == NIVEL_BAN:
            continue
        chave = (str(j.get("motivo_id") or padrao[0]), (j.get("nova_prova") or padrao[1]).strip(), (j.get("observacao") or padrao[2]).strip())
        g = _grupo(chave)
        if g is None:
            g = [chave, []]
            grupos.append(g)
        g[1].append(j)
    for j in restantes:   # o ban não usa motivo: entra no grupo que já tem a mesma prova e descrição, senão abre o seu
        if j.get("acao") != NIVEL_BAN:
            continue
        prova, desc = (j.get("nova_prova") or padrao[1]).strip(), (j.get("observacao") or padrao[2]).strip()
        g = next((g for g in grupos if g[0][1] == prova and g[0][2] == desc), None)
        if g is None:
            g = [("", prova, desc), []]
            grupos.append(g)
        g[1].append(j)
    return [dict(payload, jogadores=lista, motivo_id=chave[0], prova=chave[1], descricao=chave[2]) for chave, lista in grupos]


def montar_configs_alerta(payload, admin_id="", invisivel=False, staff=""):
    """Payload da Análise -> kwargs do `GargaEnforcer` em modo Alerta: uma config por tipo de alerta escolhido
    (jogadores com o mesmo tipo vão juntos). Só os jogadores marcados como Alerta."""
    from modulos.garga import alertas, core

    alvos = jogadores_alerta(payload)
    if not alvos:
        raise ErroAplicacao("Nenhum jogador com alerta para enviar.")
    if any(not _ID.fullmatch(jid) for jid in alvos):
        raise ErroAplicacao("ID de jogador inválido (use só números).")
    if len(set(alvos)) != len(alvos):
        raise ErroAplicacao("Há jogador repetido na análise.")
    por_jogador = alertas_por_jogador(payload)
    grupos = {}   # chave do alerta -> [ids], na ordem em que aparecem
    for jid in alvos:
        grupos.setdefault(por_jogador[jid]["chave"], []).append(jid)
    configs = []
    for chave, ids in grupos.items():
        alerta = next(a for a in alertas.ALERTAS if a["chave"] == chave)
        configs.append(dict(
            modo=core.MODO_ALERTA, main_id="", smurfs_ids=ids, obs_principal="", obs_smurfs="",
            admin_id=str(admin_id or ""), nivel_punicao=core.NIVEL_PADRAO, main_inativa=False, invisivel=bool(invisivel),
            nivel_por_alvo={}, prova="",
            contexto={"origem": "analise", "report_id": str(payload.get("report_id") or ""), "staff": str(staff or "")},
            toxicidade={"nome": alerta["nome"], "obs": alertas.ROTULOS_OBSERVACAO.get(alerta["chave"], alerta["nome"]),
                        "assunto": alerta["assunto"], "texto": alerta["texto"]},
        ))
    return configs


def resultado_do_report(payload):
    """(resultado, comentário) a gravar no report da GC, ou None se não há o que gravar (ninguém punido/alertado ou sem nome).

    Resultado = o mais alto entre os jogadores (Banido > Cartão N, até o Cartão 3 do dropdown > Alerta).
    Comentário = "<nome> - <o que aconteceu com cada jogador>"; quem ficou em "Nada" não entra (nada aconteceu).
    """
    from modulos.toxi import analise_report as ar
    pares = [(str(j["id"]), j["acao"]) for j in payload.get("jogadores", []) if j.get("acao") not in (None, "nada")]
    nome = str(payload.get("nome") or "").strip()
    sem_punicao = str(payload.get("resultado_sem_punicao") or "").strip()
    if sem_punicao:
        # Report Inválido/Insuficiente: só grava o resultado e "<nome> - Inválido[: motivo]". Com alguém punido junto, a
        # escolha é contraditória: para sem gravar nada.
        if sem_punicao not in RESULTADOS_SEM_PUNICAO:
            raise ErroAplicacao("Resultado do report desconhecido.")
        if pares:
            raise ErroAplicacao("O report está como Inválido/Insuficiente, mas há jogador com punição ou alerta.")
        if not nome:
            raise ErroAplicacao("Informe o seu nome antes de concluir.")
        obs = " ".join(str(payload.get("obs_resultado") or "").split())[:LIMITE_OBS_RESULTADO]
        return sem_punicao, f"{nome} - {sem_punicao}" + (f": {obs}" if obs else "")
    if not pares or not nome:
        return None
    try:
        return ar.resultado_sugerido([a for _, a in pares]), ar.gerar_comentario(nome, pares)
    except ValueError as exc:
        raise ErroAplicacao(f"Não foi possível montar o comentário do report: {exc}") from exc


def montar_config_resultado(payload, admin_id="", invisivel=False, staff=""):
    """Etapa final: kwargs do `GargaEnforcer` em modo Resultado do report (ou None se não há o que gravar)."""
    from modulos.garga import core

    info = resultado_do_report(payload)
    if info is None:
        return None
    report_id = str(payload.get("report_id") or "").strip()
    if not _ID.fullmatch(report_id):
        raise ErroAplicacao("ID do report inválido (use só números).")
    url = str(payload.get("url_report") or URL_REPORT_PADRAO.format(id=report_id))
    p = urlparse(url)
    if p.scheme != "https" or not (p.hostname or "").endswith(".gamersclub.com.br") or not url.rstrip("/").endswith(report_id):
        raise ErroAplicacao("Endereço do report inválido.")
    resultado, comentario = info
    return dict(
        modo=core.MODO_RESULTADO, main_id="", smurfs_ids=[], obs_principal="", obs_smurfs="",
        admin_id=str(admin_id or ""), nivel_punicao=core.NIVEL_PADRAO, main_inativa=False, invisivel=bool(invisivel),
        nivel_por_alvo={}, prova="",
        contexto={"origem": "analise", "report_id": report_id, "staff": str(staff or "")},
        toxicidade={"report_id": report_id, "url": url, "resultado": resultado, "comentario": comentario,
                    **({"notificar": True} if payload.get("notificar") else {})},
    )


def montar_configs(payload, admin_id="", invisivel=False, staff=""):
    """Etapas da aplicação, na ordem: cartões/ban, alertas e, por último, o resultado do report. Valida tudo antes."""
    etapas = []
    if (payload.get("alertar_reportante") and not payload.get("reportante_ja_alertado")
            and not _ID.fullmatch(str(payload.get("reportante_id") or "").strip())):
        raise ErroAplicacao("ID do denunciante inválido: desmarque o aviso ao denunciante ou confira o report.")
    if jogadores_aplicaveis(payload):
        for parte in grupos_de_punicao(payload):
            etapas.append(montar_config(parte, admin_id, invisivel, staff))
    if jogadores_alerta(payload):
        ids_punidos = {jid for jid, _ in jogadores_aplicaveis(payload)}
        if ids_punidos & set(jogadores_alerta(payload)):
            raise ErroAplicacao("Há jogador repetido na análise.")
        etapas += montar_configs_alerta(payload, admin_id, invisivel, staff)
    final = montar_config_resultado(payload, admin_id, invisivel, staff)
    numero = str(payload.get("report_id") or "").strip()
    url = str(payload.get("url_report") or URL_REPORT_PADRAO.format(id=numero)) if _ID.fullmatch(numero) else ""
    for etapa in etapas:     # o motor confere neste endereço, antes de cada gravação, se o report segue pendente
        etapa["report_url"] = url
    if not etapas and final is None:
        raise ErroAplicacao("Nenhum jogador com cartão, ban ou alerta para aplicar.")
    if final is not None:
        if etapas:
            etapas[-1]["resultado_final"] = final["toxicidade"]   # mesma abertura do navegador, sem reabrir
        else:
            etapas.append(final)   # todos já tinham recebido: só falta gravar o resultado no report
    return etapas


def executar(payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff=""):
    """Valida e inicia a aplicação em segundo plano. `ao_evento(evento)` recebe cada evento da fila do motor
    (("alvo", id, estado, detalhe), ("fim_ban", ...), ("erro", msg), ("pedir_login",) ...). Com punição e alerta no mesmo
    report, as etapas rodam uma depois da outra e `fim_ban` só chega ao final da última (um erro encerra tudo).
    Devolve um objeto com `.thread`, `.evento_login`, `.fila` e `.config`. Levanta `ErroAplicacao` ANTES de abrir qualquer coisa."""
    etapas = montar_configs(payload, admin_id, invisivel, staff)
    from modulos.garga.core import MODO_RESULTADO
    report_id = str(payload.get("report_id") or "")
    alvos_ids = [jid for jid, _ in alvos_da_aplicacao(payload)]
    grava_resultado = any(c["modo"] == MODO_RESULTADO or c.get("resultado_final") for c in etapas)
    if grava_resultado and report_id in alvos_ids:
        # o motor identifica o resultado do report pelo número dele: um jogador com o mesmo número seria confundido
        raise ErroAplicacao("O número do report é igual ao ID de um jogador. Nada foi aplicado.")
    # Trava do Clássico (G3): antes de qualquer navegador, as contas e o resultado do report entram no registro compartilhado
    trava = classico.Trava(report_id, alvos_ids + ([classico.CONTA_REPORT] if grava_resultado else []))
    try:
        trava.reservar()
    except classico.Recusado as e:
        raise ErroAplicacao(str(e)) from None
    tocadas = set()        # contas em que o motor já começou a agir: daqui em diante, na dúvida, é "incerta"
    try:
        # o navegador oculto que lê os nicks usa o mesmo perfil/lock do Garga: solta antes de abrir o das punições
        from modulos.toxi import leitor_nick
        leitor_nick.servico.encerrar(esperar=6)
        if enforcer_cls is None:
            from modulos.garga.core import GargaEnforcer as enforcer_cls
    except BaseException:
        trava.encerrar(())   # nada foi tocado ainda
        raise
    evento_login = threading.Event()
    fila = queue.Queue()   # fila da etapa em andamento (a da última, quando termina)
    falhas = []            # jogadores em que a punição/alerta falhou: com falha, o resultado NÃO é gravado no report
    rotulos = {jid: _rotulo_acao(nivel) for jid, nivel in alvos_da_aplicacao(payload)}

    def _conta(id_):
        """ID do evento -> conta do registro. O resultado do report sai com o número do report."""
        return classico.CONTA_REPORT if grava_resultado and str(id_) == report_id else str(id_)

    def _no_registro(ev):
        """Espelha no registro o que o motor fez com cada conta. Só o que é certo vira "feito" ou "não aplicada"."""
        if ev[0] == "intocada":     # a trava do report parou antes do 1º clique nesta conta: não é incerta
            tocadas.discard(_conta(ev[1]))
            trava.nao_aplicada(_conta(ev[1]))
            return
        if ev[0] != "alvo" or len(ev) < 3:
            return
        conta, estado = _conta(ev[1]), ev[2]
        if estado == "executando":
            tocadas.add(conta)
        elif estado == "concluido":
            trava.feita(conta)
        elif estado in ("falhou", "interrompido"):
            trava.incerta(conta)
        elif estado == "ignorado":
            (trava.incerta if conta in tocadas else trava.nao_aplicada)(conta)

    def _etapa(cfg, ultima):
        """Roda uma etapa até o fim. Devolve False se a aplicação deve parar (erro ou motor que sumiu)."""
        nonlocal fila
        fila = queue.Queue()
        enforcer = enforcer_cls(fila_eventos=fila, evento_login=evento_login, **cfg)
        enforcer.start()
        while True:
            try:
                ev = fila.get(timeout=1)
            except queue.Empty:
                if enforcer.is_alive():
                    continue
                ev = ("erro", "A aplicação terminou sem avisar. Confira no site antes de repetir.")
            log.info("aplicação do report %s: %s", report_id, ev[:3])
            _no_registro(ev)
            if ev[0] == "intocada":     # só para o registro: a tela não conhece
                continue
            if ev[0] == "alvo" and len(ev) > 2 and ev[2] == "falhou":
                falhas.append(ev[1])
            if ev[0] == "alvo" and len(ev) > 2 and ev[2] == "concluido" and ev[1] in rotulos:
                punicoes_aplicadas.registrar(report_id, ev[1], rotulos[ev[1]], quem=staff)
            if ev[0] == "fim_ban" and not ultima:
                enforcer.join(timeout=15)   # o motor solta o navegador no final; a próxima etapa precisa dele livre
                return True
            try:
                ao_evento(ev)
            except Exception:
                pass  # um erro da tela não pode travar a aplicação
            if ev[0] in ("fim_ban", "erro"):
                return ev[0] == "fim_ban"

    def _rodar():
        """Qualquer exceção vira um evento de erro: sem isso o diálogo ficava sem botões e o report preso em
        'aplicando'."""
        try:
            _rodar_etapas()
        except Exception as e:
            log.exception("aplicação do report %s falhou", report_id)
            try:
                ao_evento(("erro", f"A aplicação parou ({type(e).__name__}). Confira no site antes de repetir."))
            except Exception:
                pass
        finally:
            trava.encerrar(tocadas)   # o que sobrou: tocada vira "incerta" (o staff confere); o resto é liberado

    def _rodar_etapas():
        for n, cfg in enumerate(etapas):
            if falhas and (cfg["modo"] == MODO_RESULTADO or cfg.get("resultado_final")):
                # não grava "Banido/Cartão N" num report em que a punição falhou: o staff confere e conclui à mão
                destino = cfg["toxicidade"] if cfg["modo"] == MODO_RESULTADO else cfg.pop("resultado_final")
                try:
                    ao_evento(("alvo", destino["report_id"], "ignorado", "não gravado: houve falha antes"))
                except Exception:
                    pass
                if cfg["modo"] == MODO_RESULTADO:
                    try:
                        ao_evento(("fim_ban", 0, 0, "Vários", []))
                    except Exception:
                        pass
                    return
            if not _etapa(cfg, ultima=n == len(etapas) - 1):
                return

    orquestrador = threading.Thread(target=_rodar, daemon=True)
    try:
        orquestrador.start()
    except BaseException:
        trava.encerrar(())
        raise
    return type("Aplicacao", (), {"thread": orquestrador, "evento_login": evento_login, "fila": fila,
                                  "config": etapas[0], "etapas": etapas})()
