"""Pareamento do PC/notebook com a equipe: URL, anon key e código pessoal no cofre DPAPI.

O Celso (ou o painel admin) entrega uma STRING DE PAREAMENTO por pessoa: ``TG1.<base64url(json)>``
com ``u`` (URL do Supabase), ``k`` (anon key, pública por desenho) e ``c`` (código pessoal).
A pessoa cola uma vez em cada aparelho; o app valida no servidor (``quem_sou_eu``) e só então grava no
cofre. A string e o código nunca vão para log, repositório ou executável. O mesmo código serve em vários
aparelhos da mesma pessoa; cada instalação ganha um ``DISPOSITIVO_ID`` próprio (usado no placar).
"""
from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

from .segredos import CofreSegredos

PREFIXO = "TG1."
NOME_URL = "SUPABASE_URL"
NOME_CHAVE = "SUPABASE_KEY"
NOME_CODIGO = "EQUIPE_CODIGO"
NOME_DISPOSITIVO = "DISPOSITIVO_ID"
NOME_PERFIL = "EQUIPE_PERFIL"   # nome/admin_id/papel confirmados pelo servidor (não é segredo)


class ErroPareamento(Exception):
    """Mensagem sem o conteúdo da string/código."""


@dataclass(frozen=True)
class ConfigEquipe:
    url: str
    chave: str
    codigo: str = field(repr=False)
    dispositivo: str = ""

    def __repr__(self) -> str:
        return f"ConfigEquipe(url={self.url!r})"


def montar_string(url: str, chave_anon: str, codigo: str) -> str:
    bruto = json.dumps({"u": url, "k": chave_anon, "c": codigo}, separators=(",", ":")).encode("utf-8")
    return PREFIXO + base64.urlsafe_b64encode(bruto).decode("ascii").rstrip("=")


def ler_string(texto: str):
    """Devolve (url, chave_anon, codigo) ou levanta ErroPareamento (sem eco do conteúdo)."""
    texto = (texto or "").strip()
    if not texto.startswith(PREFIXO):
        raise ErroPareamento("string de pareamento inválida (deve começar com TG1.)")
    corpo = texto[len(PREFIXO):]
    try:
        dados = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
        url, chave, codigo = str(dados["u"]).strip(), str(dados["k"]).strip(), str(dados["c"]).strip()
    except Exception:
        raise ErroPareamento("string de pareamento corrompida") from None
    if not url.startswith("https://") or not chave or not codigo.startswith("tg_"):
        raise ErroPareamento("string de pareamento com campos inválidos")
    return url, chave, codigo


def dispositivo_id(cofre: CofreSegredos) -> str:
    """Identificador estável desta instalação (gerado na primeira vez)."""
    atual = cofre.ler(NOME_DISPOSITIVO)
    if atual:
        return atual
    novo = str(uuid.uuid4())
    cofre.guardar(NOME_DISPOSITIVO, novo)
    return novo


def carregar(cofre: Optional[CofreSegredos] = None) -> Optional[ConfigEquipe]:
    """Configuração pareada, ou None se este aparelho ainda não foi pareado."""
    cofre = cofre or CofreSegredos()
    url, chave, codigo = cofre.ler(NOME_URL), cofre.ler(NOME_CHAVE), cofre.ler(NOME_CODIGO)
    if not (url and chave and codigo):
        return None
    return ConfigEquipe(url=url, chave=chave, codigo=codigo, dispositivo=dispositivo_id(cofre))


def parear(texto: str, cofre: Optional[CofreSegredos] = None,
           validar: Optional[Callable[[str, str, str], dict]] = None) -> dict:
    """Valida a string no servidor e grava no cofre. Devolve {nome, admin_id, papel}.

    ``validar(url, chave, codigo) -> dict`` (padrão: ``ClienteEquipe.quem_sou_eu``). Se falhar, NADA é gravado.
    """
    cofre = cofre or CofreSegredos()
    url, chave, codigo = ler_string(texto)
    if validar is None:
        from ..history import ClienteEquipe

        def validar(u, k, c):  # noqa: E306
            return ClienteEquipe(u, k, c).quem_sou_eu()

    try:
        perfil = validar(url, chave, codigo)
    except Exception as e:
        raise ErroPareamento(f"o servidor não aceitou este código ({type(e).__name__})") from None
    cofre.guardar(NOME_URL, url)
    cofre.guardar(NOME_CHAVE, chave)
    cofre.guardar(NOME_CODIGO, codigo)
    cofre.guardar(NOME_PERFIL, json.dumps({k: perfil.get(k) for k in ("nome", "admin_id", "papel")},
                                          ensure_ascii=False))
    dispositivo_id(cofre)
    return {k: perfil.get(k) for k in ("nome", "admin_id", "papel")}


def perfil(cofre: Optional[CofreSegredos] = None) -> Optional[dict]:
    """Nome/admin_id/papel guardados no pareamento (para a interface decidir o que mostrar)."""
    bruto = (cofre or CofreSegredos()).ler(NOME_PERFIL)
    return json.loads(bruto) if bruto else None


def desparear(cofre: Optional[CofreSegredos] = None) -> None:
    """Remove o código deste aparelho (a revogação no servidor é feita pelo admin)."""
    cofre = cofre or CofreSegredos()
    for nome in (NOME_CODIGO, NOME_PERFIL):
        cofre.remover(nome)
