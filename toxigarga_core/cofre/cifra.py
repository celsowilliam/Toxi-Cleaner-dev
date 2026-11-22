"""Cifra local (Fernet) com API simples: ``cifrar`` / ``decifrar``.

Compatibilidade: ``Cofre.abrir`` le a chave no formato ja usado pelo Garga
(arquivo com a chave Fernet em texto, ex.: ``GargaIntelKeys/.garga_master.key``)
e os arquivos cifrados continuam no mesmo formato (JSON -> Fernet). Esta
biblioteca NUNCA troca nem migra uma chave existente.

Chave NOVA (``Cofre.criar``): grava com protecao DPAPI quando disponivel
(cabecalho ``TGDPAPI1``); caso contrario em texto, com aviso no log.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import threading
from pathlib import Path
from typing import Any, Optional, Union

from cryptography.fernet import Fernet, InvalidToken

from . import dpapi

log = logging.getLogger("toxigarga.cofre")

CABECALHO_DPAPI = b"TGDPAPI1"
_ENTROPIA = b"toxigarga-core-v1"
_lock = threading.RLock()


class ErroDecifrar(Exception):
    """Token invalido: chave diferente, dado corrompido ou nao cifrado."""


def _lembrar_chave_valida(chave: bytes) -> bytes:
    Fernet(chave)  # levanta ValueError se for invalida
    return chave


def caminho_chave_garga(pasta_dados: os.PathLike) -> Path:
    """Onde o Garga guarda a chave: <pai da pasta de dados>/GargaIntelKeys/.garga_master.key."""
    pai = Path(os.path.normpath(pasta_dados)).parent
    return pai / "GargaIntelKeys" / ".garga_master.key"


class Cofre:
    def __init__(self, chave: bytes) -> None:
        self._fernet = Fernet(_lembrar_chave_valida(chave))

    # -- criacao / abertura da chave --------------------------------------
    @classmethod
    def abrir(cls, caminho_chave: os.PathLike) -> "Cofre":
        """Abre uma chave existente (texto puro do Garga ou protegida por DPAPI). Nao cria nada."""
        bruto = Path(caminho_chave).read_bytes()
        if bruto.startswith(CABECALHO_DPAPI):
            # o bloco do DPAPI é binário: NÃO se tira espaço do fim. Um bloco que termina em byte de espaço/quebra de linha
            # (~2% das chaves) perdia esse byte e a chave nunca mais abria.
            bruto = dpapi.desproteger(bruto[len(CABECALHO_DPAPI):], _ENTROPIA)
        else:
            bruto = bruto.strip()
        return cls(bruto)

    @classmethod
    def criar(cls, caminho_chave: os.PathLike, proteger: bool = True) -> "Cofre":
        """Gera uma chave NOVA em ``caminho_chave``. Recusa se o arquivo ja existir."""
        caminho = Path(caminho_chave)
        if caminho.exists():
            raise FileExistsError(f"A chave ja existe e nao sera substituida: {caminho}")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        chave = Fernet.generate_key()
        if proteger and dpapi.disponivel():
            conteudo = CABECALHO_DPAPI + dpapi.proteger(chave, _ENTROPIA)
        else:
            if proteger:
                log.warning("DPAPI indisponivel: chave nova gravada sem protecao do sistema")
            conteudo = chave
        tmp = caminho.with_name(caminho.name + ".tmp")
        tmp.write_bytes(conteudo)
        os.replace(tmp, caminho)
        return cls(chave)

    @classmethod
    def abrir_ou_criar(cls, caminho_chave: os.PathLike, proteger: bool = True) -> "Cofre":
        caminho = Path(caminho_chave)
        return cls.abrir(caminho) if caminho.exists() else cls.criar(caminho, proteger)

    # -- API simples -------------------------------------------------------
    def cifrar(self, dados: Union[bytes, str]) -> bytes:
        if isinstance(dados, str):
            dados = dados.encode("utf-8")
        return self._fernet.encrypt(dados)

    def decifrar(self, token: bytes) -> bytes:
        try:
            return self._fernet.decrypt(token)
        except InvalidToken as e:
            raise ErroDecifrar("token invalido (chave diferente ou dado corrompido)") from e

    def decifrar_texto(self, token: bytes) -> str:
        return self.decifrar(token).decode("utf-8")

    def cifrar_json(self, dados: Any) -> bytes:
        return self.cifrar(json.dumps(dados, ensure_ascii=False))

    def decifrar_json(self, token: bytes) -> Any:
        return json.loads(self.decifrar_texto(token))

    # -- arquivos (mesmo formato do security.py do Garga) -----------------
    def salvar_arquivo(self, caminho: os.PathLike, dados: Any) -> bool:
        """JSON -> Fernet, escrita atomica. True em caso de sucesso."""
        try:
            token = self.cifrar_json(dados)
            with _lock:
                tmp = str(caminho) + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(token)
                os.replace(tmp, caminho)
            return True
        except Exception:
            log.exception("Falha ao salvar %s", caminho)
            return False

    def carregar_arquivo(self, caminho: os.PathLike, padrao: Any = None,
                         aceitar_legado_claro: bool = True,
                         copiar_se_corrompido: bool = True) -> Any:
        """Le e decifra. Nao-cifrado legivel como JSON e aceito (migracao), sem sobrescrever.

        Em falha devolve copia de ``padrao`` e preserva o arquivo em ``.corrompido.bak``
        (somente se ainda nao existir uma copia, para nao perder a primeira).
        """
        padrao = {} if padrao is None else padrao
        if not os.path.exists(caminho):
            return copy.deepcopy(padrao)
        try:
            with _lock:
                bruto = Path(caminho).read_bytes()
            try:
                return self.decifrar_json(bruto)
            except ErroDecifrar:
                if aceitar_legado_claro:
                    try:
                        dados = json.loads(bruto.decode("utf-8"))
                        log.warning("%s estava sem cifra (legado); lido sem alterar o arquivo", caminho)
                        return dados
                    except ValueError:
                        pass
                if copiar_se_corrompido:
                    bak = str(caminho) + ".corrompido.bak"
                    if not os.path.exists(bak):
                        shutil.copy2(caminho, bak)
                    log.error("Arquivo ilegivel (chave diferente ou corrompido). Copia em %s", bak)
                else:
                    log.error("Arquivo ilegivel (chave diferente ou corrompido): %s", caminho)
        except Exception:
            log.exception("Falha ao carregar %s", caminho)
        return copy.deepcopy(padrao)
