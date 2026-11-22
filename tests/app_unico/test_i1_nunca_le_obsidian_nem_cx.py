"""I1: o app não lê o vault do Obsidian, `Senhas.md` nem nada do CX. Teste ESTÁTICO sobre o código de app_unico/ (núcleo e todas as
seções) e do front (web/app-unico/src).

Vale para o que o código FAZ: literais de texto (caminhos, URLs, nomes de arquivo), imports e nomes. Docstrings e comentários podem
dizer "não lê o vault" sem reprovar. Se uma seção precisar mesmo de um endereço do CX (ex.: o passo 8 do Toxi grava no CX), a exceção
é decisão do Cyber e entra em PERMITIDOS abaixo, visível no diff: nunca por acidente.
"""
import ast
import os
import re

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASTA_APP = os.path.join(RAIZ, "app_unico")
PASTA_FRONT = os.path.join(RAIZ, "web", "app-unico", "src")

# Cada item: (o que é, padrão). Minúsculas: a busca ignora maiúsculas.
PROIBIDOS = (
    ("vault do Obsidian", re.compile(r"obsidian|\.obsidian|\bvault\b")),
    ("Senhas.md", re.compile(r"senhas\s*\.\s*md")),
    ("domínio ou pasta do CX", re.compile(r"cx\.gamersclub|cx-replaygc|\bcx[-_ ]?(?:chat|conversa|gamersclub)\b|[\\/]cx[\\/]")),
)
# Exceções decididas pelo Cyber: {arquivo relativo à raiz: {rótulo do PROIBIDOS}}. Vazio por padrão.
PERMITIDOS = {}


def _docstrings_ids(arvore):
    ids = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and no.body:
            primeiro = no.body[0]
            if isinstance(primeiro, ast.Expr) and isinstance(getattr(primeiro, "value", None), ast.Constant) \
                    and isinstance(primeiro.value.value, str):
                ids.add(id(primeiro.value))
    return ids


def textos_executaveis_py(codigo: str):
    """Literais, imports e nomes do código Python, SEM docstrings e sem comentários."""
    arvore = ast.parse(codigo)
    docs = _docstrings_ids(arvore)
    saida = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docs:
            saida.append(no.value)
        elif isinstance(no, ast.Import):
            saida += [a.name for a in no.names]
        elif isinstance(no, ast.ImportFrom):
            saida += [no.module or ""] + [a.name for a in no.names]
        elif isinstance(no, ast.Name):
            saida.append(no.id)
        elif isinstance(no, ast.Attribute):
            saida.append(no.attr)
        elif isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            saida.append(no.name)
    return saida


def texto_executavel_front(codigo: str) -> str:
    sem_bloco = re.sub(r"/\*.*?\*/", " ", codigo, flags=re.S)
    return "\n".join(re.sub(r"(?<![:\"'])//.*$", " ", linha) for linha in sem_bloco.splitlines())


def achados(textos, rel=""):
    liberados = PERMITIDOS.get(rel, set())
    saida = []
    for t in textos if isinstance(textos, list) else [textos]:
        baixo = str(t).lower()
        for rotulo, padrao in PROIBIDOS:
            if rotulo not in liberados and padrao.search(baixo):
                saida.append((rotulo, baixo[:40]))
    return saida


def _arquivos_py():
    for dirpath, dirnames, nomes in os.walk(PASTA_APP):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "estatico")]
        for n in nomes:
            if n.endswith(".py"):
                yield os.path.join(dirpath, n)


def _arquivos_front():
    for dirpath, dirnames, nomes in os.walk(PASTA_FRONT):
        dirnames[:] = [d for d in dirnames if d != "node_modules"]
        for n in nomes:
            if n.endswith((".ts", ".tsx", ".js", ".jsx")):
                yield os.path.join(dirpath, n)


def _rel(p):
    return os.path.relpath(p, RAIZ).replace(os.sep, "/")


def test_ha_codigo_para_varrer():
    assert len(list(_arquivos_py())) >= 20 and len(list(_arquivos_front())) >= 5


@pytest.mark.parametrize("caminho", sorted(_arquivos_py()), ids=_rel)
def test_i1_codigo_python_nao_referencia_vault_senhas_nem_cx(caminho):
    with open(caminho, encoding="utf-8") as f:
        codigo = f.read()
    assert achados(textos_executaveis_py(codigo), _rel(caminho)) == []


@pytest.mark.parametrize("caminho", sorted(_arquivos_front()), ids=_rel)
def test_i1_front_nao_referencia_vault_senhas_nem_cx(caminho):
    with open(caminho, encoding="utf-8") as f:
        codigo = f.read()
    assert achados(texto_executavel_front(codigo), _rel(caminho)) == []


def test_i1_o_build_servido_tambem_nao_referencia(tmp_path):
    estatico = os.path.join(PASTA_APP, "estatico")
    if not os.path.isdir(estatico):
        pytest.skip("sem build")
    ruins = []
    for dirpath, _, nomes in os.walk(estatico):
        for n in nomes:
            if n.endswith((".js", ".html", ".css")):
                with open(os.path.join(dirpath, n), encoding="utf-8", errors="replace") as f:
                    ruins += achados(f.read())
    assert ruins == []


# ---------------------------------------------------------------------------- a checagem não pode ser cega
@pytest.mark.parametrize("codigo", [
    'caminho = "C:/Users/x/Documents/Obsidian/Vault/notas.md"',
    'open(os.path.join(pasta, "Senhas.md"))',
    'URL = "https://cx.gamersclub.com.br/admin"',
    "from obsidian_api import ler",
    'p = ".obsidian/config"',
    'pasta = r"D:\\\\cx-replaygc\\\\dados"',
])
def test_i1_planta_referencia_proibida_e_o_teste_reprova(codigo):
    assert achados(textos_executaveis_py(codigo)) != []


def test_i1_docstring_e_comentario_dizendo_que_nao_le_nao_reprovam():
    codigo = '"""Não lê o vault do Obsidian nem Senhas.md nem nada do CX."""\n# nada de cx.gamersclub aqui\nx = 1\n'
    assert achados(textos_executaveis_py(codigo)) == []


def test_i1_front_planta_e_comentario():
    assert achados(texto_executavel_front('fetch("https://cx.gamersclub.com.br/x")')) != []
    assert achados(texto_executavel_front("// não lê o Obsidian\n/* Senhas.md */ const a = 1;")) == []


def test_i1_excecao_so_vale_para_o_arquivo_e_o_item_listados(monkeypatch):
    monkeypatch.setitem(PERMITIDOS, "app_unico/secoes/toxi/api.py", {"domínio ou pasta do CX"})
    codigo = 'U = "https://cx.gamersclub.com.br/x"; V = "Senhas.md"'
    achado = achados(textos_executaveis_py(codigo), "app_unico/secoes/toxi/api.py")
    assert [a[0] for a in achado] == ["Senhas.md"]                              # o CX liberado, o resto não
    assert achados(textos_executaveis_py(codigo), "app_unico/outra.py") != []


def test_i1_o_app_sobe_e_responde_sem_nenhum_caminho_do_vault_ou_do_cx(tmp_path, monkeypatch):
    """Sem vault, sem Senhas.md e sem pasta do CX no PC: a montagem e as rotas de leitura do núcleo funcionam igual."""
    from app_unico import __main__ as principal
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "semnada"))
    srv, _ = principal.montar(0 or 1, str(tmp_path / "arquivos"))
    assert srv.registro.buscar("nucleo", "estado") is not None
