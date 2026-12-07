"""Trava do Clássico (G3): o ToxiBot de hoje reserva e marca no mesmo `registro.db` do app novo.

Antes do 1º clique que grava: `Trava(report, contas).reservar()`. Recusa (`Recusado`, com a frase para o staff) quando o
dono do tipo é o app novo, quando a conta está no app novo, quando há ação "em andamento" ou "incerta", ou quando o
registro não pode ser lido. Repetir de propósito o que o próprio Clássico já fez continua permitido, como hoje.

Cada conta é uma ação separada (uma falha não suja as outras). `CONTA_REPORT` é a gravação do Resultado do report.
Depois: `feita(conta)`, `incerta(conta)` ou `nao_aplicada(conta)` (só com CERTEZA de que nada foi gravado);
`encerrar(tocadas)` fecha o que sobrou: tocada vira "incerta", o resto é liberado.

Log: só o tipo do erro. Nunca report, ID de jogador ou nick aqui.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time
from typing import Callable, Dict, Iterable

from . import donos
from .registro import RegistroAcoes, RegistroIndisponivel, Reserva

log = logging.getLogger("toxigarga_core.acoes")

TIPO_TOXI = "toxi.punir"
TIPO_RESULTADO = "toxi.resultado"        # Limpeza: só grava o Resultado; mesmo grupo de contas, dono próprio
CONTA_REPORT = "0"                       # ID da GC nunca é zero
ESPACO = "gc"


class Recusado(RuntimeError):
    """Nada pode ser feito. A mensagem é a que o staff lê."""


def chave_manual(modalidade: str, quando: float = None) -> str:
    """Punição sem report (Garga e Painel de Smurf): a chave do registro é a modalidade e o DIA. A mesma conta não repete a
    mesma modalidade no mesmo dia no app novo; o Clássico pode repetir o que ele mesmo fez, como hoje."""
    dia = time.strftime("%Y%m%d", time.localtime(quando))
    return f"garga-{modalidade}-{dia}"


MENSAGENS = {
    "dono": "Use o app novo: esta ação agora é feita lá. Nada foi aplicado.",
    "registro": "Não consegui ler o registro de ações deste PC. Por segurança, nada foi aplicado.",
    "incerto": "Há uma ação deste report sem resultado confirmado. Confira no site e resolva antes. Nada foi aplicado.",
    "em_andamento": "Há uma ação deste report em andamento. Nada foi aplicado.",
    "feito": "Isto já foi aplicado pelo app novo neste report. Nada foi aplicado.",
    "report": "Número do report ou ID de jogador inválido. Nada foi aplicado.",
}


_no_app = threading.local()


@contextlib.contextmanager
def como_app():
    """O app novo rodando o código do antigo NESTA thread: a trava aceita também o dono "novo" (a rota já conferiu a
    chave). A reserva por conta e a recusa do que está feito pelo app, em andamento ou incerto continuam valendo."""
    _no_app.ligado = True
    try:
        yield
    finally:
        _no_app.ligado = False


class Trava:
    def __init__(self, report, contas: Iterable, tipo: str = TIPO_TOXI,
                 registro: Callable[[], RegistroAcoes] = RegistroAcoes, chave: str = None, espaco: str = ESPACO):
        self.report, self.tipo = str(report or "").strip(), tipo
        self.chave, self.espaco = chave, espaco          # `chave`: ação sem report (ver `chave_manual`)
        self.contas = list(dict.fromkeys(str(c).strip() for c in contas))
        self._criar = registro
        self._registro = None
        self._abertas: Dict[str, Reserva] = {}

    def reservar(self) -> "Trava":
        """Tudo ou nada: se uma conta é recusada, as já reservadas são liberadas."""
        try:
            self._registro = self._criar()
            if donos.quem_aplica(self.tipo) != donos.CLASSICO or self._registro.dono(self.tipo) not in (
                    (donos.CLASSICO, "ambos", donos.NOVO) if getattr(_no_app, "ligado", False) else (donos.CLASSICO, "ambos")):
                raise Recusado(MENSAGENS["dono"])
            for conta in self.contas:
                r = self._registro.reservar(self.tipo, None if self.chave else self.report, [conta],
                                            chave_alternativa=self.chave, espaco=self.espaco, origem="classico")
                if not r.ok:
                    raise Recusado(MENSAGENS.get(r.estado, MENSAGENS["registro"]))
                self._abertas[conta] = r
        except Recusado:
            self.encerrar(())
            raise
        except RegistroIndisponivel as e:
            self.encerrar(())
            log.warning("registro indisponível (%s)", type(e).__name__)
            raise Recusado(MENSAGENS["registro"]) from None
        except ValueError:
            self.encerrar(())
            raise Recusado(MENSAGENS["report"]) from None
        return self

    def _fechar(self, conta, como: Callable[[Reserva], None]) -> None:
        reserva = self._abertas.pop(str(conta), None)
        if reserva is None:
            return
        try:
            como(reserva)
        except RegistroIndisponivel as e:              # fica "em andamento" e vira "incerta": nunca repete sozinho
            log.warning("não marquei o resultado no registro (%s)", type(e).__name__)

    def feita(self, conta) -> None:
        self._fechar(conta, lambda r: self._registro.concluir(r, True))

    def nao_aplicada(self, conta) -> None:
        self._fechar(conta, lambda r: self._registro.concluir(r, False))

    def incerta(self, conta) -> None:
        self._fechar(conta, self._registro.marcar_incerta if self._registro else lambda r: None)

    def encerrar(self, tocadas: Iterable = ()) -> None:
        tocadas = {str(c) for c in tocadas}
        for conta in list(self._abertas):
            (self.incerta if conta in tocadas else self.nao_aplicada)(conta)


def incertas(report, registro: Callable[[], RegistroAcoes] = RegistroAcoes) -> list:
    """[{id, conta, do_classico}] das ações incertas do report, uma por vez. `conta` é o ID da GC (`CONTA_REPORT` é o
    Resultado do report). Só a tela usa a conta, para mostrar o nick: nunca vai para log. Registro ilegível: Recusado."""
    try:
        achadas = registro().incertas_do_report(str(report))
    except RegistroIndisponivel:
        raise Recusado(MENSAGENS["registro"]) from None
    return [{"id": i, "conta": contas, "do_classico": origem == "classico"} for i, _, contas, origem in achadas]


def resolver(report, id_: int, aplicada: bool, registro: Callable[[], RegistroAcoes] = RegistroAcoes) -> None:
    """O staff conferiu no site UMA ação e diz se foi aplicada. Só ação incerta, deste report e feita pelo Clássico.
    Chamar só depois da confirmação."""
    if id_ not in [x["id"] for x in incertas(report, registro) if x["do_classico"]]:
        raise Recusado("Esta ação não está mais pendente neste report. Nada mudou.")
    try:
        registro().resolver_incerto(id_, aplicada)
    except RegistroIndisponivel:
        raise Recusado(MENSAGENS["registro"]) from None
