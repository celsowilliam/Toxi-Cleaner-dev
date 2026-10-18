"""Cliente das RPC da equipe (histórico compartilhado, placar e painel admin).

Cada chamada envia o CÓDIGO PESSOAL no corpo (nunca na URL) com a anon key só como ``apikey``.
Respostas do servidor: ``{"ok": true, ...}`` ou ``{"ok": false, "erro": "..."}``. Erros viram exceções
sem incluir código, chave ou cabeçalhos. Transporte injetável (testes sem rede).
"""
from __future__ import annotations

import datetime as _dt
import json
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .erros import ErroPermanente, ErroTemporario
from .nuvem import Transporte, transporte_urllib


class ErroEquipe(ErroPermanente):
    """O servidor recusou a operação; ``erro`` é o motivo curto (ex.: acesso_negado, ultimo_admin)."""

    def __init__(self, erro: str) -> None:
        super().__init__(erro)
        self.erro = erro


class AcessoNegado(ErroEquipe):
    """Código inválido, revogado ou sem o papel exigido."""


class LimiteExcedido(ErroTemporario):
    """Limite de uso do servidor: tentar de novo mais tarde."""


def _iso(d) -> str:
    return d.isoformat() if isinstance(d, (_dt.date, _dt.datetime)) else str(d)


class ClienteEquipe:
    def __init__(self, url: str, chave_anon: str, codigo: str,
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
        self._transporte = transporte or transporte_urllib
        self._timeout = timeout

    def __repr__(self) -> str:  # nunca mostra chave nem código
        return f"ClienteEquipe(base={self._base!r})"

    # -- baixo nível -------------------------------------------------------------------
    def _rpc(self, nome: str, **params: Any) -> Dict[str, Any]:
        corpo = json.dumps({"p_codigo": self._codigo, **params}, ensure_ascii=False).encode("utf-8")
        cab = {"apikey": self._chave, "Authorization": f"Bearer {self._chave}",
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

    # -- identidade ----------------------------------------------------------------------
    def quem_sou_eu(self) -> Dict[str, Any]:
        """{nome, admin_id, papel} — usado no pareamento."""
        return self._rpc("quem_sou_eu")

    # -- limpezas -------------------------------------------------------------------------
    def registrar_execucoes(self, execucoes: Iterable[Mapping[str, Any]]) -> int:
        """Cada item: id, dia, status (incompleto|completo), iniciada_em, finalizada_em, numeros, app_versao."""
        return int(self._rpc("registrar_execucoes", p_execucoes=list(execucoes)).get("recebidas", 0))

    def resumo_limpezas(self, desde, ate, admin_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return self._rpc("resumo_limpezas", p_desde=_iso(desde), p_ate=_iso(ate), p_admin_id=admin_id)["linhas"]

    def dia_limpo(self, dia) -> Dict[str, Any]:
        return self._rpc("dia_limpo", p_dia=_iso(dia))

    def registrar_eventos(self, eventos: Iterable[Mapping[str, Any]]) -> int:
        return int(self._rpc("registrar_eventos", p_eventos=list(eventos)).get("recebidos", 0))

    # -- placar ------------------------------------------------------------------------------
    def placar_registrar(self, dispositivo: str, dia, smurfs: int, principais: int) -> Dict[str, int]:
        """Totais ABSOLUTOS do dia neste aparelho. Devolve o total da pessoa (soma dos aparelhos)."""
        r = self._rpc("placar_registrar", p_dispositivo=str(dispositivo), p_dia=_iso(dia),
                      p_smurfs=int(smurfs), p_principais=int(principais))
        return {"smurfs": int(r["smurfs"]), "principais": int(r["principais"])}

    def placar_importar(self, linhas: Iterable[Mapping[str, Any]]) -> int:
        """Importação única do placar local antigo: [{dia, smurfs, principais}] de dias anteriores a hoje."""
        return int(self._rpc("placar_importar", p_linhas=list(linhas)).get("importadas", 0))

    def placar_ler(self, desde, ate, admin_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return self._rpc("placar_ler", p_desde=_iso(desde), p_ate=_iso(ate), p_admin_id=admin_id)["linhas"]

    # -- painel admin (exige papel admin no servidor) -----------------------------------------------
    def admin_listar_pessoas(self) -> List[Dict[str, Any]]:
        return self._rpc("admin_listar_pessoas")["pessoas"]

    def admin_criar_pessoa(self, nome: str, admin_id: str, papel: str = "membro") -> str:
        """Devolve o código novo UMA vez: mostrar na tela e nunca logar/gravar."""
        return str(self._rpc("admin_criar_pessoa", p_nome=nome, p_admin_id=admin_id, p_papel=papel)["codigo"])

    def admin_regerar_codigo(self, admin_id: str) -> str:
        return str(self._rpc("admin_regerar_codigo", p_admin_id=admin_id)["codigo"])

    def admin_revogar(self, admin_id: str) -> None:
        self._rpc("admin_revogar", p_admin_id=admin_id)

    def admin_definir_papel(self, admin_id: str, papel: str) -> None:
        self._rpc("admin_definir_papel", p_admin_id=admin_id, p_papel=papel)

    def admin_auditoria(self, limite: int = 100) -> List[Dict[str, Any]]:
        return self._rpc("admin_auditoria", p_limite=int(limite))["linhas"]
