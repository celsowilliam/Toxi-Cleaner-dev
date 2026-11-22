"""Registro compartilhado de ações reais: impede que duas telas ou dois processos apliquem a mesma ação.

Regras (REGRAS_SEGURANCA_APP.md, seção c):
- UNIQUE (tipo, report, hash dos steams): vale para qualquer tela ou processo que use o mesmo arquivo.
- Reserva ANTES de agir: um INSERT atômico em "em_andamento". Nunca "consulta e depois grava".
- Conclusão: "feito" ou "falhou". SÓ a exceção declarada `NadaAplicado` ("nada foi aplicado") vira "falhou" e libera nova
  reserva (também atômica). QUALQUER outra exceção vira "incerto": a ação pode ter sido aplicada pela metade.
- Reserva velha sem conclusão (processo caiu) também vira "incerto": só o staff resolve (`resolver_incerto`); nunca repete sozinho.
- Falha fechada: qualquer erro do SQLite (arquivo travado, disco, corrompido) levanta RegistroIndisponivel e a ação NÃO roda.
- Retenção (90 dias, configurável): `limpar()` apaga só as "falhou" antigas. As "feito" ficam com tipo, report e um HASH dos
  steams (SHA-256 com sal do próprio banco), sem steam em claro, para o mesmo report não ser punido de novo. Em andamento e
  incerto nunca são apagados. Nada de nick, IP ou nome.
- Ações sem número de report (ex.: Comparar contas): chave alternativa EXPLÍCITA. `reservar(tipo, None, steams,
  chave_alternativa="comparar_contas")`; vira o "report" `alt:comparar_contas`. Informar os dois ou nenhum é erro: a chave
  alternativa nunca é escolhida sozinha.
- O hash é PSEUDONIMIZAÇÃO, não anonimato: o Steam64 é enumerável e o sal fica no mesmo arquivo, então quem tem o arquivo
  consegue descobrir se um steam conhecido está nele. É aceitável porque o arquivo é local, fica fora do OneDrive e só serve
  para barrar repetição. O sal só é criado com a tabela vazia; se faltar com ações gravadas, o registro fica indisponível.
- INTEGRAÇÃO (pendente): a chave alternativa (`alt:comparar_contas`) com "feito" bloqueia o MESMO conjunto de steams para
  sempre, o que impediria punir de novo depois de um desbanimento. Ao ligar a um fluxo, ela precisa de um identificador por
  caso ou de uma validade. Ainda não foi resolvido aqui.
- O arquivo mora em %LOCALAPPDATA%, fora do OneDrive (também para caminho explícito) e do repositório; nunca vai para log nem
  para a nuvem.

Este módulo ainda não é chamado por nenhum fluxo existente.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Tuple

ESTADOS = ("em_andamento", "feito", "falhou", "incerto")
RETENCAO_DIAS_PADRAO = 90
INCERTO_APOS_S_PADRAO = 600          # reserva sem conclusão há mais que isso: o processo caiu
_ESPERA_BANCO_S = 5.0
_ALT = re.compile(r"^[a-z0-9_-]{1,40}$")

_SQL = """
CREATE TABLE IF NOT EXISTS acoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    report TEXT NOT NULL,
    hash_steams TEXT NOT NULL,
    steams TEXT,
    estado TEXT NOT NULL CHECK (estado IN ('em_andamento','feito','falhou','incerto')),
    token TEXT NOT NULL,
    criado_em REAL NOT NULL,
    concluido_em REAL,
    UNIQUE (tipo, report, hash_steams)
)"""
_SQL_META = "CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)"


class RegistroIndisponivel(RuntimeError):
    """O registro não pôde ser lido ou gravado: a ação NÃO deve ser executada."""


class NadaAplicado(Exception):
    """A ação levanta isto SÓ quando tem certeza de que nada foi aplicado (ex.: o login caiu antes de qualquer clique).
    É a única exceção que vira "falhou" e libera nova tentativa; qualquer outra deixa a ação "incerta"."""


@dataclass(frozen=True)
class Reserva:
    ok: bool                 # True só para quem ganhou a reserva e pode executar
    estado: str              # "reservada" ou o estado da ação que já existia
    id: int = 0
    token: str = ""
    desde: float = 0.0       # quando a ação existente foi reservada (epoch)


def _sem_onedrive(caminho: str) -> None:
    for c in (caminho, os.path.realpath(caminho)):
        if "onedrive" in c.lower():
            raise RegistroIndisponivel("pasta no OneDrive")


def caminho_padrao() -> str:
    base = os.environ.get("LOCALAPPDATA") or ""
    if not base:
        raise RegistroIndisponivel("pasta local indisponível")
    caminho = os.path.join(base, "ToxiGarga", "registro.db")
    _sem_onedrive(caminho)
    return caminho


def normalizar_steams(steams: Iterable) -> str:
    """Steams únicos, só dígitos, em ordem: a ordem em que chegam não muda a chave."""
    if isinstance(steams, (str, int)):
        steams = [steams]
    itens = set()
    for s in steams or []:
        t = str(s).strip()
        if not t.isdigit():
            raise ValueError("steam inválido")
        itens.add(t)
    return ",".join(sorted(itens))


def _chave(tipo, report, steams, chave_alternativa=None) -> Tuple[str, str, str]:
    t = str(tipo or "").strip().lower()
    if not t:
        raise ValueError("tipo inválido")
    r = str(report if report is not None else "").strip()
    if chave_alternativa is not None:
        alt = str(chave_alternativa).strip().lower()
        if r or not _ALT.match(alt):
            raise ValueError("use o report OU a chave alternativa (a-z, 0-9, _ e -)")
        r = "alt:" + alt
    elif not r.isdigit():
        raise ValueError("report inválido: sem número de report, informe chave_alternativa")
    return t, r, normalizar_steams(steams)


def _hash(sal: str, steams: str) -> str:
    return hashlib.sha256((sal + "|" + steams).encode("ascii")).hexdigest()


class RegistroAcoes:
    def __init__(self, caminho: Optional[str] = None, retencao_dias: float = RETENCAO_DIAS_PADRAO,
                 incerto_apos_s: float = INCERTO_APOS_S_PADRAO, agora: Callable[[], float] = time.time):
        self._caminho = caminho or caminho_padrao()
        _sem_onedrive(os.path.abspath(self._caminho))
        self.retencao_dias = float(retencao_dias)
        self.incerto_apos_s = float(incerto_apos_s)
        self._agora = agora
        self._conectar().close()      # abre e cria já na construção: sem banco, falha aqui

    # -- infraestrutura ---------------------------------------------------------------------------
    def _conectar(self) -> sqlite3.Connection:
        try:
            pasta = os.path.dirname(self._caminho)
            if pasta:
                os.makedirs(pasta, exist_ok=True)
            con = sqlite3.connect(self._caminho, timeout=_ESPERA_BANCO_S, isolation_level=None)
            try:
                con.execute("PRAGMA busy_timeout=%d" % int(_ESPERA_BANCO_S * 1000))
                modo = con.execute("PRAGMA journal_mode=WAL").fetchone()
                if not modo or str(modo[0]).lower() != "wal":
                    raise sqlite3.OperationalError("WAL indisponível")
                con.execute(_SQL)
                con.execute(_SQL_META)
                if con.execute("SELECT 1 FROM meta WHERE chave='sal'").fetchone() is None:
                    # o sal só nasce com a tabela VAZIA. Com ações já gravadas e o sal perdido, um sal novo faria todos os
                    # hashes antigos deixarem de bater e a repetição passaria: falha fechada.
                    if con.execute("SELECT 1 FROM acoes LIMIT 1").fetchone() is not None:
                        raise sqlite3.DatabaseError("sal ausente com ações gravadas")
                    con.execute("INSERT OR IGNORE INTO meta (chave, valor) VALUES ('sal', ?)", (secrets.token_hex(16),))
            except BaseException:
                con.close()
                raise
            return con
        except (sqlite3.Error, OSError) as e:
            raise RegistroIndisponivel(type(e).__name__) from None

    def _executar(self, trabalho):
        con = self._conectar()
        try:
            return trabalho(con)
        except (sqlite3.Error, OSError) as e:
            raise RegistroIndisponivel(type(e).__name__) from None
        finally:
            con.close()

    @staticmethod
    def _sal(con: sqlite3.Connection) -> str:
        linha = con.execute("SELECT valor FROM meta WHERE chave='sal'").fetchone()
        if linha is None:
            raise sqlite3.OperationalError("sal ausente")
        return linha[0]

    def _marcar_incertos(self, con: sqlite3.Connection) -> None:
        con.execute("UPDATE acoes SET estado='incerto' WHERE estado='em_andamento' AND criado_em <= ?",
                    (self._agora() - self.incerto_apos_s,))

    # -- uso --------------------------------------------------------------------------------------
    def reservar(self, tipo, report, steams, chave_alternativa=None) -> Reserva:
        """Tenta reservar a ação. `ok=True` só para UM chamador (processo ou thread); os outros recebem o estado atual.
        Sem número de report, passe `report=None` e a `chave_alternativa` explícita."""
        t, r, s = _chave(tipo, report, steams, chave_alternativa)
        token, agora = secrets.token_hex(8), self._agora()

        def trabalho(con):
            self._marcar_incertos(con)
            h = _hash(self._sal(con), s)
            try:
                cur = con.execute("INSERT INTO acoes (tipo, report, hash_steams, steams, estado, token, criado_em) "
                                  "VALUES (?,?,?,?,'em_andamento',?,?)", (t, r, h, s, token, agora))
                return Reserva(True, "reservada", cur.lastrowid, token, agora)
            except sqlite3.IntegrityError:
                pass
            # já existe: só uma ação que FALHOU de forma declarada pode ser reservada de novo, e de forma atômica
            cur = con.execute("UPDATE acoes SET estado='em_andamento', token=?, criado_em=?, concluido_em=NULL, steams=? "
                              "WHERE tipo=? AND report=? AND hash_steams=? AND estado='falhou'", (token, agora, s, t, r, h))
            linha = con.execute("SELECT id, estado, criado_em, token FROM acoes WHERE tipo=? AND report=? AND hash_steams=?",
                                (t, r, h)).fetchone()
            if linha is None:
                raise sqlite3.OperationalError("registro sumiu")
            if cur.rowcount == 1 and linha[3] == token:
                return Reserva(True, "reservada", linha[0], token, agora)
            return Reserva(False, linha[1], linha[0], "", linha[2])

        return self._executar(trabalho)

    def concluir(self, reserva: Reserva, ok: bool) -> None:
        """Grava "feito" ou "falhou". Vale só para quem tem a reserva; se virou "incerto" no meio, o resultado real é gravado."""
        if not reserva.ok:
            raise ValueError("só quem reservou conclui")
        estado = "feito" if ok else "falhou"

        def trabalho(con):
            cur = con.execute("UPDATE acoes SET estado=?, concluido_em=? WHERE id=? AND token=? "
                              "AND estado IN ('em_andamento','incerto')", (estado, self._agora(), reserva.id, reserva.token))
            if cur.rowcount != 1:
                raise sqlite3.OperationalError("reserva não encontrada")

        self._executar(trabalho)

    def marcar_incerta(self, reserva: Reserva) -> None:
        """A ação não deu resultado confiável (erro no meio): fica "incerta" e pede revisão do staff."""
        if not reserva.ok:
            raise ValueError("só quem reservou marca")

        def trabalho(con):
            con.execute("UPDATE acoes SET estado='incerto' WHERE id=? AND token=? AND estado='em_andamento'",
                        (reserva.id, reserva.token))

        self._executar(trabalho)

    def executar_uma_vez(self, tipo, report, steams, acao: Callable[[], object],
                         chave_alternativa=None) -> Tuple[bool, Reserva, object]:
        """Reserva, executa e conclui. Devolve (executou, reserva, resultado). Sem reserva a ação nem começa.
        `NadaAplicado` grava "falhou" (libera nova tentativa); QUALQUER outra exceção grava "incerto"; as duas são repetidas
        para quem chamou. Se o processo cair, a reserva fica sem conclusão e vira "incerto"."""
        reserva = self.reservar(tipo, report, steams, chave_alternativa)
        if not reserva.ok:
            return False, reserva, None
        try:
            resultado = acao()
        except BaseException as e:
            try:
                if isinstance(e, NadaAplicado):
                    self.concluir(reserva, False)
                else:
                    self.marcar_incerta(reserva)
            except RegistroIndisponivel:
                pass                      # fica em_andamento e vira incerto: nunca repete sozinho
            raise
        self.concluir(reserva, True)
        return True, reserva, resultado

    def estado_de(self, tipo, report, steams, chave_alternativa=None) -> Optional[str]:
        t, r, s = _chave(tipo, report, steams, chave_alternativa)

        def trabalho(con):
            self._marcar_incertos(con)
            linha = con.execute("SELECT estado FROM acoes WHERE tipo=? AND report=? AND hash_steams=?",
                                (t, r, _hash(self._sal(con), s))).fetchone()
            return linha[0] if linha else None

        return self._executar(trabalho)

    def incertos(self) -> List[Tuple[int, str, str, str]]:
        """(id, tipo, report, steams) das ações que precisam de revisão do staff."""
        def trabalho(con):
            self._marcar_incertos(con)
            return list(con.execute("SELECT id, tipo, report, steams FROM acoes WHERE estado='incerto' ORDER BY id"))

        return self._executar(trabalho)

    def resolver_incerto(self, id_: int, aplicada: bool) -> None:
        """Decisão do staff depois de conferir no site: 'feito' (já aplicada) ou 'falhou' (libera nova tentativa)."""
        def trabalho(con):
            cur = con.execute("UPDATE acoes SET estado=?, concluido_em=? WHERE id=? AND estado='incerto'",
                              ("feito" if aplicada else "falhou", self._agora(), int(id_)))
            if cur.rowcount != 1:
                raise sqlite3.OperationalError("não está incerto")

        self._executar(trabalho)

    def limpar(self) -> Tuple[int, int]:
        """Retenção: depois de `retencao_dias`, apaga as "falhou" e tira o steam em claro das "feito" (ficam tipo, report e o
        hash, que continua barrando a repetição). Devolve (apagadas, anonimizadas). Em andamento e incerto não mudam."""
        corte = self._agora() - self.retencao_dias * 86400

        def trabalho(con):
            apagadas = con.execute("DELETE FROM acoes WHERE estado='falhou' AND concluido_em IS NOT NULL "
                                   "AND concluido_em < ?", (corte,)).rowcount
            anonimizadas = con.execute("UPDATE acoes SET steams=NULL WHERE estado='feito' AND steams IS NOT NULL "
                                       "AND concluido_em IS NOT NULL AND concluido_em < ?", (corte,)).rowcount
            return apagadas, anonimizadas

        return self._executar(trabalho)
