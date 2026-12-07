"""Registro compartilhado de ações reais: impede que duas telas ou dois processos apliquem a mesma ação.

Regras (REGRAS_SEGURANCA_APP.md, seção c):
- UNIQUE (tipo, report, hash dos steams): vale para qualquer tela ou processo que use o mesmo arquivo.
- Por conta (G4): nenhuma conta entra em duas ações do mesmo report e grupo (todos os `*.punir` são um grupo só), mesmo
  com outro conjunto de contas, outro tipo de punição ou depois de reabrir o app.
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
import pathlib
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from typing import Callable, Iterable, List, Mapping, Optional, Tuple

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
# uma linha por conta de cada ação (G4): só o hash e a letra da tela. Vale enquanto a ação não for "falhou"
_SQL_CONTAS = """
CREATE TABLE IF NOT EXISTS contas (
    acao_id INTEGER NOT NULL,
    grupo TEXT NOT NULL,
    report TEXT NOT NULL,
    espaco TEXT NOT NULL,
    hash_conta TEXT NOT NULL,
    letra TEXT NOT NULL,
    origem TEXT NOT NULL,
    UNIQUE (acao_id, hash_conta)
)"""
_SQL_META = "CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)"


# Ordem do Celso (30/11/2026): sem nada gravado no PC, estas ações são do APP NOVO e o programa antigo as recusa. A volta
# de emergência grava "classico" por cima. Fora da lista (ex.: `toxi.devolver_rp`), continua do antigo.
DO_APP_POR_PADRAO = frozenset({
    "toxi.punir", "toxi.resultado", "garga.punir", "smurf.punir", "garga.placar", "garga.planilha", "emac.marcar",
    "replay.planilha", "replay.drive", "replay.apagar",
})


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
    repetida: bool = False   # o Clássico repetindo uma ação "feito" que é dele: o histórico "feito" nunca se perde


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


def _grupo(tipo: str) -> str:
    """Todos os `*.punir` e o Resultado do report disputam as mesmas contas do report; os outros tipos, só entre si."""
    return "punir" if tipo.endswith(".punir") or tipo == "toxi.resultado" else tipo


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
                con.execute(_SQL_CONTAS)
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
    def reservar(self, tipo, report, steams, chave_alternativa=None, espaco: str = "steam",
                 letras: Optional[Mapping[str, str]] = None, origem: str = "novo") -> Reserva:
        """Tenta reservar a ação. `ok=True` só para UM chamador (processo ou thread); os outros recebem o estado atual.
        Sem número de report, passe `report=None` e a `chave_alternativa` explícita.

        Por conta (G4): se QUALQUER conta já está em ação não "falhou" do mesmo grupo e report, recusa. `espaco` diz que
        identificador é esse ("steam", "gc"...): com ação de outro espaço no report não dá para comparar, então recusa.
        `letras` (conta -> letra) serve para a revisão do staff mostrar a letra, nunca a conta.

        `origem="classico"`: o Clássico pode repetir o que ELE já fez ("feito"), como hoje; nunca passa por cima de ação
        do app novo, nem de "em_andamento" ou "incerto" de qualquer origem."""
        t, r, s = _chave(tipo, report, steams, chave_alternativa)
        contas = s.split(",") if s else []
        grupo, esp = _grupo(t), str(espaco or "").strip().lower()
        if not esp:
            raise ValueError("espaço de identificador inválido")
        if origem not in ("novo", "classico"):
            raise ValueError("origem inválida")
        # o que o Clássico pode repetir: ação "feito" cujas contas são todas dele
        propria = " AND NOT (c.origem='classico' AND a.estado='feito')" if origem == "classico" else ""
        token, agora = secrets.token_hex(8), self._agora()

        def na_transacao(con):
            self._marcar_incertos(con)
            sal = self._sal(con)
            h = _hash(sal, s)
            hashes = [_hash(sal, c) for c in contas]
            marcas = ",".join("?" * len(hashes)) or "NULL"
            ocupada = con.execute(
                "SELECT a.estado, a.id, a.criado_em FROM contas c JOIN acoes a ON a.id = c.acao_id "
                "WHERE c.grupo=? AND c.report=? AND a.estado<>'falhou' "
                "AND (c.espaco<>? OR c.hash_conta IN (%s))%s ORDER BY a.id LIMIT 1" % (marcas, propria),
                (grupo, r, esp, *hashes)).fetchone()
            if ocupada is not None:
                return Reserva(False, ocupada[0], ocupada[1], "", ocupada[2])
            try:
                id_ = con.execute("INSERT INTO acoes (tipo, report, hash_steams, steams, estado, token, criado_em) "
                                  "VALUES (?,?,?,?,'em_andamento',?,?)", (t, r, h, s, token, agora)).lastrowid
            except sqlite3.IntegrityError:
                # já existe: só uma ação que FALHOU de forma declarada pode ser reservada de novo, e de forma atômica
                cur = con.execute("UPDATE acoes SET estado='em_andamento', token=?, criado_em=?, concluido_em=NULL, "
                                  "steams=? WHERE tipo=? AND report=? AND hash_steams=? AND estado='falhou'",
                                  (token, agora, s, t, r, h))
                linha = con.execute("SELECT id, estado, criado_em, token FROM acoes WHERE tipo=? AND report=? "
                                    "AND hash_steams=?", (t, r, h)).fetchone()
                if linha is None:
                    raise sqlite3.OperationalError("registro sumiu")
                if cur.rowcount != 1 or linha[3] != token:
                    if origem == "classico" and linha[1] == "feito" and con.execute(
                            "SELECT 1 FROM contas WHERE acao_id=? AND origem='classico'", (linha[0],)).fetchone():
                        return Reserva(True, "reservada", linha[0], linha[3], agora, True)     # nada muda no registro
                    return Reserva(False, linha[1], linha[0], "", linha[2])
                id_ = linha[0]
            con.execute("DELETE FROM contas WHERE acao_id=?", (id_,))
            for conta, hc in zip(contas, hashes):
                con.execute("INSERT INTO contas (acao_id, grupo, report, espaco, hash_conta, letra, origem) "
                            "VALUES (?,?,?,?,?,?,?)", (id_, grupo, r, esp, hc, str((letras or {}).get(conta, "")), origem))
            return Reserva(True, "reservada", id_, token, agora)

        def trabalho(con):
            con.execute("BEGIN IMMEDIATE")        # conferir e gravar numa transação só: dois processos não passam juntos
            try:
                resultado = na_transacao(con)
                con.execute("COMMIT")
                return resultado
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise

        return self._executar(trabalho)

    def concluir(self, reserva: Reserva, ok: bool) -> None:
        """Grava "feito" ou "falhou". Vale só para quem tem a reserva; se virou "incerto" no meio, o resultado real é gravado."""
        if not reserva.ok:
            raise ValueError("só quem reservou conclui")
        if reserva.repetida:
            return                          # já estava "feito" e continua, com ou sem sucesso na repetição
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

        estados = "('feito')" if reserva.repetida else "('em_andamento')"

        def trabalho(con):
            con.execute("UPDATE acoes SET estado='incerto' WHERE id=? AND token=? AND estado IN " + estados,
                        (reserva.id, reserva.token))

        self._executar(trabalho)

    def executar_uma_vez(self, tipo, report, steams, acao: Callable[[], object],
                         chave_alternativa=None, espaco: str = "steam",
                         letras: Optional[Mapping[str, str]] = None) -> Tuple[bool, Reserva, object]:
        """Reserva, executa e conclui. Devolve (executou, reserva, resultado). Sem reserva a ação nem começa.
        `NadaAplicado` grava "falhou" (libera nova tentativa); QUALQUER outra exceção grava "incerto"; as duas são repetidas
        para quem chamou. Se o processo cair, a reserva fica sem conclusão e vira "incerto"."""
        reserva = self.reservar(tipo, report, steams, chave_alternativa, espaco, letras)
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

    # -- quem aplica cada tipo (fonte única entre o Clássico instalado e o app novo) ------------------
    def dono(self, tipo: str) -> str:
        """O que foi gravado neste PC; sem nada gravado, vale `DO_APP_POR_PADRAO`. Valor estranho = "classico".
        "ambos": os dois lados aceitam e a proteção contra repetir é a reserva por conta (`reservar`). Cópia antiga deste
        arquivo lê "ambos" como "classico", e o programa antigo segue funcionando sem atualizar."""
        def trabalho(con):
            linha = con.execute("SELECT valor FROM meta WHERE chave=?", ("dono:" + str(tipo),)).fetchone()
            if linha is None:
                return "novo" if str(tipo) in DO_APP_POR_PADRAO else "classico"
            return linha[0] if linha[0] in ("novo", "ambos") else "classico"

        return self._executar(trabalho)

    def tem_pendente(self, tipo: str, com_incertas: bool = True) -> bool:
        """Há ação "em andamento" (ou, com `com_incertas`, "incerta") deste tipo?"""
        estados = ("em_andamento", "incerto" if com_incertas else "em_andamento")

        def trabalho(con):
            self._marcar_incertos(con)
            return con.execute("SELECT 1 FROM acoes WHERE tipo=? AND estado IN (?, ?) LIMIT 1",
                               (str(tipo), *estados)).fetchone() is not None

        return self._executar(trabalho)

    def definir_dono(self, tipo: str, dono: str) -> None:
        """Virar a chave (só depois do roteiro manual e da ordem do Celso). Nenhuma tela chama isto."""
        if dono not in ("novo", "classico", "ambos"):
            raise ValueError("dono inválido")
        self._executar(lambda con: con.execute("INSERT OR REPLACE INTO meta (chave, valor) VALUES (?, ?)",
                                               ("dono:" + str(tipo), dono)))

    def incertas_do_report(self, report) -> List[Tuple[int, str, str, str]]:
        """(id, tipo, contas, origem) das ações "incertas" de um report, para o staff resolver UMA A UMA no site."""
        def trabalho(con):
            self._marcar_incertos(con)
            return list(con.execute(
                "SELECT a.id, a.tipo, COALESCE(a.steams, ''), COALESCE((SELECT MIN(c.origem) FROM contas c "
                "WHERE c.acao_id = a.id), 'novo') FROM acoes a WHERE a.estado='incerto' AND a.report=? ORDER BY a.id",
                (str(report),)))

        return self._executar(trabalho)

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
            con.execute("DELETE FROM contas WHERE acao_id NOT IN (SELECT id FROM acoes)")
            return apagadas, anonimizadas

        return self._executar(trabalho)


def pendencias(caminho: Optional[str] = None, incerto_apos_s: float = INCERTO_APOS_S_PADRAO,
               agora: Callable[[], float] = time.time) -> List[dict]:
    """Ações que precisam de revisão do staff, SEM conta nem Steam (M1). Só lê: abre em modo só leitura, não cria o
    arquivo nem muda estado. Sem registro ainda: lista vazia. Qualquer falha de leitura: RegistroIndisponivel."""
    caminho = os.path.abspath(caminho or caminho_padrao())
    _sem_onedrive(caminho)
    if not os.path.exists(caminho):
        return []
    try:
        con = sqlite3.connect(pathlib.Path(caminho).as_uri() + "?mode=ro", uri=True, timeout=_ESPERA_BANCO_S)
        try:
            tem_contas = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='contas'").fetchone()
            saida = []
            for id_, tipo, report, criado in con.execute(
                    "SELECT id, tipo, report, criado_em FROM acoes WHERE estado='incerto' "
                    "OR (estado='em_andamento' AND criado_em <= ?) ORDER BY id", (agora() - incerto_apos_s,)).fetchall():
                letras = [] if not tem_contas else [x[0] for x in con.execute(
                    "SELECT letra FROM contas WHERE acao_id=? AND letra<>'' ORDER BY letra", (id_,))]
                saida.append({"id": id_, "tipo": tipo, "report": report, "letras": letras, "desde": criado})
            return saida
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError) as e:
        raise RegistroIndisponivel(type(e).__name__) from None
