"""Manifesto de atualização (JSON) e sua forma canônica para assinatura."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, List, Mapping, Optional

from .erros import ErroManifesto
from .versao import parse_versao

_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
TAMANHO_MAX_MANIFESTO = 1024 * 1024  # 1 MiB


@dataclass(frozen=True)
class Manifesto:
    versao: str
    url: str
    sha256: str
    tamanho: int
    notas: List[str] = field(default_factory=list)
    assinatura: Optional[str] = None  # Ed25519 em base64, opcional

    def dados_assinados(self) -> bytes:
        """Bytes que a assinatura cobre: JSON canônico sem o campo 'assinatura'."""
        corpo = {
            "versao": self.versao,
            "url": self.url,
            "sha256": self.sha256.lower(),
            "tamanho": self.tamanho,
            "notas": list(self.notas),
        }
        return json.dumps(corpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def para_dict(self) -> dict:
        """Manifesto completo (inclui a assinatura) para guardar junto do artefato baixado."""
        d = json.loads(self.dados_assinados().decode("utf-8"))
        if self.assinatura:
            d["assinatura"] = self.assinatura
        return d

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "Manifesto":
        if not isinstance(dados, Mapping):
            raise ErroManifesto("manifesto não é um objeto JSON")
        try:
            versao = str(dados["versao"])
            url = str(dados["url"])
            sha = str(dados["sha256"])
            tamanho = dados["tamanho"]
        except KeyError as e:
            raise ErroManifesto(f"campo obrigatório ausente: {e.args[0]}") from None
        try:
            parse_versao(versao)
        except ValueError as e:
            raise ErroManifesto(str(e)) from None
        if not url.strip():
            raise ErroManifesto("url vazia")
        if not _SHA256.match(sha):
            raise ErroManifesto("sha256 inválido (esperado 64 caracteres hexadecimais)")
        if isinstance(tamanho, bool) or not isinstance(tamanho, int) or tamanho <= 0:
            raise ErroManifesto("tamanho deve ser um inteiro positivo")
        notas = dados.get("notas") or []
        if isinstance(notas, str):
            notas = [notas]
        if not isinstance(notas, list):
            raise ErroManifesto("notas deve ser lista de textos")
        assinatura = dados.get("assinatura")
        if assinatura is not None and not isinstance(assinatura, str):
            raise ErroManifesto("assinatura deve ser texto base64")
        return cls(versao=versao, url=url, sha256=sha.lower(), tamanho=tamanho,
                   notas=[str(n) for n in notas], assinatura=assinatura)

    @classmethod
    def de_bytes(cls, bruto: bytes) -> "Manifesto":
        if len(bruto) > TAMANHO_MAX_MANIFESTO:
            raise ErroManifesto("manifesto grande demais")
        try:
            return cls.de_dict(json.loads(bruto.decode("utf-8-sig")))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise ErroManifesto(f"manifesto ilegível: {e}") from None
