import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("migrar_segredos", Path(__file__).resolve().parent.parent / "tools" / "migrar_segredos.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)


def test_dry_run_nao_vaza_valores_nem_altera(tmp_path, capsys):
    dados, raiz = tmp_path / "dados", tmp_path / "raiz"
    dados.mkdir(); raiz.mkdir()
    (dados / ".env").write_text("# c\nGEMINI_API_KEY=VALOR-SECRETO-1\nexport SUPABASE_KEY='VALOR-SECRETO-2'\n")
    (raiz / "credenciais.py").write_text('FIREBASE_SECRET = "VALOR-SECRETO-3"\n')  # aegis:ok (valor sintético)
    antes = {p: p.read_bytes() for p in (dados / ".env", raiz / "credenciais.py")}
    assert ms.main(["--dry-run", "--dados", str(dados), "--raiz", str(raiz)]) == 0
    saida = capsys.readouterr().out
    assert "VALOR-SECRETO" not in saida
    for nome in ("GEMINI_API_KEY", "SUPABASE_KEY", "FIREBASE_SECRET"):
        assert nome in saida
    assert all(p.read_bytes() == v for p, v in antes.items())


def test_sem_modo_recusa(capsys):
    assert ms.main([]) == 2
    assert ms.main(["--dry-run", "--aplicar"]) == 2


def test_aplicar_grava_valida_e_nao_toca_originais(tmp_path, capsys, monkeypatch):
    from toxigarga_core.cofre.segredos import CofreSegredos
    dados, raiz = tmp_path / "dados", tmp_path / "raiz"
    dados.mkdir()
    raiz.mkdir()
    (dados / ".env").write_text("GEMINI_API_KEY=VALOR-A" + chr(10) + "SUPABASE_KEY='VALOR-B'" + chr(10))
    (dados / "credentials.json").write_text('{"k": "VALOR-C"}')
    (raiz / "credenciais.py").write_text('FIREBASE_SECRET = "VALOR-D"' + chr(10) + "N = 3" + chr(10))  # aegis:ok (valor sintético)
    antes = {p: p.read_bytes() for p in (dados / ".env", dados / "credentials.json", raiz / "credenciais.py")}
    cofre = CofreSegredos(tmp_path / "c" / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])
    monkeypatch.setattr(ms.dpapi, "proteger", lambda d, e=None: d[::-1])
    res = ms.aplicar(dados, raiz, cofre, tmp_path / "bak")
    assert res and all(ok for _, ok in res)
    assert cofre.listar() == ["ARQUIVO.credentials.json", "FIREBASE_SECRET", "GEMINI_API_KEY", "SUPABASE_KEY"]
    assert cofre.ler("SUPABASE_KEY") == "VALOR-B" and cofre.ler("FIREBASE_SECRET") == "VALOR-D"
    assert sorted(p.name for p in (tmp_path / "bak").iterdir()) == [
        ".env.dpapi", "credenciais.py.dpapi", "credentials.json.dpapi"]
    assert all(p.read_bytes() == v for p, v in antes.items())
    assert "VALOR-" not in capsys.readouterr().out
