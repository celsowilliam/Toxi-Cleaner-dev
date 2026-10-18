"""Gera o par Ed25519 do canal de atualização. Executar UMA vez, pelo dono do projeto.

Uso: python tools/gerar_chaves_update.py CAMINHO_DA_CHAVE_PRIVADA

A chave PRIVADA é gravada só em CAMINHO (recusa pasta da OneDrive ou do repositório) e nunca é
impressa. Imprime a chave PÚBLICA (hex) para colar em toxigarga_core/updater/chave_publica.py.
Guarde a privada offline (pen drive/cofre de senhas); perdê-la exige novo par e novo .exe.
"""
import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

RAIZ = Path(__file__).resolve().parent.parent


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    destino = Path(argv[1]).resolve()
    if "onedrive" in str(destino).lower() or RAIZ in destino.parents:
        print("Recusado: guarde a chave privada FORA da OneDrive e do repositório.")
        return 1
    if destino.exists():
        print("Recusado: o arquivo já existe (não sobrescrevo chave).")
        return 1
    privada = Ed25519PrivateKey.generate()
    destino.parent.mkdir(parents=True, exist_ok=True)
    bruto = privada.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                  serialization.NoEncryption())
    fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(base64.b64encode(bruto))
    publica = privada.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    print("Chave privada gravada em:", destino)
    print("CHAVE_PUBLICA =", publica.hex())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
