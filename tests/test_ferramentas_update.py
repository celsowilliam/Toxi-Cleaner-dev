import importlib.util
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from toxigarga_core.updater import Manifesto, verificar_manifesto

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _carregar(nome):
    spec = importlib.util.spec_from_file_location(nome, TOOLS / f"{nome}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_gerar_e_assinar_geram_manifesto_verificavel(tmp_path, capsys):
    g, a = _carregar("gerar_chaves_update"), _carregar("assinar_manifesto")
    priv = tmp_path / "chaves" / "update.key"
    assert g.main(["x", str(priv)]) == 0
    saida = capsys.readouterr().out
    pub = [l for l in saida.splitlines() if l.startswith("CHAVE_PUBLICA")][0].split("= ")[1]
    assert priv.read_text() not in saida
    assert g.main(["x", str(priv)]) == 1  # não sobrescreve
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"conteudo" * 100)
    corpo = a.assinar(priv, exe, "2.1", "app.exe", ["nota"])
    verificar_manifesto(Manifesto.de_dict(corpo), Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub)))


def test_recusa_chave_na_onedrive(tmp_path):
    g = _carregar("gerar_chaves_update")
    assert g.main(["x", str(tmp_path / "OneDrive" / "k.key")]) == 1
