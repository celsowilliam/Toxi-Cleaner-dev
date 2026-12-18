"""Passo 8c: o Caminho real de `toxi.punir` para o `app_unico/acoes_fluxo.Fluxo`.

Ligado desde 29/11/2026 (ordem do Celso): o `__main__` chama `montar_fluxo(tokens)`. Cada PC ainda precisa do dono "novo"
no registro (`--toxi-punir app`); sem ele o fluxo responde 501.

- `montar(caso, decisao, letras)`: a ficha salva do caso + leitura AO VIVO da página do report (só leitura, com o perfil
  do navegador e o login do staff). Por letra, sai o nick e o ID salvos e os da página, lado a lado. Qualquer diferença
  (número do report, ID ou nick) deixa `divergente`. Conta já punida neste report: recusa.
  Com `avisar_denunciante` = "sim", o denunciante entra como conta "R" (ID salvo x ID do "Perfil do Reportante" da página).
- `ler_alvo(pedido)`: cabeçalho e ID de cada letra na página AGORA. Nunca devolve o que foi salvo.
- `ler_conta(pedido, letra)`: o ID que o MOTOR lê na página do jogador (a página da sessão de punição, não outra).
- `executar(pedido, guarda)`: monta a configuração com `aplicar_punicoes.montar_configs` e roda o `GargaEnforcer` com a
  porta, na mesma thread. Cada gravação passa pela `Guarda` (`gravar` por conta, `gravar_report` no fim).
  Parada antes de qualquer clique = `NadaAplicado`. Parada depois de um clique = erro (vira incerto no registro).

Log: só tipo de exceção e código. Nunca report, ID, nick, Steam ou prova.
"""
from __future__ import annotations

import contextlib
import json
import logging
import queue
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from app_unico import acoes_caso, conclusoes
from app_unico import acoes_fluxo as af
from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as casos
from app_unico.secoes.report_vivo import api as vivo
from modulos.toxi import analise_report as ar
from modulos.toxi import aplicar_punicoes as ap
from modulos.toxi import punicoes_aplicadas
from toxigarga_core.acoes.registro import NadaAplicado, RegistroAcoes

log = logging.getLogger("app_unico.caminho_novo")

TIPO = "toxi.punir"
ESPACO = "gc"
DECISOES = ("alerta", "1", "2", "3", "4", "5", "ban")               # o que a Análise sabe punir (por letra ou todas)
DECISOES_REPORT = ("invalido", "insuficiente")                       # só gravam o Resultado do report
# "alerta" só para alerta; "avisar_denunciante": "sim" ou ""; "motivo_ban" só com ban (lista `core.MOTIVOS_BAN`), senão ""
CAMPOS = ("motivo_id", "prova", "descricao", "staff", "alerta", "avisar_denunciante", "motivo_ban")
LETRA_DENUNCIANTE = "R"                                              # conta extra: o denunciante (só com avisar_denunciante = sim)
_ACAO = {"alerta": "alerta", "ban": "ban", "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}
_RESULTADO = {"invalido": "Inválido", "insuficiente": "Insuficiente"}
_RE_JOGADOR = re.compile(r"Jogador:\s*(\d+)(?:[ \t]*-[ \t]*([^\n]+))?")      # a página pode vir só com o ID (10/12)
_RE_ID = re.compile(r"[0-9]{1,12}")
ESPERA_CABECALHO_S = 15
ESPERA_LOGIN_S = 10 * 60

_denunciantes: dict = {}          # report -> ID do denunciante salvo na ficha (preenchido no `montar`)
_atual = threading.local()        # o `ler` da porta em curso, nesta thread (quem lê a página do jogador agora)
_motor_cls: Optional[Callable] = None       # teste troca; None = `modulos.garga.core.GargaEnforcer`
_ler_vivo: Optional[Callable] = None        # teste troca; None = leitura real (navegador)
_admin: Optional[Callable[[], str]] = None  # teste troca; None = prefs locais do Garga
_agora: Callable[[], float] = time.time


class LeituraIndisponivel(RuntimeError):
    """A página não pôde ser lida agora (navegador, perfil em uso, login não feito). Nada foi gravado."""


def _norm(nick) -> str:
    return " ".join(str(nick or "").split()).casefold()


# ----------------------------------------------------------------- leitura ao vivo (só leitura)
@contextlib.contextmanager
def _sessao_leitura():
    """Navegador do perfil do app, com o mesmo perfil e a mesma trava do motor. Só lê; nunca clica."""
    from playwright.sync_api import sync_playwright
    from modulos.garga import core
    from toxigarga_core.seguranca.perfil_lock import PerfilOcupado, usar_perfil
    try:
        with usar_perfil(core.SESSAO_PATH, lock_local=core._lock_navegador):
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge", headless=False,
                                                           no_viewport=True, args=core._args_navegador(True))
                try:
                    yield ctx
                finally:
                    core._fechar(ctx)
    except PerfilOcupado:
        raise LeituraIndisponivel("perfil em uso") from None


def _ler_report_real(numero: str) -> Tuple[Optional[str], List[Tuple[str, str]], Tuple[str, str]]:
    """(número do cabeçalho, [(ID, nick)] dos jogadores do report, na ordem da página, (ID, nick) do denunciante)."""
    from modulos.garga import core
    from toxigarga_core.seguranca.login import LoginNaoFeito
    url = ap.URL_REPORT_PADRAO.format(id=numero)
    with _sessao_leitura() as ctx:
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            pagina.goto(url, wait_until="domcontentloaded", timeout=15000)
            if core._pagina_em_login(pagina):
                # a janela vem sozinha para a frente; o staff entra e o robô só observa (F3). 10 min sem login: nada é lido
                core.esperar_login_na_janela(pagina, url, espera_max_s=ESPERA_LOGIN_S)
            fim = time.monotonic() + ESPERA_CABECALHO_S
            texto = ""
            while True:
                texto = pagina.inner_text("body", timeout=5000)
                if core.numero_do_report(texto) is not None or time.monotonic() >= fim:
                    break
                pagina.wait_for_timeout(300)
        except LoginNaoFeito:
            raise LeituraIndisponivel("login não feito") from None
        except Exception as erro:
            log.warning("leitura da página falhou (%s)", type(erro).__name__)
            raise LeituraIndisponivel("página indisponível") from None
    jogadores = [(m.group(1), (m.group(2) or "").strip()) for m in _RE_JOGADOR.finditer(texto)]
    # "Perfil do Reportante": o ID (e o nick, se a página mostrar). Mesma leitura que a Análise usa.
    rep = ar.extrair_dados_report(texto)
    return core.numero_do_report(texto), jogadores, (rep["perfil_reportante"], rep["nick_reportante"])


def _lendo(numero: str) -> Tuple[Optional[str], List[Tuple[str, str]], Tuple[str, str]]:
    leitor = _ler_vivo or _ler_report_real
    try:
        return leitor(numero)
    except LeituraIndisponivel:
        raise ErroDeRota(503, "leitura_indisponivel") from None


# ----------------------------------------------------------------- montagem (1)
CAMPOS_POR_LETRA = ("motivo_id", "prova", "descricao", "alerta")     # o que a Análise deixa variar de jogador para jogador


def _por_letra(dados: dict) -> dict:
    """`dados["por_letra"]` (JSON, opcional): {letra: {motivo_id, prova, descricao, alerta}}. Vazio = vale o geral."""
    try:
        valor = json.loads(dados.get("por_letra") or "{}")
        ok = isinstance(valor, dict) and all(
            isinstance(v, dict) and set(v) <= set(CAMPOS_POR_LETRA) and all(isinstance(x, str) for x in v.values())
            for v in valor.values())
    except ValueError:
        ok = False
    if not ok:
        raise ErroDeRota(400, "dados_invalidos")
    return valor


def sem_limpeza_rodando() -> None:
    from app_unico.secoes.limpar_toxi import api as limpeza
    if limpeza.rodando():
        raise ErroDeRota(409, "outra_acao_em_andamento")


def _conferir_por_letra(decisao, dados: dict) -> None:
    from modulos.garga import alertas, core
    por_letra = _por_letra(dados)
    if por_letra and (not isinstance(decisao, dict) or not set(por_letra) <= set(decisao)):
        raise ErroDeRota(400, "dados_invalidos")
    for v in por_letra.values():
        if any(len(x) > 2000 for x in v.values()):
            raise ErroDeRota(400, "texto_longo_demais")
        if v.get("motivo_id") and v["motivo_id"] not in dict(core.MOTIVOS_PUNICAO):
            raise ErroDeRota(400, "motivo_invalido")
        if v.get("alerta") and v["alerta"] not in {a["chave"] for a in alertas.ALERTAS}:
            raise ErroDeRota(400, "alerta_invalido")
        if not all(re.fullmatch(r"https?://\S+", u) for u in v.get("prova", "").split()):
            raise ErroDeRota(400, "prova_invalida")


def _conferir_motivo_ban(decisao, dados: dict) -> None:
    """Ban exige um motivo da lista fechada; sem ban o campo vem vazio. Nunca há padrão silencioso."""
    from modulos.garga import core
    valores = decisao.values() if isinstance(decisao, dict) else (decisao,)
    motivo = dados.get("motivo_ban", "")
    if "ban" not in valores:
        if motivo:
            raise ErroDeRota(400, "motivo_ban_sem_ban")
    elif not motivo:
        raise ErroDeRota(400, "motivo_ban_obrigatorio")
    elif motivo not in dict(core.MOTIVOS_BAN):
        raise ErroDeRota(400, "motivo_ban_invalido")


def montar(caso: str, decisao: str, letras: Tuple[str, ...], dados: Optional[dict] = None) -> af.Pedido:
    dados = dados or {}
    avisar = dados.get("avisar_denunciante", "")
    if avisar not in ("", "sim"):
        raise ErroDeRota(400, "dados_invalidos")
    _conferir_motivo_ban(decisao, dados)
    _conferir_por_letra(decisao, dados)
    sem_limpeza_rodando()
    base = acoes_caso.montar_do_caso(caso, decisao, letras)          # recusas da ficha salva (400/409)
    numero = base.report
    item = vivo.achar(caso)
    salvos = casos._jogadores(item)                                  # mesma ordem de montar_do_caso (letra = posição)
    rep_salvo = str(((item.get("registro") or {}).get("reportante")) or "").strip()
    if avisar and decisao in DECISOES_REPORT:                       # Inválido/Insuficiente não tem punição a avisar
        raise ErroDeRota(409, "denunciante_sem_punicao")
    numero_pagina, pagina, (rep_pagina, rep_nick) = _lendo(numero)

    divergente = numero_pagina != numero
    linhas = []
    for letra in sorted(letras):
        pos = casos.LETRAS.index(letra)
        s_id = str(salvos[pos].get("id") or "").strip()
        s_nick = str(salvos[pos].get("nick") or "")
        p_id, p_nick = pagina[pos] if pos < len(pagina) else ("", "")
        # o ID prova quem é; se a página mostra o nick, ele também tem de bater (página só com o ID: vale o ID)
        bate = bool(p_id) and p_id == s_id and (not p_nick or _norm(p_nick) == _norm(s_nick))
        divergente = divergente or not bate
        linhas.append({"letra": letra, "salvo": {"id": s_id, "nick": s_nick}, "pagina": {"id": p_id, "nick": p_nick},
                       "bate": bate})

    ja = punicoes_aplicadas.consultar(numero)
    contas = dict(base.contas)
    if avisar:
        # o denunciante: o ID salvo tem de bater com o da página. O nick não é salvo no registro: não entra na conta.
        reportados = {str(j.get("id") or "").strip() for j in salvos} | {p[0] for p in pagina}
        if (rep_salvo and rep_salvo in reportados) or (rep_pagina and rep_pagina in reportados):
            raise ErroDeRota(409, "denunciante_reportado")
        if rep_salvo in ja:
            raise ErroDeRota(409, "denunciante_ja_avisado")
        bate = bool(rep_pagina) and rep_pagina == rep_salvo
        divergente = divergente or not bate
        linhas.append({"letra": LETRA_DENUNCIANTE, "salvo": {"id": rep_salvo, "nick": ""},
                       "pagina": {"id": rep_pagina, "nick": rep_nick}, "bate": bate})
        contas[LETRA_DENUNCIANTE] = rep_salvo

    if any(base.contas[x] in ja for x in letras):
        raise ErroDeRota(409, "conta_ja_punida_neste_report")
    # vai no campo obrigatório "denunciantes" do cartão, com ou sem a opção de notificar. Fica só aqui no servidor: o
    # `resumo` vai para a tela, que recusa qualquer campo a mais
    _denunciantes[numero] = rep_salvo if _RE_ID.fullmatch(rep_salvo) else ""
    resumo = {"numero": numero, "numero_na_pagina": numero_pagina or "", "letras": linhas}
    return af.Pedido(numero, contas, resumo, _agora(), divergente)


# ----------------------------------------------------------------- leitura do alvo (2) e do jogador (3)
def ler_alvo(pedido: af.Pedido) -> af.Prova:
    numero_pagina, pagina, (rep_pagina, _) = _lendo(pedido.report)
    contas = {}
    for letra in pedido.contas:
        if letra == LETRA_DENUNCIANTE:                              # o denunciante é lido no "Perfil do Reportante"
            contas[letra] = rep_pagina
            continue
        pos = casos.LETRAS.index(letra)
        if pos < len(pagina):
            contas[letra] = pagina[pos][0]
    return af.Prova(numero_pagina or "", contas)


def ler_conta(pedido: af.Pedido, letra: str) -> str:
    """Quem chama é a Guarda, dentro da porta: o ID que o motor lê na página que ele tem aberta AGORA."""
    ler = getattr(_atual, "ler", None)
    if ler is None:
        raise LeituraIndisponivel("sem página do motor nesta thread")
    return str(ler() or "")


# ----------------------------------------------------------------- execução (4)
def _payload(pedido: af.Pedido, decisao, dados: dict) -> dict:
    if isinstance(decisao, str) and decisao in _RESULTADO:
        jogadores, sem_punicao = [], _RESULTADO[decisao]
    else:
        letras_caso = [x for x in pedido.contas if x != LETRA_DENUNCIANTE]
        escolha = decisao if isinstance(decisao, dict) else {x: decisao for x in letras_caso}
        proprios = _por_letra(dados)
        jogadores = [{"id": pedido.contas[x], "acao": _ACAO[v],
                      "alerta": (proprios.get(x, {}).get("alerta") or dados["alerta"]) if v == "alerta" else "",
                      "motivo_id": proprios.get(x, {}).get("motivo_id", ""), "nova_prova": proprios.get(x, {}).get("prova", ""),
                      "observacao": proprios.get(x, {}).get("descricao", "")}
                     for x, v in sorted(escolha.items())]
        sem_punicao = ""
    # o denunciante (conta R) só existe com "sim": então é ele que o motor avisa, com o mesmo payload da Análise
    reportante = pedido.contas.get(LETRA_DENUNCIANTE, "")
    return {"report_id": pedido.report, "aplicavel": True, "nome": dados["staff"], "motivo_id": dados["motivo_id"],
            "motivo": "", "prova": dados["prova"], "descricao": dados["descricao"], "partida": "",
            "reportante_id": reportante or _denunciantes.get(pedido.report, ""),
            "alertar_reportante": bool(reportante), "reportante_ja_alertado": False, "resultado_sem_punicao": sem_punicao,
            "obs_resultado": "", "jogadores": jogadores, "motivo_ban": dados.get("motivo_ban", "")}


def _admin_id() -> str:
    if _admin is not None:
        return _admin()
    try:
        from modulos.garga import core
        return str((core.load_local_prefs() or {}).get("admin_id", ""))
    except Exception:
        return ""


def _configs(pedido: af.Pedido, decisao, dados: dict) -> list:
    """Configurações do motor, validadas ANTES de qualquer navegador. Qualquer recusa é `NadaAplicado`."""
    from modulos.garga import core
    try:
        etapas = ap.montar_configs(_payload(pedido, decisao, dados), admin_id=_admin_id(), invisivel=False,
                                   staff=dados["staff"])
    except ap.ErroAplicacao:
        raise NadaAplicado("configuração recusada") from None
    from app_unico.secoes.punir.rascunho import sem_observacao
    for c in etapas:
        if c["modo"] == core.MODO_ALERTA:                # só no app novo: o antigo continua gravando a observação
            c["toxicidade"]["sem_observacao"] = sem_observacao(c["toxicidade"]["nome"])
    tem_resultado = any(c["modo"] == core.MODO_RESULTADO or c.get("resultado_final") for c in etapas)
    if not etapas or not tem_resultado:              # o Resultado é sempre gravado: sem ele, a Guarda nunca fecha
        raise NadaAplicado("sem resultado para gravar")
    return etapas


class _Porta:
    """A porta do motor, ligada à Guarda. Cada `conta` vira uma letra; o `report` vira o Resultado."""

    def __init__(self, guarda: af.Guarda, pedido: af.Pedido, rotulos: Optional[Dict[str, str]] = None):
        self._guarda = guarda
        self._report, self._rotulos = pedido.report, dict(rotulos or {})
        self._letra = {v: k for k, v in pedido.contas.items()}

    def conta(self, alvo_id, ler, clicar, assentar):
        letra = self._letra.get(str(alvo_id))
        if letra is None:
            raise RuntimeError("conta fora do pedido")
        _atual.ler = ler                             # ler_conta (dentro da Guarda) relê a página deste motor
        try:
            resultado = self._guarda.gravar(letra, clicar, assentar)
        finally:
            _atual.ler = None                        # fora da porta não há página para ler: nada vaza para a próxima
        # só depois de provada, como no Clássico: o "já aplicado" dos dois apps (inclusive o aviso ao denunciante)
        punicoes_aplicadas.registrar(self._report, str(alvo_id), self._rotulos.get(str(alvo_id), "Aplicada"),
                                     quem=self._guarda.dados.get("staff", ""))
        return resultado

    def report(self, ler_numero, clicar, assentar):
        return self._guarda.gravar_report(clicar, assentar, ler_numero)


def _parou(guarda: af.Guarda, motivo: str):
    """Antes de qualquer clique: nada foi aplicado. Depois de um: incerto (o registro guarda como incerto)."""
    if not guarda.tocou:
        raise NadaAplicado(motivo)
    raise RuntimeError(motivo)


def _anotar(pedido: af.Pedido, dados: dict, cfg: dict, evento) -> None:
    """A punição do report também entra no histórico local (cifrado) da tela Punir, com o nick lido e o motivo."""
    try:
        from app_unico import caminho_garga
        from modulos.garga import core
        alvo = str(evento[1])
        letra = next((k for k, v in pedido.contas.items() if str(v) == alvo), "")
        nick = next((x["pagina"]["nick"] for x in pedido.resumo.get("letras", []) if x["letra"] == letra), "")
        extra = dict(evento[4]) if len(evento) > 4 else {}
        motivo = dados.get("motivo_ban") if extra.get("nivel") == "ban" else \
            dict(core.MOTIVOS_PUNICAO).get(str(dados.get("motivo_id")), "")
        from app_unico import guardados
        salvo = guardados.ler(pedido.report)
        partida = str(salvo[0].get("id_partida", "")) if salvo else ""
        caminho_garga._salvar_registro(alvo, *evento[2:4], {**extra, "nick": nick, "motivo": motivo or "", "partida": partida})
    except Exception as falha:                       # o registro local não pode mudar o resultado da ação
        log.warning("histórico local não gravado (%s)", type(falha).__name__)


def executar(pedido: af.Pedido, guarda: af.Guarda):
    etapas = _configs(pedido, guarda.decisao, guarda.dados)
    if _motor_cls is None:
        from modulos.garga import core
        classe = core.GargaEnforcer
    else:
        classe = _motor_cls
    payload = _payload(pedido, guarda.decisao, guarda.dados)
    porta = _Porta(guarda, pedido, {i: ap._rotulo_acao(n) for i, n in ap.alvos_da_aplicacao(payload)})
    fila: queue.Queue = queue.Queue()
    for cfg in etapas:
        try:
            classe(fila_eventos=fila, evento_login=threading.Event(), porta=porta, **cfg).run()
        except Exception as erro:
            log.warning("motor parou (%s)", type(erro).__name__)
            _parou(guarda, "motor parou")
        erro = None
        while not fila.empty():
            evento = fila.get()
            if evento[0] == "erro":
                erro = True
            elif evento[0] == "registro_salvo":
                _anotar(pedido, guarda.dados, cfg, evento)
        if erro:                                     # o motor não levanta: o erro chega pela fila
            _parou(guarda, "gravação parada")
    if not guarda.completa:
        _parou(guarda, "execução incompleta")
    return {"etapas": len(etapas)}


def ao_concluir(pedido: af.Pedido, decisao, dados: dict) -> None:
    """Para o check verde da equipe: resultado e punição por letra, sem nome nem ID."""
    if isinstance(decisao, str) and decisao in _RESULTADO:
        conclusoes.registrar(pedido.report, _RESULTADO[decisao], "", dados["staff"])
        return
    payload = _payload(pedido, decisao, dados)
    letra = {str(v): k for k, v in pedido.contas.items() if k != LETRA_DENUNCIANTE}
    dadas = sorted((letra[str(i)], ap._rotulo_acao(n)) for i, n in ap.alvos_da_aplicacao(payload) if str(i) in letra)
    gravado = ap.resultado_do_report(payload)
    conclusoes.registrar(pedido.report, gravado[0] if gravado else "Concluído",
                         "; ".join(f"{x}: {r}" for x, r in dadas), dados["staff"])


# ----------------------------------------------------------------- montagem do fluxo (o `__main__` chama)
CAMINHO = af.Caminho(
    decisoes=DECISOES, espaco=ESPACO, montar=montar, ler_alvo=ler_alvo, executar=executar,
    por_letra=True, decisoes_report=DECISOES_REPORT, grava_report=True, ler_conta=ler_conta, campos=CAMPOS,
    letra_extra=LETRA_DENUNCIANTE, montar_com_dados=True, opcionais=("por_letra",), ao_concluir=ao_concluir,
)


def montar_fluxo(tokens, registro: Callable[[], RegistroAcoes] = RegistroAcoes):
    """O Fluxo com os caminhos reais ligados (`donos.PODE_SER_DO_APP`). Cada um ainda depende do dono "novo" deste PC.
    Resolver ação "incerta" também está ligado (a TelaIncertas), em dois passos.
    Usa o mesmo relógio de `ficha_lida_em` (`_agora`): sem isso a validade da ficha não bateria."""
    from app_unico import caminho_escritas, caminho_garga, caminho_replay, caminho_resultado  # eles importam este módulo
    caminhos = {TIPO: CAMINHO, **caminho_garga.CAMINHOS, **caminho_escritas.CAMINHOS, **caminho_replay.CAMINHOS,
                **caminho_resultado.CAMINHOS}
    from app_unico.secoes.punir import api as punir
    punir.LER_NICK = caminho_garga.ler_nick
    return af.Fluxo(tokens, caminhos, registro, agora=_agora, resolver_incertos=True)
