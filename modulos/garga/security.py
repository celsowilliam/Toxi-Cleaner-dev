"""Armazenamento local cifrado (Fernet).

A chave fica numa pasta separada dos dados: copiar só os arquivos cifrados
não é suficiente para lê-los.
"""
import copy
import json
import logging
import os
import shutil
import subprocess
import threading

from cryptography.fernet import Fernet, InvalidToken

log = logging.getLogger("garga.security")

_lock = threading.Lock()
_NOME_CHAVE = ".garga_master.key"


def _pasta_chave(pasta_dados):
    pasta = os.path.join(os.path.dirname(os.path.normpath(pasta_dados)), "GargaIntelKeys")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _criar_chave(caminho, pasta_dados):
    antiga = os.path.join(pasta_dados, _NOME_CHAVE)
    if os.path.exists(antiga):
        # Versões anteriores guardavam a chave junto dos dados: migra para o local novo
        shutil.move(antiga, caminho)
    else:
        with open(caminho, "wb") as f:
            f.write(Fernet.generate_key())
    if os.name == "nt":
        subprocess.run(["attrib", "+h", caminho], check=False, capture_output=True)


def obter_chave(pasta_dados):
    """Carrega a chave mestre, criando-a na primeira execução. Chamar sempre com o lock."""
    caminho = os.path.join(_pasta_chave(pasta_dados), _NOME_CHAVE)
    if not os.path.exists(caminho):
        _criar_chave(caminho, pasta_dados)
    with open(caminho, "rb") as f:
        return f.read()


def salvar_criptografado(caminho_arquivo, dados, pasta_dados):
    """Serializa `dados` em JSON, cifra e grava de forma atômica. Retorna True em caso de sucesso."""
    try:
        payload = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        with _lock:
            token = Fernet(obter_chave(pasta_dados)).encrypt(payload)
            tmp = caminho_arquivo + ".tmp"
            with open(tmp, "wb") as f:
                f.write(token)
            os.replace(tmp, caminho_arquivo)
        return True
    except Exception:
        log.exception("Falha ao salvar %s", caminho_arquivo)
        return False


def carregar_criptografado(caminho_arquivo, pasta_dados, valor_padrao=None):
    """Lê e decifra o arquivo. Em caso de falha devolve uma cópia de `valor_padrao`."""
    padrao = {} if valor_padrao is None else valor_padrao
    if not os.path.exists(caminho_arquivo):
        return copy.deepcopy(padrao)
    try:
        with _lock:
            with open(caminho_arquivo, "rb") as f:
                token = f.read()
            claro = Fernet(obter_chave(pasta_dados)).decrypt(token)
        return json.loads(claro.decode("utf-8"))
    except InvalidToken:
        # Arquivo legado salvo em claro (antes da cifra): usa o conteúdo; o próximo salvamento o cifra
        try:
            legado = json.loads(token.decode("utf-8"))
            if isinstance(legado, (dict, list)):
                log.warning("%s estava sem cifra (legado); conteúdo aproveitado", caminho_arquivo)
                return legado
        except (UnicodeDecodeError, ValueError):
            pass
        # Preserva o arquivo: sem isso, o próximo salvamento apagaria os dados
        backup = caminho_arquivo + ".corrompido.bak"
        shutil.copy2(caminho_arquivo, backup)
        log.error("Arquivo ilegível (chave diferente ou corrompido). Cópia em %s", backup)
    except Exception:
        log.exception("Falha ao carregar %s", caminho_arquivo)
    return copy.deepcopy(padrao)
