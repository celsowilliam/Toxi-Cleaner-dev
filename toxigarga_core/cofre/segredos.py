r"""Cofre de segredos por usuário/PC: nome -> valor, protegido por DPAPI.

O arquivo fica fora da OneDrive (``%LOCALAPPDATA%\GargaIntel\cofre``) e só a mesma conta do
Windows, na mesma máquina, consegue abri-lo. Os valores nunca aparecem em ``repr``, mensagens de
erro ou logs; ``listar`` devolve apenas nomes. Escrita atômica (arquivo temporário + replace).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Callable, List, Optional

from . import dpapi

log = logging.getLogger("toxigarga.cofre.segredos")

CABECALHO = b"TGSEGR01"
_ENTROPIA = b"toxigarga-segredos-v1"
_NOME_VALIDO = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
_lock = threading.RLock()


class ErroSegredos(Exception):
    """Falha do cofre de segredos (mensagem sem valores)."""


def pasta_padrao() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "GargaIntel" / "cofre"


class CofreSegredos:
    def __init__(self, caminho: Optional[os.PathLike] = None,
                 proteger: Callable[[bytes], bytes] = None,
                 desproteger: Callable[[bytes], bytes] = None) -> None:
        self._caminho = Path(caminho) if caminho else pasta_padrao() / "segredos.dat"
        self._proteger = proteger or (lambda b: dpapi.proteger(b, _ENTROPIA))
        self._desproteger = desproteger or (lambda b: dpapi.desproteger(b, _ENTROPIA))

    def __repr__(self) -> str:
        return f"CofreSegredos({self._caminho.name!r})"

    @property
    def caminho(self) -> Path:
        return self._caminho

    # -- leitura/escrita do arquivo inteiro -----------------------------------------
    def _carregar(self) -> dict:
        if not self._caminho.exists():
            return {}
        bruto = self._caminho.read_bytes()
        if not bruto.startswith(CABECALHO):
            raise ErroSegredos("arquivo do cofre com formato desconhecido")
        try:
            dados = json.loads(self._desproteger(bruto[len(CABECALHO):]).decode("utf-8"))
        except Exception:
            raise ErroSegredos("não foi possível abrir o cofre (outro usuário/PC ou arquivo corrompido)") from None
        if not isinstance(dados, dict):
            raise ErroSegredos("conteúdo do cofre inválido")
        return dados

    def _gravar(self, dados: dict) -> None:
        conteudo = CABECALHO + self._proteger(json.dumps(dados, ensure_ascii=False).encode("utf-8"))
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._caminho.with_name(self._caminho.name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._caminho)

    @staticmethod
    def _checar_nome(nome: str) -> None:
        if not isinstance(nome, str) or not _NOME_VALIDO.match(nome):
            raise ErroSegredos("nome de segredo inválido (use letras, números, _ . -)")

    # -- API ---------------------------------------------------------------------------
    def guardar(self, nome: str, valor: str) -> None:
        self._checar_nome(nome)
        if not isinstance(valor, str):
            raise ErroSegredos("o valor do segredo deve ser texto")
        with _lock:
            dados = self._carregar()
            dados[nome] = valor
            self._gravar(dados)

    def ler(self, nome: str, padrao: Optional[str] = None) -> Optional[str]:
        self._checar_nome(nome)
        with _lock:
            return self._carregar().get(nome, padrao)

    def existe(self, nome: str) -> bool:
        return self.ler(nome) is not None

    def listar(self) -> List[str]:
        with _lock:
            return sorted(self._carregar())

    def remover(self, nome: str) -> bool:
        self._checar_nome(nome)
        with _lock:
            dados = self._carregar()
            if nome not in dados:
                return False
            del dados[nome]
            self._gravar(dados)
            return True
