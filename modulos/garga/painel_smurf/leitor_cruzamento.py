"""'As partidas se cruzam?': lê as partidas de lobby das duas contas do par e compara as linhas do tempo. SÓ LEITURA.

Quem lê e compara é `partidas` (ler_partidas / cruzar); aqui ficam a reserva do navegador e o estado que a página
consulta. Os IDs da GC vêm do que o painel leu no EMAC (leitor_par.gc_lido), nunca da página: sem leitura, pede para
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
    """IDs da GC que o EMAC mostrou na última leitura de cada conta (não vencem com o cache da ficha: a conta segue aberta
    na tela). ValueError dizendo qual conta está sem o ID e por quê."""
    gcs, faltam = [], []
    for letra, steam in zip(leitor_par.LETRAS, steams):
        lido = leitor_par.gc_lido(steam)
        gc, leu_emac = lido or ("", False)
        gcs.append(gc)
        if _GC.fullmatch(gc):
            continue
        if lido is None:
            faltam.append(f"a conta {letra} ainda não foi lida (Abra as contas antes)")
        elif not leu_emac:
            faltam.append(f"o EMAC da conta {letra} não foi lido (use Reler)")
        else:
            faltam.append(f"o EMAC não mostra o ID da GC da conta {letra}")
    if faltam:
        raise ValueError("Não dá para verificar: " + "; ".join(faltam) + ".")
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
        from . import navegador, partidas

        def no_navegador(aberto):
            def cruzar():
                cruzar_contas(aberto.pagina(), partidas.ler_partidas, partidas.cruzar, self.gcs, self.meses, self.estado)

            try:
                cruzar()
            except partidas.Falha as e:
                if str(e) not in ("login", "redirecionado"):
                    raise
                from modulos.garga import core
                # janela para a frente no login (se for mesmo login), e a leitura recomeça sozinha uma vez
                leitor_par.pedir_login(core, aberto, aberto.pagina(), "admin", {"emac": {"gc_id": self.gcs[0]}},
                                       self.estado, self.invisivel)
                cruzar()

        try:
            navegador.sessao.executar(no_navegador, invisivel=self.invisivel)
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except (navegador.NavegadorOcupado, navegador.SessaoEncerrada) as e:
            self.estado.atualizar(estado="erro", mensagem=str(e))
        except PermissionError:
            self.estado.atualizar(estado="erro", mensagem="Ninguém entrou a tempo. Leia de novo e entre na janela do navegador.")
        except Exception as e:
            log.warning("Painel de Smurf: cruzamento falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as partidas. Veja o registro do Garga.")
