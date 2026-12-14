"""Caminho real de `garga.punir` e `smurf.punir` (D1/D2): punição sem report, a partir do rascunho da seção Punir.

Ligado no código em 30/11/2026 (ordem do Celso): `caminho_novo.montar_fluxo` registra. Cada PC ainda precisa do dono
"novo" no registro (`--chave TIPO app`); sem ele o app responde 501.

- `montar`: o rascunho guardado + leitura AO VIVO de cada conta (a mesma ficha do Painel: EMAC e Admin GC). A tela manda
  só o identificador do rascunho e as letras. Conta que não deu para ler, repetida, ou smurf já banida: recusa.
- `ler_alvo`: abre o admin de cada conta AGORA e confere o ID (e que a smurf continua sem ban).
- `executar`: o `GargaEnforcer` com a porta, que grava cada conta por `guarda.gravar`. Antes de qualquer clique = não
  aplicado; depois = incerto.
- Sem report: a chave do registro é a modalidade e o dia (`classico.chave_manual`).

Log: só tipo de exceção e código. Nunca ID, nick, Steam ou prova.
"""
from __future__ import annotations

import secrets
import contextlib
import functools
import logging
import queue
import threading
import time
from datetime import datetime
from typing import Callable, Dict, Optional, Tuple

from app_unico import guardar_demo
from app_unico import acoes_fluxo as af
from app_unico import caminho_novo
from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import api as secao
from app_unico.secoes.punir import rascunho
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import NadaAplicado

log = logging.getLogger("app_unico.caminho_garga")

ESPACO = "gc"
SMURFS_QUE_NAO_PODEM_ESTAR_BANIDAS = "smurf"

_atual = threading.local()
_motor_cls: Optional[Callable] = None       # teste troca; None = `modulos.garga.core.GargaEnforcer`
_ler_contas: Optional[Callable] = None      # teste troca; None = leitura real (navegador)
_conferir: Optional[Callable] = None        # teste troca; None = leitura real (navegador)
_agora: Callable[[], float] = time.time


class ContaNaoLida(RuntimeError):
    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.codigo = codigo


# ----------------------------------------------------------------- leitura ao vivo (só leitura)
def _ler_contas_real(entradas) -> Dict[str, dict]:
    """entrada digitada (ID da GC ou Steam64) -> {id, nick, banido}. Na dúvida, ContaNaoLida."""
    from modulos.garga import core
    from modulos.garga.painel_smurf import contas, leitor_par
    saida = {}
    with caminho_novo._sessao_leitura() as ctx:
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        for entrada in entradas:
            def ler(entrada=entrada):
                steam = entrada if core.eh_id_steam(entrada) else contas.resolver_steam(pagina, entrada)
                return steam, contas.ler_conta(pagina, steam)

            try:
                try:
                    steam, ficha = ler()
                    onde = leitor_par.onde_pediu_login(ficha)
                except contas.Falha as erro:
                    if str(erro) != "login":
                        raise
                    onde, ficha = "admin", {"emac": {"gc_id": entrada}}
                if onde:                      # o staff entra na janela e a leitura continua sozinha
                    _entrar(core, pagina, onde, ficha)
                    steam, ficha = ler()
                    if leitor_par.onde_pediu_login(ficha):
                        raise ContaNaoLida("login")
            except contas.Falha as erro:
                raise ContaNaoLida("login" if str(erro) == "login" else "conta_nao_lida") from None
            emac, admin = ficha.get("emac"), ficha.get("admin")
            gc = str((emac or {}).get("gc_id") or "")
            if not gc.isdigit() or (not core.eh_id_steam(entrada) and gc != entrada):
                raise ContaNaoLida("conta_nao_lida")
            if admin is None:
                raise ContaNaoLida("admin_nao_lido")
            saida[entrada] = {"id": gc, "nick": str(emac.get("nick") or ""), "banido": admin.get("banido") is True,
                              "steam": str(steam)}
    return saida


JS_NICK_ADMIN = "() => { const h = document.querySelector('.page-heading h2'); return h ? h.textContent.trim() : ''; }"


def _ler_gc_real(entradas, entrar: bool = True) -> Dict[str, dict]:
    """TOXICIDADE: só o admin da GC, como o app antigo. O EMAC nunca é aberto (08/12: o login dele travava o envio)."""
    from modulos.garga import core
    from modulos.garga.painel_smurf import contas
    saida = {}
    with caminho_novo._sessao_leitura() as ctx:
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        for gc in entradas:
            if not gc.isdigit() or core.eh_id_steam(gc):
                raise ContaNaoLida("conta_nao_lida")
            url = f"{core.GC_BASE}/admins/membros/view/{gc}"
            try:
                try:
                    contas._abrir(pagina, url, gc)
                except contas.Falha as erro:
                    if str(erro) != "login" or not entrar:
                        raise
                    _entrar(core, pagina, "admin", {"emac": {"gc_id": gc}})       # "admin": o login é o da GC
                    contas._abrir(pagina, url, gc)
                dados = pagina.evaluate(contas.JS_ADMIN_CONTA) or {}
                nick = str(pagina.evaluate(JS_NICK_ADMIN) or "")
            except contas.Falha as erro:
                raise ContaNaoLida("login" if str(erro) == "login" else "conta_nao_lida") from None
            if str(core._id_do_perfil_aberto(pagina) or "") != gc:
                raise ContaNaoLida("conta_nao_lida")
            steams = dados.get("steams") or []
            saida[gc] = {"id": gc, "nick": nick, "banido": contas.ban_do_admin(dados).get("banido") is True,
                         "steam": str(steams[0]) if len(steams) == 1 else ""}
    return saida


class _SemTela:
    """O "estado" que `pedir_login` espera: aqui o aviso da tela vem de `nucleo/login`."""
    cancelar = threading.Event()

    def atualizar(self, **_):
        pass


def _entrar(core, pagina, onde, ficha) -> None:
    from modulos.garga.painel_smurf import leitor_par
    try:
        leitor_par.pedir_login(core, type("A", (), {"login_ok": False})(), pagina, onde, ficha, _SemTela(), True)
    except PermissionError:
        raise ContaNaoLida("login") from None


def _conferir_real(ids) -> Dict[str, dict]:
    """ID da GC -> {id, banido} lidos AGORA no admin do membro. Só abre e lê."""
    from modulos.garga import core
    from modulos.garga.painel_smurf import contas
    saida = {}
    with caminho_novo._sessao_leitura() as ctx:
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        for gc in ids:
            url = f"{core.GC_BASE}/admins/membros/view/{gc}"
            try:
                try:
                    contas._abrir(pagina, url, gc)
                except contas.Falha as erro:
                    if str(erro) != "login":
                        raise
                    _entrar(core, pagina, "admin", {"emac": {"gc_id": gc}})
                    contas._abrir(pagina, url, gc)
                ban = contas.ban_do_admin(pagina.evaluate(contas.JS_ADMIN_CONTA) or {})
            except contas.Falha as erro:
                raise ContaNaoLida("login" if str(erro) == "login" else "conta_nao_lida") from None
            visto = core._id_do_perfil_aberto(pagina)
            saida[gc] = {"id": str(visto or ""), "banido": ban.get("banido") is True}
    return saida


def _lendo(funcao, real, alvos) -> dict:
    try:
        return (funcao or real)(list(alvos))
    except ContaNaoLida as erro:
        if erro.codigo == "login":
            raise ErroDeRota(503, "leitura_indisponivel") from None
        raise ErroDeRota(409, erro.codigo) from None
    except caminho_novo.LeituraIndisponivel:
        raise ErroDeRota(503, "leitura_indisponivel") from None
    except ErroDeRota:
        raise
    except Exception as erro:
        log.warning("leitura das contas falhou (%s)", type(erro).__name__)
        raise ErroDeRota(503, "leitura_indisponivel") from None


def ler_nick(entrada: str) -> dict:
    """O nick de uma conta, lido enquanto o formulário é preenchido. Só abre e lê; a conferência do envio é outra."""
    caminho_novo.sem_limpeza_rodando()
    # em segundo plano nunca se abre janela de login: sem sessão, a tela libera o botão só com o ID
    lida = _lendo(_ler_contas, functools.partial(_ler_gc_real, entrar=False), [entrada]).get(entrada) or {}
    if not lida.get("id"):
        raise ErroDeRota(409, "conta_nao_lida")
    return {"entrada": entrada, "id": str(lida["id"]), "nick": str(lida.get("nick", ""))}


def _leitor_de(modalidade: str, entradas):
    """Punir com ID da GC só usa a GC: o EMAC (login com 2 etapas) só entra quando a conta foi digitada como Steam64,
    porque só ele traduz Steam64 em ID da GC (pedido do Celso, 14/12: ban de smurf sem EMAC)."""
    so_gc = all(e.isdigit() and len(e) <= 12 for e in entradas)
    return _ler_gc_real if so_gc or modalidade in ("toxicidade", "alerta") else _ler_contas_real


def _nao_pode_estar_banida(linha: dict) -> bool:
    return linha["papel"] == SMURFS_QUE_NAO_PODEM_ESTAR_BANIDAS


# ----------------------------------------------------------------- montagem (1)
def montar(tipo: str, caso: str, decisao: str, letras: Tuple[str, ...]) -> af.Pedido:
    from app_unico import caminho_novo
    caminho_novo.sem_limpeza_rodando()                      # com o robô rodando nada grava no site
    r = rascunho.buscar(caso)
    if r is None:
        raise ErroDeRota(404, "rascunho_vencido")
    if r.tipo != tipo:
        raise ErroDeRota(409, "tipo_diferente")
    if tuple(sorted(letras)) != tuple(sorted(r.contas)):          # a punição é a do rascunho inteiro, nunca um pedaço
        raise ErroDeRota(400, "letras_invalidas")
    entradas = [x["entrada"] for x in r.linhas]
    leitor = _leitor_de(r.modalidade, entradas)
    if r.modalidade == "alerta" and all(e.isdigit() and len(e) <= 12 for e in entradas):
        vivas = {e: {"id": e} for e in entradas}        # alerta não abre o admin: a conta é conferida no perfil, no envio
    else:
        vivas = _lendo(_ler_contas, leitor, entradas)
    linhas, steams = [], []
    for x in r.linhas:
        lida = vivas.get(x["entrada"]) or {}
        if not lida.get("id"):
            raise ErroDeRota(409, "conta_nao_lida")
        if _nao_pode_estar_banida(x) and lida.get("banido") is not False:
            raise ErroDeRota(409, "smurf_ja_banida")
        if lida.get("steam"):
            steams.append(str(lida["steam"]))
        linhas.append({**x, "id": str(lida["id"]), "nick": str(lida.get("nick", "")), "banido": bool(lida.get("banido"))})
    ids = [x["id"] for x in linhas]
    if len(set(ids)) != len(ids):                                 # Steam64 e ID da GC da mesma pessoa
        raise ErroDeRota(409, "conta_repetida")
    if len(set(steams)) != len(steams):                           # dois IDs da GC com a mesma Steam: parar
        raise ErroDeRota(409, "mesma_steam")
    resumo = {"modalidade": r.modalidade, "nome": next(m[1] for m in rascunho.MODALIDADES if m[0] == r.modalidade),
              "rascunho": r.caso, "linhas": linhas, "textos": dict(r.textos), "avisos": list(r.avisos),
              "admin_id": r.cfg["admin_id"]}
    return af.Pedido("", {x["letra"]: x["id"] for x in linhas}, resumo, _agora())


def chave(pedido: af.Pedido) -> str:
    chave_do_dia = classico.chave_manual(pedido.resumo["modalidade"], _agora())
    if pedido.resumo["modalidade"] == "alerta":
        # alerta é só mensagem: o staff pode mandar de novo à mesma conta (pedido do Celso, 08/12); chave própria por envio
        return f"{chave_do_dia}-{secrets.token_hex(4)}"
    return chave_do_dia


# ----------------------------------------------------------------- leitura do alvo (2) e do jogador (3)
def ler_alvo(pedido: af.Pedido) -> af.Prova:
    linhas = {x["letra"]: x for x in pedido.resumo["linhas"]}
    if pedido.resumo["modalidade"] == "alerta":
        return af.Prova("", dict(pedido.contas))          # idem: sem passar pelo admin antes de enviar
    vivas = _lendo(_conferir, _conferir_real, [pedido.contas[x] for x in sorted(pedido.contas)])
    contas = {}
    for letra, gc in pedido.contas.items():
        lida = vivas.get(gc) or {}
        if _nao_pode_estar_banida(linhas[letra]) and lida.get("banido") is not False:
            continue                                              # ficou banida (ou não dá para saber): não é prova
        contas[letra] = str(lida.get("id") or "")
    return af.Prova("", contas)


def ler_conta(pedido: af.Pedido, letra: str) -> str:
    ler = getattr(_atual, "ler", None)
    if ler is None:
        raise caminho_novo.LeituraIndisponivel("sem página do motor nesta thread")
    return str(ler() or "")


# ----------------------------------------------------------------- execução (4)
def _cfg_do_motor(r: rascunho.Rascunho, linhas) -> dict:
    """O `cfg` do rascunho com as contas trocadas pelo ID da GC que foi conferido na tela."""
    troca = {x["entrada"]: x["id"] for x in linhas}
    cfg = dict(r.cfg)
    cfg["main_id"] = troca.get(cfg["main_id"], cfg["main_id"])
    cfg["smurfs_ids"] = [troca[i] for i in cfg["smurfs_ids"]]
    cfg["nivel_por_alvo"] = {troca[k]: v for k, v in cfg["nivel_por_alvo"].items()}
    escritas = {cfg["main_id"], *cfg["smurfs_ids"]} - {""}
    if escritas != {x["id"] for x in linhas}:
        raise NadaAplicado("contas do motor diferentes das conferidas")
    return cfg


class _Porta:
    def __init__(self, guarda: af.Guarda, pedido: af.Pedido):
        self._guarda = guarda
        self._letra = {v: k for k, v in pedido.contas.items()}

    def conta(self, alvo_id, ler, clicar, assentar):
        letra = self._letra.get(str(alvo_id))
        if letra is None:
            raise RuntimeError("conta fora do pedido")
        _atual.ler = ler
        try:
            return self._guarda.gravar(letra, clicar, assentar)
        finally:
            _atual.ler = None

    def report(self, *_a):
        raise RuntimeError("punição sem report não grava Resultado")


def _salvar_registro(id_, tipo, status, extra=None) -> None:
    """O mesmo registro local que a tela antiga grava (`GargaApp._ev_registro_salvo`): é o que a tela Registros mostra."""
    from modulos.garga import core
    item = {"id": id_, "tipo": tipo, "status": status, "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S")}
    if extra:
        item.update({k: v for k, v in extra.items() if k in ("nivel", "prova", "nick", "motivo") and v})
    core.save_history([*core.load_history(), item])
    if tipo == "Toxicidade" and status == "Banida":          # ban confirmado pelo motor
        guardar_demo.pedir((extra or {}).get("partida"))


def _consumir(fila: queue.Queue, letra_de: Dict[str, str], quem: Dict[str, dict] = {}) -> bool:
    """Eventos do motor -> andamento da tela e histórico local. Devolve se houve erro."""
    erro = False
    while not fila.empty():
        evento = fila.get()
        try:
            nome = evento[0]
            if nome == "erro":
                erro = True
                secao.avisar(str(evento[1]))
            elif nome == "alvo" and evento[1] in letra_de:
                secao.marcar_alvo(letra_de[evento[1]], evento[2], evento[3] if len(evento) > 3 else "")
            elif nome == "registro_salvo":
                extra = {**(evento[4] if len(evento) > 4 else {}), **quem.get(str(evento[1]), {})}
                _salvar_registro(*evento[1:4], extra)
            elif nome == "alerta_feito" and evento[1] in letra_de:
                secao.anotar_print(letra_de[evento[1]], evento[3], evento[2])
        except Exception as falha:                       # o registro local não pode mudar o resultado da ação
            log.warning("evento do motor não tratado (%s)", type(falha).__name__)
    return erro


class _Fila(queue.Queue):
    """Trata cada evento na hora, para a tela acompanhar enquanto o motor roda (ele roda nesta thread)."""

    def __init__(self, letra_de, quem=None):
        super().__init__()
        self.letra_de, self.erro, self.quem = letra_de, False, quem or {}

    def put(self, item, *a, **k):
        super().put(item, *a, **k)
        if _consumir(self, self.letra_de, self.quem):
            self.erro = True


def executar(pedido: af.Pedido, guarda: af.Guarda):
    r = rascunho.buscar(pedido.resumo["rascunho"])
    if r is None:
        raise NadaAplicado("rascunho vencido")
    from app_unico import caminho_novo
    try:
        caminho_novo.sem_limpeza_rodando()
    except ErroDeRota:
        raise NadaAplicado("limpeza em andamento") from None
    cfg = _cfg_do_motor(r, pedido.resumo["linhas"])
    if _motor_cls is None:
        from modulos.garga import core
        classe = core.GargaEnforcer
    else:
        classe = _motor_cls
    textos = getattr(r, "textos", None) or {}
    quem = {str(x.get("id")): {"nick": x.get("nick", ""),
                               "motivo": textos.get("motivo_ban" if str(x.get("acao", "")).startswith("Ban") else "motivo", ""),
                               "partida": textos.get("partida", "")}
            for x in pedido.resumo["linhas"]}
    fila = _Fila({v: k for k, v in pedido.contas.items()}, quem)
    secao.iniciar_andamento(r.caso, sorted(pedido.contas))
    ok = False
    try:
        try:
            classe(fila_eventos=fila, evento_login=threading.Event(), porta=_Porta(guarda, pedido),
                   sem_report=True, **cfg).run()
        except Exception as erro:
            log.warning("motor parou (%s)", type(erro).__name__)
            fila.erro = True
        if fila.erro or not guarda.completa:
            if not guarda.tocou:
                raise NadaAplicado("parado antes de qualquer clique")
            raise RuntimeError("punição incompleta")
        ok = True
        return {"contas": len(pedido.contas)}
    finally:
        secao.encerrar_andamento("feito" if ok else "erro")
        _esquecer_contas_lidas()


def _esquecer_contas_lidas() -> None:
    """O Painel não pode mostrar "não banido" de antes desta punição."""
    with contextlib.suppress(Exception):
        from modulos.garga.painel_smurf import leitor_par
        leitor_par.limpar_cache()


# ----------------------------------------------------------------- os dois caminhos
def _caminho(tipo: str) -> af.Caminho:
    return af.Caminho(
        decisoes=(rascunho.DECISAO,), espaco=ESPACO,
        montar=lambda caso, decisao, letras: montar(tipo, caso, decisao, letras),
        ler_alvo=ler_alvo, executar=executar, ler_conta=ler_conta, letras_validas=rascunho.LETRAS, chave=chave,
    )


CAMINHOS = {rascunho.GARGA: _caminho(rascunho.GARGA), rascunho.SMURF: _caminho(rascunho.SMURF)}
