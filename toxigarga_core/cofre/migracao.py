"""Migração da chave mestra do Garga (texto puro -> DPAPI), sem trocar a chave.

Fluxo seguro, em memória, sem imprimir valores:
  1. ``estado_chave`` só informa se está em claro, protegida, ausente ou inválida;
  2. ``preparar_protecao`` grava um BACKUP protegido por DPAPI ao lado (a chave original fica);
  3. ``aplicar_protecao`` (só com ``confirmar=True``) troca o arquivo pela versão protegida e
     valida lendo de volta; se a validação falhar, restaura o original.
"""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet

from . import dpapi
from .cifra import _ENTROPIA, CABECALHO_DPAPI, Cofre

SUFIXO_BACKUP = ".dpapi.bak"
AUSENTE, EM_CLARO, PROTEGIDA, INVALIDA = "ausente", "em_claro", "protegida", "invalida"


class ErroMigracao(Exception):
    pass


def estado_chave(caminho) -> str:
    caminho = Path(caminho)
    if not caminho.exists():
        return AUSENTE
    bruto = caminho.read_bytes().strip()
    if bruto.startswith(CABECALHO_DPAPI):
        return PROTEGIDA
    try:
        Fernet(bruto)
    except Exception:
        return INVALIDA
    return EM_CLARO


def _escrever_atomico(destino: Path, conteudo: bytes) -> None:
    tmp = destino.with_name(destino.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(conteudo)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, destino)


def preparar_protecao(caminho) -> Path:
    """Cria o backup protegido (DPAPI) da chave em claro e confere que decifra igual."""
    caminho = Path(caminho)
    if estado_chave(caminho) != EM_CLARO:
        raise ErroMigracao("a chave não está em texto puro; nada a preparar")
    if not dpapi.disponivel():
        raise ErroMigracao("DPAPI indisponível neste sistema")
    chave = caminho.read_bytes().strip()
    backup = caminho.with_name(caminho.name + SUFIXO_BACKUP)
    _escrever_atomico(backup, CABECALHO_DPAPI + dpapi.proteger(chave, _ENTROPIA))
    if Cofre.abrir(backup)._fernet.decrypt(Cofre(chave).cifrar("t")) != b"t":
        raise ErroMigracao("validação do backup falhou")
    return backup


def aplicar_protecao(caminho, confirmar: bool = False) -> str:
    """Troca a chave em claro pela protegida. Exige backup válido e ``confirmar=True``."""
    caminho = Path(caminho)
    if not confirmar:
        raise ErroMigracao("confirmação explícita necessária")
    if estado_chave(caminho) != EM_CLARO:
        raise ErroMigracao("a chave não está em texto puro")
    backup = caminho.with_name(caminho.name + SUFIXO_BACKUP)
    if not backup.exists():
        raise ErroMigracao("rode preparar_protecao antes (backup ausente)")
    claro = caminho.read_bytes()
    chave = claro.strip()
    _escrever_atomico(caminho, CABECALHO_DPAPI + dpapi.proteger(chave, _ENTROPIA))
    try:
        if Cofre.abrir(caminho).decifrar(Cofre(chave).cifrar("t")) != b"t":
            raise ErroMigracao("validação falhou")
    except Exception:
        _escrever_atomico(caminho, claro)  # restaura o original
        raise ErroMigracao("validação da leitura de volta falhou; original restaurado") from None
    return PROTEGIDA


def arquivo_em_claro(caminho) -> bool:
    """True se o arquivo existe e é JSON legível sem chave (Fernet começa com ``gAAAA``)."""
    import json
    caminho = Path(caminho)
    if not caminho.exists():
        return False
    bruto = caminho.read_bytes()
    if bruto.startswith(b"gAAAA"):
        return False
    try:
        json.loads(bruto.decode("utf-8-sig"))
        return True
    except ValueError:
        return False


def cifrar_arquivo_json(caminho, cofre: Cofre, sufixo_backup: str = ".claro.bak") -> bool:
    """JSON em claro -> Fernet, sem perder dados.

    Cria backup em claro ao lado (``.claro.bak``; é segredo-equivalente: apague só com OK do dono),
    grava cifrado de forma atômica, lê de volta e compara. Falha => original intacto.
    Devolve False se o arquivo já estava cifrado ou não existe.
    """
    import json
    caminho = Path(caminho)
    if not arquivo_em_claro(caminho):
        return False
    original = caminho.read_bytes()
    dados = json.loads(original.decode("utf-8-sig"))
    backup = caminho.with_name(caminho.name + sufixo_backup)
    if not backup.exists():
        _escrever_atomico(backup, original)
    if not cofre.salvar_arquivo(caminho, dados):
        _escrever_atomico(caminho, original)
        raise ErroMigracao("falha ao gravar cifrado; original mantido")
    if cofre.carregar_arquivo(caminho, aceitar_legado_claro=False, copiar_se_corrompido=False) != dados:
        _escrever_atomico(caminho, original)
        raise ErroMigracao("leitura de volta divergiu; original restaurado")
    return True
