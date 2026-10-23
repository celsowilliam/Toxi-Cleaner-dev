"""Gera o manifesto assinado de uma versão. Executar na máquina do dono (chave privada offline).

Uso: python tools/assinar_manifesto.py CHAVE_PRIVADA ARTEFATO VERSAO URL_DO_ARTEFATO SAIDA.json ["nota 1" ...]

Calcula SHA-256 e tamanho do ARTEFATO (.exe) e assina (Ed25519) o manifesto canônico. Publique
o SAIDA.json e o artefato juntos (ex.: GitHub Releases). Nunca imprime a chave.
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from toxigarga_core.updater import Manifesto  # noqa: E402


def assinar(chave_privada: Path, artefato: Path, versao: str, url: str, notas):
    dados = artefato.read_bytes()
    manifesto = Manifesto.de_dict({"versao": versao, "url": url, "sha256": hashlib.sha256(dados).hexdigest(),
                                   "tamanho": len(dados), "notas": list(notas)})
    privada = Ed25519PrivateKey.from_private_bytes(base64.b64decode(chave_privada.read_bytes().strip()))
    corpo = json.loads(manifesto.dados_assinados())
    corpo["assinatura"] = base64.b64encode(privada.sign(manifesto.dados_assinados())).decode()
    return corpo


def main(argv):
    if len(argv) < 6:
        print(__doc__)
        return 2
    corpo = assinar(Path(argv[1]), Path(argv[2]), argv[3], argv[4], argv[6:])
    Path(argv[5]).write_text(json.dumps(corpo, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Manifesto assinado gravado em", argv[5])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
