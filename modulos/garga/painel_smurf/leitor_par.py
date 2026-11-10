"""Lê as contas de um par ou de uma comparação (2 a 6 contas: EMAC, perfil público e admin da GC) para o Painel de
Smurf. SÓ LEITURA.

Uma leitura por vez, com o perfil do navegador do robô (reservado como nas outras automações do Garga). Quem lê
cada conta é `contas.ler_conta`; aqui só ficam a reserva do navegador, a ordem (A, B, C...), o estado que a página
consulta e um cache em memória por Steam (clicar de novo no mesmo par não abre o navegador). O cache vale só 5 min,
guarda no máximo 200 contas e é limpo a cada abertura do painel e depois de qualquer punição aplicada pelo Garga:
um "não banido" velho poderia levar a punir de novo. "Reler" ignora o cache.
"""
import logging
import re
import threading
import time
from datetime import datetime

from . import coletor

log = logging.getLogger("garga.painel_smurf")

_STEAM = re.compile(r"7656\d{13}")
VALIDADE_CACHE_SEG = 5 * 60
MAX_CACHE = 200
MAX_CONTAS = 6
LETRAS = "ABCDEF"
_cache = {}                     # steam -> (instante, conta)
_trava_cache = threading.Lock()
_relogio = time.monotonic


def limpar_cache():
    with _trava_cache:
        _cache.clear()


def _do_cache(steam):
    """Conta guardada há menos de 5 min, ou None. Chamar com a trava."""
    item = _cache.get(steam)
    if item is None:
        return None
    if _relogio() - item[0] > VALIDADE_CACHE_SEG:
        del _cache[steam]
        return None
    return item[1]


def _guardar(steam, conta):
    with _trava_cache:
        _cache[steam] = (_relogio(), conta)
        while len(_cache) > MAX_CACHE:
            del _cache[min(_cache, key=lambda k: _cache[k][0])]


PREFIXO_GC = "gc:"
LIMITE_ENTRADA = 300


def conta_da_entrada(texto):
    """Texto colado em "Comparar contas" (Steam64, ID da GC ou URL da GC/admin/EMAC) -> Steam64 ou 'gc:<id>'.
    Só o ID extraído é usado: nenhuma URL vinda da página é aberta. ValueError se não houver ID."""
    from modulos.garga import core
    if not isinstance(texto, str) or not texto.strip() or len(texto) > LIMITE_ENTRADA:
        raise ValueError("Cole o Steam, o ID da GC ou a URL da conta.")
    achado = core.extrair_id_limpo(texto)
    if not achado:
        raise ValueError("Não achei um Steam nem um ID da GC no texto colado.")
    return achado if core.eh_id_steam(achado) else PREFIXO_GC + achado


def validar_par(corpo):
    """Da página: {'id', 'steam_a', 'steam_b'} (par de voz) ou {'entradas': [2 a 6 textos]} (Comparar contas;
    'entrada_a'/'entrada_b' também valem) -> (id, [contas]), cada conta Steam64 ou 'gc:<id>' (resolvido no
    navegador). ValueError se inválido."""
    if "entradas" in corpo or "entrada_a" in corpo or "entrada_b" in corpo:
        entradas = corpo.get("entradas") if "entradas" in corpo else [corpo.get("entrada_a"), corpo.get("entrada_b")]
        if not isinstance(entradas, list) or not 2 <= len(entradas) <= MAX_CONTAS:
            raise ValueError(f"Compare de 2 a {MAX_CONTAS} contas.")
        contas = [conta_da_entrada(e) for e in entradas]
        if len(set(contas)) != len(contas):
            raise ValueError("Tem conta repetida.")
        return None, contas
    a, b = str(corpo.get("steam_a") or ""), str(corpo.get("steam_b") or "")
    if not (_STEAM.fullmatch(a) and _STEAM.fullmatch(b)) or a == b:
        raise ValueError("Par inválido.")
    pid = corpo.get("id")
    if pid is not None and not (isinstance(pid, int) and 0 <= pid < 10 ** 12):
        raise ValueError("Par inválido.")
    return pid, [a, b]


def para_pagina(ficha, steam):
    """Ficha de `contas.ler_conta` -> bloco 'Conta' do contrato da página (sem o campo de erros internos)."""
    ficha = ficha or {}
    return {"steam": steam, "emac": ficha.get("emac"), "perfil_publico": ficha.get("perfil_publico"),
            "admin": ficha.get("admin"), "falhas": sorted((ficha.get("erros") or {}).keys()),
            "lido_em": datetime.now().strftime("%H:%M:%S")}     # do cache, continua a hora da leitura de verdade


def _so_steam(x):
    return x if _STEAM.fullmatch(x or "") else ""                # 'gc:<id>' ainda sem Steam


class EstadoPar(coletor.EstadoBusca):
    """`contas` vem por letra (A, B, C...) na ordem pedida; `steams` é a lista resolvida (steam_a/steam_b = as duas
    primeiras, para a tela de pares)."""

    def __init__(self, pid=None, contas=None):
        super().__init__()
        self._dados = {"estado": "parado", "mensagem": "", "id": pid, "contas": {}, "steams": [], "steam_a": "",
                       "steam_b": ""}
        self._definir_steams([_so_steam(x) for x in (contas or [])])

    def _definir_steams(self, steams):
        self._dados.update(steams=list(steams), steam_a=steams[0] if steams else "",
                           steam_b=steams[1] if len(steams) > 1 else "")

    def definir_steams(self, steams):
        with self._trava:
            self._definir_steams(steams)

    def foto(self):
        with self._trava:
            return {**self._dados, "contas": dict(self._dados["contas"]), "steams": list(self._dados["steams"])}


def ler_par(abrir_pagina, ler_conta, pid, steams, estado, reler=False):
    """Lê as contas na ordem (do cache quando já lidas, salvo `reler`). `abrir_pagina()` só é chamada se faltar
    alguma. Separado do navegador para os testes."""
    lados = list(zip(LETRAS, steams))
    with _trava_cache:
        prontas = {lado: (None if reler else _do_cache(s)) for lado, s in lados}
    estado.atualizar(contas={k: v for k, v in prontas.items() if v})
    faltam = [(lado, s) for lado, s in lados if not prontas[lado]]
    if faltam:
        pagina = abrir_pagina()
        for lado, steam in faltam:
            if estado.cancelar.is_set():
                raise coletor.BuscaCancelada()
            estado.atualizar(mensagem=f"Lendo a conta {lado}...")
            conta = para_pagina(ler_conta(pagina, steam), steam)
            _guardar(steam, conta)
            with estado._trava:
                estado._dados["contas"] = {**estado._dados["contas"], lado: conta}
    estado.atualizar(estado="pronto", mensagem="")


class ContaNaoAchada(Exception):
    """Mensagem curta para a página (sem texto da GC)."""


def resolver_contas(abrir_pagina, resolver_steam, contas, estado):
    """'gc:<id>' -> Steam64 lendo a página do membro no admin (só leitura). Depois de resolver, nenhuma pode repetir.
    Separado do navegador para os testes."""
    saida = []
    for n, x in enumerate(contas, 1):
        if x.startswith(PREFIXO_GC):
            if estado.cancelar.is_set():
                raise coletor.BuscaCancelada()
            gc = x[len(PREFIXO_GC):]
            estado.atualizar(mensagem=f"Achando a conta da GC {gc}...")
            try:
                steam = str(resolver_steam(abrir_pagina(), gc) or "")
            except Exception as e:
                if type(e).__name__ == "NavegadorFechado":
                    raise
                raise ContaNaoAchada(f"Não achei a conta {n} (ID da GC {gc}).") from e
            if not _STEAM.fullmatch(steam):
                raise ContaNaoAchada(f"Não achei o Steam da conta {n}.")
            x = steam
        saida.append(x)
    if len(set(saida)) != len(saida):
        raise ContaNaoAchada("Duas das contas são a mesma conta.")
    estado.definir_steams(saida)
    return saida


def conferir_gc(estado, entradas, steams):
    """Prova no sentido contrário: a conta lida pelo Steam resolvido tem de ter o MESMO ID da GC digitado. Se o EMAC
    mostrar outro ID, a tela não pode mostrar essa ficha como se fosse a conta pedida."""
    contas = estado.foto()["contas"]
    for n, (lado, entrada, steam) in enumerate(zip(LETRAS, entradas, steams), 1):
        if not entrada.startswith(PREFIXO_GC):
            continue
        gc_lido = str(((contas.get(lado) or {}).get("emac") or {}).get("gc_id") or "")
        if gc_lido != entrada[len(PREFIXO_GC):]:          # sem ID no EMAC também reprova (falha fechada)
            with _trava_cache:
                _cache.pop(steam, None)
            motivo = "o EMAC mostra outro ID da GC" if gc_lido else "o EMAC não confirmou o ID da GC"
            raise ContaNaoAchada(f"A conta {n} não confere: {motivo}.")


class LeitorPar(threading.Thread):
    def __init__(self, pid, contas, estado, invisivel=True, reler=False):
        super().__init__(daemon=True, name="garga-painel-smurf-par")
        self.pid, self.contas, self.estado, self.invisivel, self.reler = pid, list(contas), estado, invisivel, reler

    def run(self):
        from modulos.garga import core
        from . import contas as fichas

        class _Fila:
            def put(_, ev):
                self.estado.atualizar(estado="erro", mensagem=str(ev[-1]))

        self.estado.atualizar(estado="buscando", mensagem="Abrindo as contas...")
        resolver = any(x.startswith(PREFIXO_GC) for x in self.contas)
        with _trava_cache:
            tudo_no_cache = not resolver and not self.reler and all(_do_cache(x) is not None for x in self.contas)
        if tudo_no_cache:
            ler_par(lambda: None, fichas.ler_conta, self.pid, self.contas, self.estado)
            return
        if not core._tentar_reservar_navegador(_Fila()):
            return
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge",
                                                           headless=False, no_viewport=True,
                                                           args=core._args_navegador(self.invisivel))
                try:
                    abrir = lambda: ctx.pages[0] if ctx.pages else ctx.new_page()   # noqa: E731
                    steams = resolver_contas(abrir, fichas.resolver_steam, self.contas, self.estado)
                    ler_par(abrir, fichas.ler_conta, self.pid, steams, self.estado, reler=self.reler)
                    conferir_gc(self.estado, self.contas, steams)
                finally:
                    ctx.close()
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except ContaNaoAchada as e:
            self.estado.atualizar(estado="erro", mensagem=str(e))
        except Exception as e:
            log.warning("Painel de Smurf: leitura das contas falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as contas. Veja o registro do Garga.")
        finally:
            core._liberar_navegador()
