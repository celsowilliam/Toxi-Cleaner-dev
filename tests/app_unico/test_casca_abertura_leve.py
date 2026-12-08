"""Abrir o app não pode carregar o app antigo inteiro (era 1 s a mais antes de a janela aparecer)."""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_montar_nao_importa_flet_selenium_nem_ia(tmp_path):
    codigo = ("import sys; from app_unico import __main__ as m; m.montar(8799); "
              "print(sorted(x for x in ('flet', 'selenium', 'google.genai') if x in sys.modules))")
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", codigo], cwd=RAIZ, capture_output=True, text=True,
                       env={**os.environ, "LOCALAPPDATA": str(tmp_path)}, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.strip().splitlines()[-1] == "[]"
