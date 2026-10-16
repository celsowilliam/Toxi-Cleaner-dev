"""Schema de um registro de historico (compartilhado por Garga e ToxiBot)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional

MODULOS_HISTORICO = ("garga", "toxi")


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _para_utc(valor: Any) -> datetime:
    if isinstance(valor, datetime):
        dt = valor
    else:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.astimezone()  # ingenuo = horario local da maquina
    return dt.astimezone(timezone.utc)


@dataclass
class Registro:
    modulo: str
    tipo: str
    admin_id: str = ""
    alvo: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    criado_em: datetime = field(default_factory=agora_utc)
    app_versao: str = ""
    enviado: bool = False

    def __post_init__(self) -> None:
        if self.modulo not in MODULOS_HISTORICO:
            raise ValueError(f"modulo invalido para o historico: {self.modulo!r}")
        if not self.tipo:
            raise ValueError("tipo obrigatorio")
        uuid.UUID(self.id)  # valida o formato
        self.admin_id = str(self.admin_id or "")
        self.alvo = str(self.alvo or "")
        self.criado_em = _para_utc(self.criado_em)

    def para_dict(self) -> Dict[str, Any]:
        """Forma de armazenamento local (inclui ``enviado``)."""
        return {
            "id": self.id, "modulo": self.modulo, "tipo": self.tipo,
            "admin_id": self.admin_id, "alvo": self.alvo, "payload": self.payload,
            "criado_em": self.criado_em.isoformat(), "app_versao": self.app_versao,
            "enviado": self.enviado,
        }

    def para_linha_nuvem(self) -> Dict[str, Any]:
        """Linha para a tabela ``historico`` do Supabase (sem ``enviado``, que e local)."""
        d = self.para_dict()
        d.pop("enviado")
        return d

    @classmethod
    def de_dict(cls, d: Mapping[str, Any]) -> "Registro":
        return cls(
            id=str(d["id"]), modulo=d["modulo"], tipo=d["tipo"],
            admin_id=d.get("admin_id", ""), alvo=d.get("alvo", ""),
            payload=dict(d.get("payload") or {}),
            criado_em=d.get("criado_em") or agora_utc(),
            app_versao=d.get("app_versao", ""), enviado=bool(d.get("enviado", False)),
        )


def novo_registro(modulo: str, tipo: str, *, admin_id: str = "", alvo: str = "",
                  payload: Optional[Mapping[str, Any]] = None, app_versao: str = "") -> Registro:
    return Registro(modulo=modulo, tipo=tipo, admin_id=admin_id, alvo=alvo,
                    payload=dict(payload or {}), app_versao=app_versao)
