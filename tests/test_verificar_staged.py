"""O portão roda num repositório git temporário com cópias das ferramentas; valores são sintéticos."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "tools").mkdir()
    for nome in ("verificar_staged.py", "verificar_exe.py"):
        shutil.copy(TOOLS / nome, tmp_path / "tools" / nome)

    def git(*a):
        return subprocess.run(["git", *a], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")

    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")

    def commitavel(arquivos, env=None):
        for caminho, conteudo in arquivos.items():
            alvo = tmp_path / caminho
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
            git("add", "-f", caminho)
        import os
        r = subprocess.run([sys.executable, "-I", str(tmp_path / "tools" / "verificar_staged.py")], cwd=tmp_path,
                           capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
        return r.returncode, r.stdout

    return commitavel


def test_codigo_limpo_passa(repo):
    codigo, _ = repo({"app/x.py": "def f():\n    return 1\n"})
    assert codigo == 0


@pytest.mark.parametrize("nome", [".env", "credenciais.py", "x/credentials.json", "k.key", "docs/amostras/a.html",
                                  "cofre/backup/.env.dpapi", "a.claro.bak", "browser_profile/Cookies", "segredos.dat"])
def test_arquivos_proibidos_bloqueiam(repo, nome):
    codigo, saida = repo({nome: "qualquer"})
    assert codigo == 1 and "BLOQUEADO" in saida


def test_segredo_no_conteudo_bloqueia_sem_vazar_valor(repo):
    valor = "AIza" + "B" * 35
    codigo, saida = repo({"app/y.py": f'X = "{valor}"\n'})
    assert codigo == 1 and valor not in saida


def test_atribuicao_literal_de_segredo_bloqueia_e_placeholder_passa(repo):
    codigo, saida = repo({"app/z.py": 'senha = "valor-real-1234567"\n'})  # aegis:ok (valor sintético)
    assert codigo == 1 and "valor-real" not in saida
    codigo, _ = repo({"app/w.py": 'senha = "<sua-senha>"\n'})
    assert codigo == 1  # o z.py segue em stage
    codigo, _ = repo({"app/z.py": 'senha = "<sua-senha>"\n'})
    assert codigo == 0


def test_env_example_so_com_placeholder(repo):
    codigo, saida = repo({".env.example": "SUPABASE_KEY=abcdef1234567890abcdef\n"})
    assert codigo == 1 and "abcdef123456" not in saida
    codigo, _ = repo({".env.example": "SUPABASE_KEY=\nGEMINI_API_KEY=<sua-chave>\n"})
    assert codigo == 0


def test_arquivo_novo_de_dados_exige_aprovacao(repo):
    codigo, saida = repo({"dados/tabela.csv": "a,b\n1,2\n"})
    assert codigo == 1 and "APROVADO" in saida
    codigo, _ = repo({"dados/tabela.csv": "a,b\n1,2\n"}, env={"AEGIS_APROVADO": "1"})
    assert codigo == 0


def test_marca_aegis_ok_libera_linha_sintetica_mas_nao_arquivo_proibido(repo):
    sintetico = "AIza" + "C" * 35
    codigo, _ = repo({"tests/t.py": f'X = "{sintetico}"  # aegis:ok\n'})
    assert codigo == 0
    codigo, _ = repo({".env": "A=1  # aegis:ok\n"})
    assert codigo == 1


def test_avisa_sobre_ambiente_e_rede_sem_bloquear(repo):
    codigo, saida = repo({"app/net.py": 'import os, requests\nURL = os.getenv("NOVA_VARIAVEL")\nrequests.get(URL)\n'})
    assert codigo == 0 and "NOVA_VARIAVEL" in saida and "chamada de rede" in saida
