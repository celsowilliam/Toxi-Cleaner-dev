"""Passo 8a: preparar e confirmar uma ação real em dois passos.

Três portas precisam abrir para algo acontecer: `config.ACOES_REAIS_LIGADAS`, o dono do tipo (`donos.py` e o `registro.db`
deste PC) e um `Caminho` registrado (o app registra só `toxi.punir`; os testes usam executor falso).

A tela manda tipo, caso (identificador opaco criado pelo Python), decisão e letras. O alvo é montado aqui, pelo caminho, a
partir do caso. Ordem do confirmar: token (uso único, conferido pelo servidor) -> mesmo pedido do preparar -> texto de
confirmação -> trava de 15 s -> ficha remontada e igual -> ficha lida há no máximo 5 min -> aviso (não bloqueia) se a conta recebeu ação há pouco ->
alvo lido na hora e comparado AQUI, letra por letra (186184) -> reserva no registro, por conta -> executor, que só grava
pela `Guarda` (reconfere antes de cada clique e depois de cada Salvar). Dúvida antes da reserva para sem gravar; depois
dela, vira "incerto".

Log: só tipo, código e tipo da exceção (E1/E2). Nunca caso, report, Steam, nick ou token.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Mapping, Optional, Tuple

from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import NadaAplicado, RegistroAcoes, RegistroIndisponivel

from . import config
from .contrato import ErroDeRota

log = logging.getLogger("app_unico.acoes")

TEXTO_CONFIRMACAO = "Entendo que não pode ser desfeita"
TRAVA_S = 15              # depois de aceitar uma execução, nenhuma outra entra por este tempo
JA_PUNIDO_S = 30 * 60     # contas de uma execução aceita: a confirmação AVISA por este tempo, sem bloquear (08/12)
LEITURA_MAX_S = 5 * 60    # confirmar só com a ficha lida há até isto
_CAMPOS = ("tipo", "caso", "decisao", "letras")
_CASO = re.compile(r"^c_[A-Za-z0-9_-]{16,64}$")      # opaco: um número de report ou um Steam não passa
_NUMERO = re.compile(r"[0-9]+")
CONTA_REPORT = "0"                                  # a gravação do Resultado do report disputa esta "conta" no registro
LIMITE_DADO = 2000
LIMITE_POR_LETRA = 6 * 3 * LIMITE_DADO        # `por_letra` junta os textos de até 6 jogadores; cada texto segue em LIMITE_DADO
RESOLVER = "registro.resolver"                      # M1: o staff resolve uma ação "incerta"
_CAMPOS_RESOLVER = ("tipo", "id", "decisao")
_DECISOES_RESOLVER = ("aplicada", "nao_aplicada")
NAO_AGEM = ("sem_decisao", "nada")                  # M4: decisão que não age nunca entra num caminho
# (o "Nada" que grava, Inválido ou Insuficiente, entra como `decisoes_report` do caminho)


@dataclass(frozen=True)
class Pedido:
    """O alvo montado pelo Python a partir do caso. `contas` é letra -> identificador da conta; `resumo` é o que a tela
    mostra (entra no hash do alvo: nada volátil nele); `ficha_lida_em` é epoch da leitura AO VIVO."""
    report: str
    contas: Mapping[str, str]
    resumo: dict
    ficha_lida_em: float
    divergente: bool = False        # o site mostra outra coisa que o report: a tela vê o resumo, mas não ganha token


@dataclass(frozen=True)
class Prova:
    """O que o site mostra AGORA: o número do cabeçalho 'ANALISANDO REPORT ID n' e o identificador de cada letra."""
    report: str
    contas: Mapping[str, str]


@dataclass(frozen=True)
class Caminho:
    """Um tipo de ação. `ler_alvo(pedido)` relê o site NA HORA e devolve a `Prova`; quem compara é o fluxo.
    `espaco` é o tipo de identificador das contas ("gc", "steam"). `executar(pedido, guarda)` só grava pela guarda.

    `por_letra`: a decisão pode ser {letra: decisão}. `decisoes_report`: decisões que só gravam o Resultado do report
    (todas as letras juntas). `grava_report`: a ação termina gravando o Resultado, uma vez (`guarda.gravar_report`).
    `ler_conta(pedido, letra)`: o ID que a PÁGINA DO JOGADOR mostra agora (sem ele, a letra é conferida por `ler_alvo`).
    `campos`: textos extras que a tela manda em `dados` (entram no resumo e no hash).
    `letra_extra`: conta que não é uma letra do caso e que `montar` pode acrescentar (ex.: "R", o denunciante). É
    provada, reservada e gravada como as letras; nunca existe numa decisão que só grava o Resultado.
    `letras_validas`: as letras que a tela pode mandar.
    `pune`: False quando a "conta" não recebe punição (placar, planilha, EMAC, só o Resultado): a trava de 30 min por
    conta não se aplica nem é marcada. O registro e a trava de 15 s valem do mesmo jeito.
    `chave(pedido)`: ação SEM report. O pedido vem com `report` vazio e o registro usa esta chave alternativa
    ([a-z0-9_-]{1,40}) no lugar do número; ela precisa mudar com o tempo, senão a conta fica barrada para sempre."""
    decisoes: Tuple[str, ...]
    espaco: str
    montar: Callable[[str, str, Tuple[str, ...]], Pedido]
    ler_alvo: Callable[[Pedido], Prova]
    executar: Callable[[Pedido, "Guarda"], object]
    por_letra: bool = False
    decisoes_report: Tuple[str, ...] = ()
    grava_report: bool = False
    ler_conta: Optional[Callable[[Pedido, str], str]] = None
    campos: Tuple[str, ...] = ()
    opcionais: Tuple[str, ...] = ()     # textos extras que a tela PODE mandar (mesmas regras dos `campos`)
    letra_extra: str = ""
    montar_com_dados: bool = False     # `montar` recebe `dados=` (a tela manda campos que mudam a montagem, ex.: o denunciante)
    letras_validas: str = "ABCDEF"
    chave: Optional[Callable[[Pedido], str]] = None
    pune: bool = True
    ao_concluir: Optional[Callable] = None      # (pedido, decisao, dados), só com a ação toda gravada; falha não muda nada


class AlvoMudou(RuntimeError):
    """O alvo deixou de ser provado com a ação já reservada. Exceção comum de propósito: vira "incerto"."""


def _copia(p: Pedido) -> Pedido:
    return Pedido(p.report, dict(p.contas), p.resumo, p.ficha_lida_em, p.divergente)


def _provado(caminho: Caminho, p: Pedido, letras) -> bool:
    try:
        prova = caminho.ler_alvo(_copia(p))          # cópia: o leitor não consegue ajustar o alvo à página
        return (isinstance(prova, Prova) and prova.report == p.report
                and all(prova.contas.get(x) == p.contas[x] for x in letras))
    except Exception as erro:
        log.warning("conferência do alvo falhou (%s)", type(erro).__name__)
        return False


def _conta_provada(caminho: Caminho, p: Pedido, letra: str) -> bool:
    if caminho.ler_conta is None:
        return _provado(caminho, p, (letra,))
    try:
        return caminho.ler_conta(_copia(p), letra) == p.contas[letra]
    except Exception as erro:
        log.warning("conferência do jogador falhou (%s)", type(erro).__name__)
        return False


class Guarda:
    """A única porta de gravação do executor (G2, 186184). Cada letra grava uma vez: confere o jogador, clica, assenta a
    página (depois de Salvar a GC volta ao histórico) e confere de novo. O Resultado do report é gravado uma vez só, no
    fim, com o cabeçalho e as letras conferidos antes e depois. Uma falha estraga a guarda de vez."""

    def __init__(self, caminho: Caminho, pedido: Pedido, decisao, dados: Optional[dict] = None):
        self.decisao = dict(decisao) if isinstance(decisao, dict) else decisao
        self.dados = dict(dados or {})
        self._caminho = caminho
        self._pedido = _copia(pedido)
        self._so_report = isinstance(decisao, str) and decisao in caminho.decisoes_report
        self._faltam = set() if self._so_report else set(pedido.contas)
        self._falta_report = self._so_report or caminho.grava_report
        self.tocou = False                  # algum clique que grava já foi tentado
        self.estragada = False

    def _gravacao(self, pode: bool, provar: Callable[[], bool], marcar: Callable[[], None],
                  clicar: Callable[[], object], assentar: Callable[[], object]):
        try:
            if self.estragada or not pode or not provar():
                raise AlvoMudou
            marcar()
            self.tocou = True
            resultado = clicar()
            assentar()
            if not provar():
                raise AlvoMudou
            return resultado
        except BaseException:
            self.estragada = True
            raise

    def gravar(self, letra: str, clicar: Callable[[], object], assentar: Callable[[], object]):
        return self._gravacao(letra in self._faltam,
                              lambda: _conta_provada(self._caminho, self._pedido, letra),
                              lambda: self._faltam.discard(letra), clicar, assentar)

    def gravar_report(self, clicar: Callable[[], object], assentar: Callable[[], object],
                      ler_numero: Optional[Callable[[], object]] = None):
        """Só depois de todas as letras: com falha antes, o Resultado não é gravado. `ler_numero` lê o "ANALISANDO REPORT
        ID" na página do executor (o navegador já é dele; as letras foram provadas uma a uma). Sem ele, vale `ler_alvo`."""
        def marcar():
            self._falta_report = False

        def provar() -> bool:
            if ler_numero is None:
                return _provado(self._caminho, self._pedido, tuple(self._pedido.contas))
            try:
                return ler_numero() == self._pedido.report
            except Exception as erro:
                log.warning("conferência do report falhou (%s)", type(erro).__name__)
                return False

        return self._gravacao(self._falta_report and not self._faltam, provar, marcar, clicar, assentar)

    @property
    def completa(self) -> bool:
        return not self._faltam and not self._falta_report and not self.estragada


def _alvo(tipo: str, decisao: str, p: Pedido) -> str:
    """O que identifica a ação: se qualquer parte mudar entre preparar e confirmar, nada é feito. Inclui o resumo (M3)."""
    dados = [tipo, decisao, p.report, dict(p.contas), p.resumo, p.divergente]
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode("utf-8")).hexdigest()


_em_execucao = threading.Event()     # há ação real sendo executada: a limpeza usa o mesmo navegador e espera


def em_execucao() -> bool:
    return _em_execucao.is_set()


class Fluxo:
    def __init__(self, tokens, caminhos: Optional[Dict[str, Caminho]] = None,
                 registro: Callable[[], RegistroAcoes] = RegistroAcoes, agora: Callable[[], float] = time.time,
                 resolver_incertos: bool = False):
        self.tokens = tokens
        self.caminhos = dict(caminhos or {})
        if any(set(c.decisoes + c.decisoes_report) & set(NAO_AGEM) for c in self.caminhos.values()):
            raise ValueError("caminho com decisão que não age")
        if any(c.chave is not None and (c.grava_report or c.decisoes_report) for c in self.caminhos.values()):
            raise ValueError("caminho sem report não grava Resultado")
        self._resolver = resolver_incertos
        self._registro, self._agora = registro, agora
        self._pendentes: Dict[str, dict] = {}
        self._punidas: Dict[str, float] = {}
        self._travado_ate = 0.0
        self._executando = threading.Lock()
        self._trava = threading.Lock()

    # -- entrada ---------------------------------------------------------------------------------------
    def _entrada(self, corpo: dict, extras: Tuple[str, ...] = ()) -> Tuple[dict, Caminho]:
        if set(corpo) - {"dados"} != set(_CAMPOS + extras):          # campo a mais (report, steam, id...) é recusado
            raise ErroDeRota(400, "campos_invalidos")
        tipo, caso, decisao, letras = (corpo[c] for c in _CAMPOS)
        if not isinstance(tipo, str) or tipo not in self.caminhos or not (
                donos.quem_aplica(tipo) == donos.NOVO or tipo in donos.PODE_SER_DO_APP):
            raise ErroDeRota(501, "acao_real_desligada")
        try:
            dono = self._registro().dono(tipo)            # a chave deste PC, no registro compartilhado
        except RegistroIndisponivel:
            raise ErroDeRota(503, "registro_indisponivel") from None
        if dono not in (donos.NOVO, "ambos"):
            raise ErroDeRota(501, "acao_real_desligada")
        if not isinstance(caso, str) or not _CASO.match(caso):
            raise ErroDeRota(400, "caso_invalido")
        caminho = self.caminhos[tipo]
        if (not isinstance(letras, list) or not letras
                or not all(isinstance(x, str) and len(x) == 1 and x in caminho.letras_validas for x in letras)
                or len(set(letras)) != len(letras)):
            raise ErroDeRota(400, "letras_invalidas")

        def age(v) -> bool:
            return isinstance(v, str) and v in caminho.decisoes and v not in NAO_AGEM

        if isinstance(decisao, dict):
            valida = caminho.por_letra and set(decisao) == set(letras) and all(age(v) for v in decisao.values())
        else:
            valida = age(decisao) or (isinstance(decisao, str) and decisao in caminho.decisoes_report
                                      and decisao not in NAO_AGEM)
        if not valida:
            raise ErroDeRota(400, "decisao_invalida")
        dados = corpo.get("dados", {})
        if (("dados" in corpo) != bool(caminho.campos) or not isinstance(dados, dict) or not set(caminho.campos) <= set(dados) <= set(caminho.campos) | set(caminho.opcionais)
                or not all(isinstance(v, str) for v in dados.values())):
            raise ErroDeRota(400, "dados_invalidos")
        if any(len(v) > (LIMITE_POR_LETRA if c == "por_letra" else LIMITE_DADO) for c, v in dados.items()):
            raise ErroDeRota(400, "texto_longo_demais")
        return {"tipo": tipo, "caso": caso, "decisao": decisao, "letras": tuple(sorted(letras)), "dados": dados}, caminho

    def _montar(self, e: dict, caminho: Caminho) -> Pedido:
        try:
            if caminho.montar_com_dados:
                p = caminho.montar(e["caso"], e["decisao"], e["letras"], dados=e["dados"])
            else:
                p = caminho.montar(e["caso"], e["decisao"], e["letras"])
            if not isinstance(p, Pedido) or not isinstance(p.resumo, dict):
                raise ValueError
            # M2: sem número de report só o caminho que declara uma chave alternativa, e então o número vem VAZIO
            if caminho.chave is not None:
                if p.report != "":
                    raise ErroDeRota(409, "sem_report")
            elif not isinstance(p.report, str) or not _NUMERO.fullmatch(p.report):
                raise ErroDeRota(409, "sem_report")
            contas = dict(p.contas)
            so_report = isinstance(e["decisao"], str) and e["decisao"] in caminho.decisoes_report
            aceitas = {caminho.letra_extra} if caminho.letra_extra and not so_report else set()
            if (set(contas) - aceitas != set(e["letras"]) or len(set(contas.values())) != len(contas)
                    or not all(isinstance(v, str) and _NUMERO.fullmatch(v) and v != CONTA_REPORT
                               for v in contas.values())):
                raise ErroDeRota(409, "conta_sem_identificador")
            if e["dados"]:
                p = Pedido(p.report, contas, {**p.resumo, "dados": e["dados"]}, p.ficha_lida_em, p.divergente)
            _alvo(e["tipo"], e["decisao"], p)             # resumo que não vira JSON: sem ficha
        except ErroDeRota:
            raise
        except Exception as erro:
            log.warning("ficha indisponível (%s)", type(erro).__name__)
            raise ErroDeRota(409, "sem_ficha") from None
        return p

    # -- passo 1 ---------------------------------------------------------------------------------------
    def preparar(self, corpo: dict) -> dict:
        if corpo.get("tipo") == RESOLVER:
            return self._preparar_resolver(corpo)
        e, caminho = self._entrada(corpo)
        p = self._montar(e, caminho)
        if p.divergente:                                  # mostra o que não bate; sem token, nada a confirmar
            return {"bloqueado": True, "resumo": p.resumo}
        resposta = self._guardar(e, _alvo(e["tipo"], e["decisao"], p), p.resumo)
        aviso = self._recente(p) if caminho.pune else ""
        return {**resposta, "recente": aviso} if aviso else resposta     # fora do resumo: não entra no alvo conferido

    def _recente(self, p: Pedido) -> str:
        agora = self._agora()
        idades = {letra: agora - self._punidas[s] for letra, s in p.contas.items() if s in self._punidas}
        idades = {letra: s for letra, s in idades.items() if s < JA_PUNIDO_S}
        if not idades:
            return ""
        letras = ", ".join(sorted(idades))
        quem = f"A conta {letras} já recebeu" if len(idades) == 1 else f"As contas {letras} já receberam"
        minutos = int(min(idades.values()) // 60)
        return f"{quem} uma ação {'agora há pouco' if minutos < 1 else f'há {minutos} min'}. Confira antes de repetir."

    def _guardar(self, e: dict, alvo: str, resumo: dict) -> dict:
        ident = f"{alvo}.{secrets.token_hex(8)}"          # cada preparar é um pedido: o token de uma aba não serve noutra
        token, vence = self.tokens.emitir_acao(ident)
        with self._trava:
            agora = self._agora()
            self._pendentes = {k: v for k, v in self._pendentes.items() if v["vence"] >= agora}
            self._pendentes[ident] = {**e, "alvo": alvo, "vence": agora + config.VALIDADE_S["acao"]}
        return {"token": token, "expira_em": vence, "resumo": resumo}

    # -- passo 2 ---------------------------------------------------------------------------------------
    def confirmar(self, corpo: dict, ident: str) -> dict:
        """`ident` vem do token `acao` já validado e consumido pelo servidor."""
        with self._trava:
            guardado = self._pendentes.pop(str(ident), None)
        if corpo.get("tipo") == RESOLVER:
            return self._confirmar_resolver(corpo, guardado)
        e, caminho = self._entrada(corpo, extras=("confirmacao",))
        if guardado is None or any(guardado.get(c) != e[c] for c in _CAMPOS + ("dados",)):
            raise ErroDeRota(403, "pedido_diferente")
        if guardado["vence"] < self._agora():
            raise ErroDeRota(401, "pedido_vencido")
        if corpo["confirmacao"] != TEXTO_CONFIRMACAO:
            raise ErroDeRota(400, "confirmacao_ausente")
        if not self._executando.acquire(blocking=False):
            raise ErroDeRota(409, "outra_acao_em_andamento")
        _em_execucao.set()
        try:
            return self._executar(e, caminho, guardado["alvo"])
        finally:
            _em_execucao.clear()
            self._executando.release()

    def _executar(self, e: dict, caminho: Caminho, alvo: str) -> dict:
        if self._agora() < self._travado_ate:
            raise ErroDeRota(409, "aguarde_15s")
        p = self._montar(e, caminho)
        if _alvo(e["tipo"], e["decisao"], p) != alvo:
            raise ErroDeRota(409, "ficha_mudou")
        agora = self._agora()
        if not isinstance(p.ficha_lida_em, (int, float)) or not 0 <= agora - p.ficha_lida_em <= LEITURA_MAX_S:
            raise ErroDeRota(409, "ficha_velha")
        self._punidas = {s: t for s, t in self._punidas.items() if agora - t < JA_PUNIDO_S}
        if p.divergente or not _provado(caminho, p, tuple(p.contas)):        # cabeçalho e cada letra, contra o site agora (186184)
            raise ErroDeRota(409, "alvo_nao_conferido")

        comecou = []
        contas = dict(p.contas)

        def agir():
            comecou.append(True)
            self._travado_ate = self._agora() + TRAVA_S   # já reservado: antes do primeiro clique
            marcadas = tuple(contas.values()) if caminho.pune else ()
            antes = {s: self._punidas.get(s) for s in marcadas}
            for s in marcadas:
                self._punidas[s] = self._agora()
            guarda = Guarda(caminho, p, e["decisao"], e["dados"])
            try:
                resultado = caminho.executar(_copia(p), guarda)
            except NadaAplicado as erro:
                if guarda.tocou or guarda.estragada:      # já houve clique ou o alvo mudou: não dá para jurar "nada"
                    raise AlvoMudou from erro
                for s, quando in antes.items():           # nada aconteceu: o aviso volta a ser o de antes
                    if quando is None:
                        self._punidas.pop(s, None)
                    else:
                        self._punidas[s] = quando
                raise
            if not guarda.completa:                       # erro engolido, letra sem gravar ou clique por fora
                raise AlvoMudou
            return resultado

        decisao = e["decisao"]
        grava_report = caminho.grava_report or (isinstance(decisao, str) and decisao in caminho.decisoes_report)
        reservar = tuple(contas.values()) + ((CONTA_REPORT,) if grava_report else ())
        try:
            alternativa = None if caminho.chave is None else caminho.chave(_copia(p))
            executou, reserva, _ = self._registro().executar_uma_vez(
                e["tipo"], p.report if alternativa is None else None, reservar, agir, chave_alternativa=alternativa,
                espaco=caminho.espaco, letras={v: k for k, v in contas.items()})
        except NadaAplicado:
            raise ErroDeRota(409, "nada_aplicado") from None
        except Exception as erro:
            log.warning("ação não concluída (%s)", type(erro).__name__)
            if comecou:                                   # inclui o registro falhar DEPOIS de agir: nunca "nada foi feito"
                raise ErroDeRota(502, "resultado_incerto") from None
            if isinstance(erro, RegistroIndisponivel):
                raise ErroDeRota(503, "registro_indisponivel") from None
            raise ErroDeRota(409, "sem_ficha") from None  # ex.: dado que o registro não aceita
        if not executou:
            return {"executada": False, "estado": reserva.estado, "hora": time.strftime("%H:%M", time.localtime(reserva.desde))}
        if caminho.ao_concluir is not None:
            try:
                caminho.ao_concluir(_copia(p), e["decisao"], e["dados"])
            except Exception as erro:
                log.warning("conclusão não registrada (%s)", type(erro).__name__)
        return {"executada": True, "estado": "feito"}

    # -- M1: resolver uma ação incerta, nos mesmos dois passos -----------------------------------------
    def _pendencia(self, corpo: dict, extras: Tuple[str, ...] = ()) -> Tuple[dict, str]:
        """(entrada, alvo) de uma resolução. Desligada por padrão. A tela manda só o id da pendência e a decisão."""
        if not self._resolver:
            raise ErroDeRota(501, "acao_real_desligada")
        if set(corpo) != set(_CAMPOS_RESOLVER + extras):
            raise ErroDeRota(400, "campos_invalidos")
        e = {c: corpo[c] for c in _CAMPOS_RESOLVER}
        if type(e["id"]) is not int:
            raise ErroDeRota(400, "id_invalido")
        if e["decisao"] not in _DECISOES_RESOLVER:
            raise ErroDeRota(400, "decisao_invalida")
        try:
            achadas = [x for x in self._registro().incertos() if x[0] == e["id"]]
        except RegistroIndisponivel:
            raise ErroDeRota(503, "registro_indisponivel") from None
        if not achadas:
            raise ErroDeRota(409, "nao_esta_incerta")
        alvo = hashlib.sha256(json.dumps([RESOLVER, e["decisao"], list(achadas[0])]).encode("utf-8")).hexdigest()
        return e, alvo

    def _preparar_resolver(self, corpo: dict) -> dict:
        e, alvo = self._pendencia(corpo)
        return self._guardar(e, alvo, {"id": e["id"], "decisao": e["decisao"]})

    def _confirmar_resolver(self, corpo: dict, guardado: Optional[dict]) -> dict:
        e, alvo = self._pendencia(corpo, extras=("confirmacao",))
        if guardado is None or any(guardado.get(c) != e[c] for c in _CAMPOS_RESOLVER):
            raise ErroDeRota(403, "pedido_diferente")
        if guardado["vence"] < self._agora():
            raise ErroDeRota(401, "pedido_vencido")
        if corpo["confirmacao"] != TEXTO_CONFIRMACAO:
            raise ErroDeRota(400, "confirmacao_ausente")
        if alvo != guardado["alvo"]:
            raise ErroDeRota(409, "ficha_mudou")
        if not self._executando.acquire(blocking=False):
            raise ErroDeRota(409, "outra_acao_em_andamento")
        try:
            self._registro().resolver_incerto(e["id"], e["decisao"] == "aplicada")
        except RegistroIndisponivel:
            raise ErroDeRota(503, "registro_indisponivel") from None
        finally:
            self._executando.release()
        return {"executada": True, "estado": "feito" if e["decisao"] == "aplicada" else "falhou"}
