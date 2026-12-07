"""Cliente das RPC da equipe (histórico compartilhado, execuções de limpeza e placar).

UM código por equipe, enviado no corpo (nunca na URL) com a anon key só como ``apikey``. Cada gravação leva o admin
(GCID + nome) informado no app; o servidor grava ESSE admin, nunca o que vier dentro do evento. Não há identificação
de PC. Respostas: ``{"ok": true, ...}`` ou ``{"ok": false, "erro": "..."}``. Erros viram exceções sem incluir código,
chave ou cabeçalhos. Transporte injetável (testes sem rede).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional

from . import conta
from .erros import ErroPermanente, ErroTemporario
from .nuvem import Transporte, transporte_urllib

_RE_GCID = re.compile(r"^[0-9]{4,8}$")


class ErroEquipe(ErroPermanente):
    """O servidor recusou a operação; ``erro`` é o motivo curto (ex.: acesso_negado, gcid_invalido)."""

    def __init__(self, erro: str) -> None:
        super().__init__(erro)
        self.erro = erro


class AcessoNegado(ErroEquipe):
    """Código da equipe inválido ou já rotacionado."""


class LimiteExcedido(ErroTemporario):
    """Limite de uso do servidor: tentar de novo mais tarde."""


def gcid_valido(gcid: str) -> bool:
    """GCID = ID de membro da GC: 4 a 8 dígitos (mesma regra do servidor)."""
    return bool(_RE_GCID.match(str(gcid or "")))


def nome_valido(nome: str) -> bool:
    nome = str(nome or "").strip()
    return 1 <= len(nome) <= 80 and not any(ord(c) < 32 or ord(c) == 127 for c in nome)


def _iso(d) -> str:
    return d.isoformat() if isinstance(d, (_dt.date, _dt.datetime)) else str(d)


class ClienteEquipe:
    def __init__(self, url: str, chave_anon: str, codigo: str, admin_gcid: str = "", admin_nome: str = "",
                 transporte: Optional[Transporte] = None, timeout: float = 20.0) -> None:
        url = (url or "").strip().rstrip("/")
        local = url.startswith("http://localhost") or url.startswith("http://127.0.0.1")
        if not url or not chave_anon or not codigo:
            raise ValueError("URL, chave e código são obrigatórios")
        if not (url.startswith("https://") or local):
            raise ValueError("a URL do Supabase deve usar https")
        self._base = f"{url}/rest/v1/rpc/"
        self._chave = chave_anon
        self._codigo = codigo
        self._gcid = str(admin_gcid or "").strip()
        self._nome = str(admin_nome or "").strip()
        self._transporte = transporte or transporte_urllib
        self._timeout = timeout

    def __repr__(self) -> str:  # nunca mostra chave nem código
        return f"ClienteEquipe(base={self._base!r})"

    # -- baixo nível -------------------------------------------------------------------
    def _rpc(self, nome: str, admin: bool = True, **params: Any) -> Dict[str, Any]:
        """``admin=True`` acrescenta p_gcid/p_nome (funções de gravação e o pareamento)."""
        base: Dict[str, Any] = {"p_codigo": self._codigo}
        if admin:
            base.update({"p_gcid": self._gcid, "p_nome": self._nome})
        corpo = json.dumps({**base, **params}, ensure_ascii=False).encode("utf-8")
        cab = {"apikey": self._chave, "Authorization": f"Bearer {conta.portador(self._chave)}",
               "Content-Type": "application/json"}
        status, texto = self._transporte("POST", self._base + nome, cab, corpo, self._timeout)
        if status in (408, 425, 429) or status >= 500:
            raise ErroTemporario(f"HTTP {status}")
        if status != 200:
            raise ErroPermanente(f"HTTP {status}: serviço do histórico indisponível ou não configurado")
        try:
            dados = json.loads(texto)
        except ValueError:
            raise ErroPermanente("resposta inválida do servidor") from None
        if not isinstance(dados, dict):
            raise ErroPermanente("resposta inválida do servidor")
        if dados.get("ok") is not True:
            erro = str(dados.get("erro") or "erro_desconhecido")
            if erro == "acesso_negado":
                raise AcessoNegado(erro)
            if erro == "limite_excedido":
                raise LimiteExcedido(erro)
            raise ErroEquipe(erro)
        dados.pop("ok", None)
        return dados

    # -- pareamento ----------------------------------------------------------------------
    def validar(self) -> Dict[str, Any]:
        """Confirma o código da equipe e a identidade (GCID + nome). Devolve {versao}."""
        return self._rpc("equipe_validar")

    # -- histórico da equipe (leitura) -----------------------------------------------------
    def ler_historico(self, limite: int = 300, modulo: Optional[str] = None, desde: Optional[str] = None) -> List[Dict[str, Any]]:
        """Registros mais recentes primeiro: id, modulo, tipo, admin_id (GCID), admin_nome, alvo, payload, criado_em."""
        return self._rpc("ler_historico", admin=False, p_limite=int(limite), p_modulo=modulo, p_desde=desde)["linhas"]

    def registrar_eventos(self, eventos: Iterable[Mapping[str, Any]]) -> int:
        return int(self._rpc("registrar_eventos", p_eventos=list(eventos)).get("recebidos", 0))

    # -- presença por report (migration 0006) ----------------------------------------------
    def definir_timeout(self, segundos: float) -> None:
        self._timeout = segundos

    def presenca_bater(self, report: str) -> List[Dict[str, Any]]:
        """Marca este admin no report e devolve os outros: [{nome, ha_segundos}]. A hora é a do servidor."""
        return self._rpc("presenca_bater", p_report=str(report)).get("outros")

    def presenca_sair(self, report: str) -> None:
        self._rpc("presenca_sair", p_report=str(report))

    # -- limpezas -------------------------------------------------------------------------
    def registrar_execucoes(self, execucoes: Iterable[Mapping[str, Any]]) -> int:
        """Cada item: id, dia, status (incompleto|completo), iniciada_em, finalizada_em, numeros, app_versao."""
        return int(self._rpc("registrar_execucoes", p_execucoes=list(execucoes)).get("recebidas", 0))

    def registrar_reports(self, reports: Iterable[Mapping[str, Any]]) -> int:
        """Reports limpos: report_id, dia, grupo, resultado, motivo, duplicado_de, limpo_em (migration 0004)."""
        return int(self._rpc("registrar_reports", p_reports=list(reports)).get("recebidas", 0))

    def ler_reports(self, desde, ate) -> List[Dict[str, Any]]:
        return self._rpc("ler_reports", admin=False, p_desde=_iso(desde), p_ate=_iso(ate))["linhas"]

    def registrar_conclusoes(self, itens: Iterable[Mapping[str, Any]]) -> None:
        self._rpc("registrar_conclusoes", p_itens=list(itens))

    def ler_conclusoes(self, dias: int) -> List[Dict[str, Any]]:
        return self._rpc("ler_conclusoes", admin=False, p_dias=int(dias))["linhas"]

    def resumo_limpezas(self, desde, ate, gcid: Optional[str] = None) -> List[Dict[str, Any]]:
        return self._rpc("resumo_limpezas", admin=False, p_desde=_iso(desde), p_ate=_iso(ate), p_gcid=gcid)["linhas"]

    def dia_limpo(self, dia) -> Dict[str, Any]:
        return self._rpc("dia_limpo", admin=False, p_dia=_iso(dia))

    def ultimo_dia_limpo(self) -> Dict[str, Any]:
        """Último dia com limpeza completa na equipe: {limpo, dia?, por?, quando?} (migration 0007)."""
        return self._rpc("ultimo_dia_limpo", admin=False)

    # -- placar ------------------------------------------------------------------------------
    def placar_registrar(self, dia, smurfs: int, principais: int) -> Dict[str, int]:
        """Totais ABSOLUTOS do dia deste admin (o servidor nunca diminui). Devolve o total do admin no dia."""
        r = self._rpc("placar_registrar", p_dia=_iso(dia), p_smurfs=int(smurfs), p_principais=int(principais))
        return {"smurfs": int(r["smurfs"]), "principais": int(r["principais"])}

    def placar_corrigir(self, dia, smurfs: int, principais: int) -> Dict[str, int]:
        """Correção MANUAL do dia deste admin: define o valor (pode diminuir). Precisa da migration 0005."""
        r = self._rpc("placar_corrigir", p_dia=_iso(dia), p_smurfs=int(smurfs), p_principais=int(principais))
        return {"smurfs": int(r["smurfs"]), "principais": int(r["principais"])}

    def placar_importar(self, linhas: Iterable[Mapping[str, Any]]) -> int:
        """Importação única do placar local antigo: [{dia, smurfs, principais}] de dias anteriores a hoje."""
        return int(self._rpc("placar_importar", p_linhas=list(linhas)).get("importadas", 0))

    def placar_ler(self, desde, ate, gcid: Optional[str] = None) -> List[Dict[str, Any]]:
        return self._rpc("placar_ler", admin=False, p_desde=_iso(desde), p_ate=_iso(ate), p_gcid=gcid)["linhas"]
