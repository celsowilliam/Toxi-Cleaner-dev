"""'As partidas se cruzam?': lê as partidas de lobby das duas contas do par e compara as linhas do tempo. SÓ LEITURA.

Quem lê e compara é `partidas` (ler_partidas / cruzar); aqui ficam a reserva do navegador e o estado que a página
consulta. Os IDs da GC vêm da ficha do par que o painel já leu (cache do leitor_par): sem ela, a página pede para
abrir o par antes. O resultado não leva times nem jogadores (dados de terceiros).
"""
import logging
import re
import threading

from . import coletor, leitor_par

log = logging.getLogger("garga.painel_smurf")

MESES_PADRAO = 3
MESES_MAX = 6
_GC = re.compile(r"\d{1,12}")


class EstadoCruzamento(coletor.EstadoBusca):
    def __init__(self):
        super().__init__()
        self._dados = {"estado": "parado", "mensagem": "", "resultado": None, "steam_a": "", "steam_b": ""}

    def foto(self):
        with self._trava:
            return dict(self._dados)


def ids_da_gc(a, b):
    """IDs da GC das duas contas, do cache do par (válido por 5 min). ValueError se faltar algum."""
    with leitor_par._trava_cache:
        fichas = [leitor_par._do_cache(s) for s in (a, b)]
    gcs = [str(((f or {}).get("emac") or {}).get("gc_id") or "") for f in fichas]
    if not all(_GC.fullmatch(g) for g in gcs):
        raise ValueError("Abra o par antes (preciso do ID da GC das duas contas).")
    return gcs


def validar(corpo):
    if "entrada_a" in corpo or "entrada_b" in corpo:       # o cruzamento é do par já aberto, pelos Steam resolvidos
        raise ValueError("Abra o par antes.")
    pid, a, b = leitor_par.validar_par(corpo)
    meses = corpo.get("meses", MESES_PADRAO)
    if not isinstance(meses, int) or isinstance(meses, bool) or not 1 <= meses <= MESES_MAX:
        raise ValueError(f"Meses deve ser de 1 a {MESES_MAX}.")
    return a, b, meses


def cruzar_contas(pagina, ler_partidas, cruzar, gc_a, gc_b, meses, estado):
    """Separado do navegador para os testes."""
    estado.atualizar(mensagem="Lendo as partidas da conta A...")
    partidas_a = ler_partidas(pagina, gc_a, meses)
    if estado.cancelar.is_set():
        raise coletor.BuscaCancelada()
    estado.atualizar(mensagem="Lendo as partidas da conta B...")
    partidas_b = ler_partidas(pagina, gc_b, meses)
    # as listas inteiras vão junto para a linha do tempo (já sem times nem jogadores: só id, horários, mapa, placar)
    resultado = {**cruzar(partidas_a, partidas_b), "partidas_a": partidas_a, "partidas_b": partidas_b}
    estado.atualizar(estado="pronto", mensagem="", resultado=resultado)


class LeitorCruzamento(threading.Thread):
    def __init__(self, a, b, gc_a, gc_b, meses, estado, invisivel=True):
        super().__init__(daemon=True, name="garga-painel-smurf-cruzamento")
        self.a, self.b, self.gc_a, self.gc_b, self.meses = a, b, gc_a, gc_b, meses
        self.estado, self.invisivel = estado, invisivel

    def run(self):
        from modulos.garga import core
        from . import partidas

        class _Fila:
            def put(_, ev):
                self.estado.atualizar(estado="erro", mensagem=str(ev[-1]))

        if not core._tentar_reservar_navegador(_Fila()):
            return
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge",
                                                           headless=False, no_viewport=True,
                                                           args=core._args_navegador(self.invisivel))
                try:
                    pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
                    cruzar_contas(pagina, partidas.ler_partidas, partidas.cruzar, self.gc_a, self.gc_b, self.meses,
                                  self.estado)
                finally:
                    ctx.close()
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except Exception as e:
            log.warning("Painel de Smurf: cruzamento falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as partidas. Veja o registro do Garga.")
        finally:
            core._liberar_navegador()
