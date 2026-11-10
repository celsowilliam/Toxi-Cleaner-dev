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
        self._dados = {"estado": "parado", "mensagem": "", "resultado": None, "steams": [], "steam_a": "",
                       "steam_b": ""}

    def foto(self):
        with self._trava:
            return dict(self._dados)


def ids_da_gc(steams):
    """IDs da GC das contas, do cache das fichas já lidas (válido por 5 min). ValueError se faltar algum."""
    with leitor_par._trava_cache:
        fichas = [leitor_par._do_cache(s) for s in steams]
    gcs = [str(((f or {}).get("emac") or {}).get("gc_id") or "") for f in fichas]
    if not all(_GC.fullmatch(g) for g in gcs):
        raise ValueError("Abra as contas antes (preciso do ID da GC de todas).")
    return gcs


def validar(corpo):
    """{'steams': [2 a 6 Steam64 já resolvidos]} ou {'steam_a', 'steam_b'}, e 'meses' -> (steams, meses)."""
    if "entradas" in corpo or "entrada_a" in corpo or "entrada_b" in corpo:   # só contas já abertas, pelo Steam
        raise ValueError("Abra as contas antes.")
    if "steams" in corpo:
        steams = corpo.get("steams")
        if (not isinstance(steams, list) or not 2 <= len(steams) <= leitor_par.MAX_CONTAS
                or not all(isinstance(x, str) and leitor_par._STEAM.fullmatch(x) for x in steams)
                or len(set(steams)) != len(steams)):
            raise ValueError("Contas inválidas.")
    else:
        _, steams = leitor_par.validar_par(corpo)
    meses = corpo.get("meses", MESES_PADRAO)
    if not isinstance(meses, int) or isinstance(meses, bool) or not 1 <= meses <= MESES_MAX:
        raise ValueError(f"Meses deve ser de 1 a {MESES_MAX}.")
    return list(steams), meses


def cruzar_contas(pagina, ler_partidas, cruzar, gcs, meses, estado):
    """Lê as partidas de cada conta (uma vez) e cruza todos os pares. Separado do navegador para os testes.
    Resultado: contas (letras), partidas por letra, pares [{a, b, ...cruzar}]; com 2 contas, também os campos do par
    no topo (partidas_a/partidas_b), como antes."""
    letras = leitor_par.LETRAS[:len(gcs)]
    partidas = {}
    for letra, gc in zip(letras, gcs):
        if estado.cancelar.is_set():
            raise coletor.BuscaCancelada()
        estado.atualizar(mensagem=f"Lendo as partidas da conta {letra}...")
        partidas[letra] = ler_partidas(pagina, gc, meses)
    # as listas vão junto para a linha do tempo (já sem times nem jogadores: só id, horários, mapa, placar)
    pares = [{"a": x, "b": y, **cruzar(partidas[x], partidas[y])}
             for i, x in enumerate(letras) for y in letras[i + 1:]]
    resultado = {"contas": list(letras), "partidas": partidas, "pares": pares}
    if len(letras) == 2:
        resultado.update({k: v for k, v in pares[0].items() if k not in ("a", "b")},
                         partidas_a=partidas["A"], partidas_b=partidas["B"])
    estado.atualizar(estado="pronto", mensagem="", resultado=resultado)


class LeitorCruzamento(threading.Thread):
    def __init__(self, steams, gcs, meses, estado, invisivel=True):
        super().__init__(daemon=True, name="garga-painel-smurf-cruzamento")
        self.steams, self.gcs, self.meses = list(steams), list(gcs), meses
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
                    cruzar_contas(pagina, partidas.ler_partidas, partidas.cruzar, self.gcs, self.meses, self.estado)
                finally:
                    ctx.close()
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except Exception as e:
            log.warning("Painel de Smurf: cruzamento falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as partidas. Veja o registro do Garga.")
        finally:
            core._liberar_navegador()
