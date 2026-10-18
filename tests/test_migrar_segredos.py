import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("migrar_segredos", Path(__file__).resolve().parent.parent / "tools" / "migrar_segredos.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)


def test_dry_run_nao_vaza_valores_nem_altera(tmp_path, capsys):
    dados, raiz = tmp_path / "dados", tmp_path / "raiz"
    dados.mkdir(); raiz.mkdir()
    (dados / ".env").write_text("# c\nGEMINI_API_KEY=VALOR-SECRETO-1\nexport SUPABASE_KEY='VALOR-SECRETO-2'\n")
    (raiz / "credenciais.py").write_text('FIREBASE_SECRET = "VALOR-SECRETO-3"\n')
    antes = {p: p.read_bytes() for p in (dados / ".env", raiz / "credenciais.py")}
    assert ms.main(["--dry-run", "--dados", str(dados), "--raiz", str(raiz)]) == 0
    saida = capsys.readouterr().out
    assert "VALOR-SECRETO" not in saida
    for nome in ("GEMINI_API_KEY", "SUPABASE_KEY", "FIREBASE_SECRET"):
        assert nome in saida
    assert all(p.read_bytes() == v for p, v in antes.items())


def test_sem_dry_run_recusa(capsys):
    assert ms.main([]) == 2
