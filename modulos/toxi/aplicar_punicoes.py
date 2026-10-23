"""Aplica DE VERDADE as punições decididas na Análise (cartões C1..C5 e ban), pelo mesmo motor do Garga.

A Análise só decide (jogador -> punição, prova, motivo). Aqui a decisão vira a configuração do `GargaEnforcer` em modo
Toxicidade, que abre o navegador, entra no perfil de cada jogador e preenche o formulário de punição/ban do admin.
Regras de segurança:
- nada roda sem `executar(...)`, e a tela só o chama depois da confirmação explícita do staff;
- "nada" e "alerta" NÃO são aplicados aqui (o alerta tem mensagem própria, feita pelo Garga);
- a configuração é validada antes de abrir o navegador (motivo, prova, jogadores), sem tocar na rede;
- os eventos do motor chegam por uma fila própria e são repassados ao `ao_evento` da tela.
"""
import queue
import re
import threading

NIVEL_BAN = "ban"
NIVEIS_CARTAO = (1, 2, 3, 4, 5)
_ID = re.compile(r"\d{1,12}")          # IDs da GC são só números: nada de "/", "?" ou texto na URL do admin
_PROVA = re.compile(r"https?://[^\s<>\"']{4,500}", re.IGNORECASE)
LIMITE_TEXTO = 2000


class ErroAplicacao(ValueError):
    """Dados da análise que impedem aplicar (mensagem pronta para mostrar ao staff)."""


def jogadores_aplicaveis(payload):
    """[(id, nivel)] dos jogadores que realmente recebem punição: nivel = '1'..'5' ou 'ban'. Ignora nada/alerta."""
    saida = []
    for j in payload.get("jogadores", []):
        acao = j.get("acao")
        if acao == NIVEL_BAN:
            saida.append((str(j["id"]), NIVEL_BAN))
        elif isinstance(acao, int) and acao in NIVEIS_CARTAO:
            saida.append((str(j["id"]), str(acao)))
    return saida


def ignorados(payload):
    """[(id, rotulo)] dos jogadores que a aplicação não toca (nada/alerta), para a tela avisar."""
    return [(str(j["id"]), "Alerta (envie pelo Garga)" if j.get("acao") == "alerta" else "Nada")
            for j in payload.get("jogadores", []) if j.get("acao") in ("nada", "alerta")]


def montar_config(payload, admin_id="", invisivel=False, staff=""):
    """Payload da Análise -> kwargs do `GargaEnforcer` (modo Toxicidade). Levanta `ErroAplicacao` se faltar algo."""
    from modulos.garga import core

    alvos = jogadores_aplicaveis(payload)
    if any(not _ID.fullmatch(jid) for jid, _ in alvos):
        raise ErroAplicacao("ID de jogador inválido (use só números).")
    if not alvos:
        raise ErroAplicacao("Nenhum jogador com cartão ou ban para aplicar.")
    prova = (payload.get("prova") or "").strip()
    if not prova:
        raise ErroAplicacao("Informe o link da prova.")
    if not _PROVA.fullmatch(prova):
        raise ErroAplicacao("O link da prova precisa começar com http:// ou https://.")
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
    return dict(
        modo=core.MODO_TOXICIDADE, main_id="", smurfs_ids=[jid for jid, _ in alvos], obs_principal="", obs_smurfs="",
        admin_id=str(admin_id or ""), nivel_punicao=core.NIVEL_PADRAO, main_inativa=False, invisivel=bool(invisivel),
        nivel_por_alvo=niveis, prova=prova,
        contexto={"origem": "analise", "report_id": str(payload.get("report_id") or ""), "staff": str(staff or "")},
        toxicidade={"motivo_id": motivo, "descricao": descricao, "partida_id": partida, "partida_txt": partida,
                    "reportante_id": reportante, "reportante_txt": reportante},
    )


def executar(payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff=""):
    """Valida e inicia a aplicação em segundo plano. `ao_evento(evento)` recebe cada evento da fila do motor
    (("alvo", id, estado, detalhe), ("fim_ban", ...), ("erro", msg), ("pedir_login",) ...). Devolve o `SimpleNamespace`-like
    com `.thread`, `.evento_login` e `.fila`. Levanta `ErroAplicacao` ANTES de abrir qualquer coisa."""
    cfg = montar_config(payload, admin_id, invisivel, staff)
    # o navegador oculto que lê os nicks usa o mesmo perfil/lock do Garga: solta antes de abrir o das punições
    from modulos.toxi import leitor_nick
    leitor_nick.servico.encerrar(esperar=6)
    if enforcer_cls is None:
        from modulos.garga.core import GargaEnforcer as enforcer_cls
    fila = queue.Queue()
    evento_login = threading.Event()
    enforcer = enforcer_cls(fila_eventos=fila, evento_login=evento_login, **cfg)

    def _repassar():
        while True:
            ev = fila.get()
            if ev is None:
                return
            try:
                ao_evento(ev)
            except Exception:
                pass  # um erro da tela não pode travar a aplicação
            if ev[0] in ("fim_ban", "erro"):
                return

    drenar = threading.Thread(target=_repassar, daemon=True)
    drenar.start()
    enforcer.start()
    return type("Aplicacao", (), {"thread": enforcer, "evento_login": evento_login, "fila": fila, "config": cfg})()
