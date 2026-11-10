"""Lê as duas contas de um par (EMAC, perfil público e admin da GC) para o Painel de Smurf. SÓ LEITURA.

Uma leitura por vez, com o perfil do navegador do robô (reservado como nas outras automações do Garga). Quem lê
cada conta é `contas.ler_conta`; aqui só ficam a reserva do navegador, a ordem (A, depois B), o estado que a página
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


def validar_par(corpo):
    """{'id', 'steam_a', 'steam_b'} vindos da página -> (id, steam_a, steam_b) ou ValueError."""
    a, b = str(corpo.get("steam_a") or ""), str(corpo.get("steam_b") or "")
    if not (_STEAM.fullmatch(a) and _STEAM.fullmatch(b)) or a == b:
        raise ValueError("Par inválido.")
    pid = corpo.get("id")
    if pid is not None and not (isinstance(pid, int) and 0 <= pid < 10 ** 12):
        raise ValueError("Par inválido.")
    return pid, a, b


def para_pagina(ficha, steam):
    """Ficha de `contas.ler_conta` -> bloco 'Conta' do contrato da página (sem o campo de erros internos)."""
    ficha = ficha or {}
    return {"steam": steam, "emac": ficha.get("emac"), "perfil_publico": ficha.get("perfil_publico"),
            "admin": ficha.get("admin"), "falhas": sorted((ficha.get("erros") or {}).keys()),
            "lido_em": datetime.now().strftime("%H:%M:%S")}     # do cache, continua a hora da leitura de verdade


class EstadoPar(coletor.EstadoBusca):
    def __init__(self, pid=None, a="", b=""):
        super().__init__()
        self._dados = {"estado": "parado", "mensagem": "", "id": pid, "contas": {}}

    def foto(self):
        with self._trava:
            return {**self._dados, "contas": dict(self._dados["contas"])}


def ler_par(abrir_pagina, ler_conta, pid, a, b, estado, reler=False):
    """Lê A e depois B (do cache quando já lidas, salvo `reler`). `abrir_pagina()` só é chamada se faltar alguma
    conta. Separado do navegador para os testes."""
    with _trava_cache:
        prontas = {lado: (None if reler else _do_cache(s)) for lado, s in (("A", a), ("B", b))}
    estado.atualizar(contas={k: v for k, v in prontas.items() if v})
    faltam = [(lado, s) for lado, s in (("A", a), ("B", b)) if not prontas[lado]]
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


class LeitorPar(threading.Thread):
    def __init__(self, pid, a, b, estado, invisivel=True, reler=False):
        super().__init__(daemon=True, name="garga-painel-smurf-par")
        self.pid, self.a, self.b, self.estado, self.invisivel, self.reler = pid, a, b, estado, invisivel, reler

    def run(self):
        from modulos.garga import core
        from . import contas

        class _Fila:
            def put(_, ev):
                self.estado.atualizar(estado="erro", mensagem=str(ev[-1]))

        self.estado.atualizar(estado="buscando", mensagem="Abrindo as contas...")
        with _trava_cache:
            tudo_no_cache = not self.reler and _do_cache(self.a) is not None and _do_cache(self.b) is not None
        if tudo_no_cache:
            ler_par(lambda: None, contas.ler_conta, self.pid, self.a, self.b, self.estado)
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
                    ler_par(abrir, contas.ler_conta, self.pid, self.a, self.b, self.estado, reler=self.reler)
                finally:
                    ctx.close()
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except Exception as e:
            log.warning("Painel de Smurf: leitura do par falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as contas. Veja o registro do Garga.")
        finally:
            core._liberar_navegador()
