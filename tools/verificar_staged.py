"""Portão de segurança do commit: varre o que está em stage e BLOQUEIA se achar segredo.

Usado pelo hook ``tools/githooks/pre-commit`` (instalar com ``python tools/instalar_hook.py``) e à mão:
``python tools/verificar_staged.py``. Só olha linhas ADICIONADAS e nomes de arquivos do commit; nunca
imprime o valor encontrado (só arquivo, linha e tipo).

Bloqueia (sem exceção): arquivos de segredo/sessão/backup (``.env``, ``credenciais.py``, ``*.key``,
``credentials*.json``, ``*.dpapi``, ``*.claro.bak``, perfis de navegador, ``docs/amostras``...), padrões de
segredo no conteúdo (os mesmos do verificar_exe: AIza, GOCSPX, sb_secret_, JWT service_role, PEM, ``tg_…``,
``TG1.…``), valores reais em ``.env.example`` e atribuições literais a nomes como senha/token/secret.
Exige aprovação do Aegis (``AEGIS_APROVADO=1 git commit …``) para ARQUIVO NOVO de dados (.db, .dat, .csv,
.log, .bak, .pkl, .sqlite). Avisa (não bloqueia) sobre mudanças em requirements, .gitignore, variáveis de
ambiente novas e chamadas de rede novas. Linha com ``# aegis:ok`` é ignorada (use só em teste sintético).
"""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location("verificar_exe", RAIZ / "tools" / "verificar_exe.py")
_ve = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ve)

NOMES_PROIBIDOS = [re.compile(p, re.IGNORECASE) for p in _ve.PROIBIDOS] + [re.compile(p, re.IGNORECASE) for p in (
    r"\.claro\.bak$", r"\.dpapi(\.bak)?$", r"(^|[\\/])segredos\.dat$", r"(^|[\\/])docs[\\/]amostras([\\/]|$)",
    r"\.pem$", r"(^|[\\/])\.garga_master\.key", r"\.(p12|pfx|jks)$", r"(^|[\\/])\.env(\.|$)(?!example)",
    r"(^|[\\/])(cookies|login data|local state)$", r"\.ed25519$", r"update_?key",
)]
PERMITIDOS = re.compile(r"(^|[\\/])(\.env\.example|env\.example)$")
EXTENSOES_DADOS = (".db", ".sqlite", ".sqlite3", ".dat", ".csv", ".log", ".bak", ".pkl", ".pickle", ".parquet")

ATRIBUICAO = re.compile(
    r"""(?ix)\b(?:api[_-]?key|apikey|secret|client[_-]?secret|token|senha|password|passwd|private[_-]?key|codigo[_-]?equipe)
        \w*\s*[:=]\s*["']([^"'\s]{12,})["']""")
PLACEHOLDER = re.compile(r"(?i)^(<.*>|x{4,}|\*+|seu[_-].*|sua[_-].*|your[_-].*|changeme|exemplo.*|example.*|"
                         r"placeholder.*|\$\{.*\}|%.*%|\.\.\.+|todo.*|none|null|false|true)$")
LINHA_ENV = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
CHAMADA_REDE = re.compile(r"\b(requests\.(get|post|put|delete|patch)|urllib\.request\.urlopen|httpx\.|socket\.create_connection|aiohttp\.)")
USO_ENV = re.compile(r"(?:os\.getenv\s*\(|os\.environ(?:\.get\s*\(|\s*\[))\s*[\"']([A-Z0-9_]+)[\"']")


def git(*args):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, check=True)
    return r.stdout.decode("utf-8", "replace")


def arquivos_staged():
    """[(status, caminho)] do que vai no commit (A/M/R...)."""
    saida = git("diff", "--cached", "--name-status", "--no-renames", "-z")
    partes = saida.split("\0")
    return [(partes[i], partes[i + 1]) for i in range(0, len(partes) - 1, 2) if partes[i]]


def linhas_adicionadas(caminho):
    """[(numero_da_linha, texto)] adicionadas no stage para o arquivo."""
    diff = git("diff", "--cached", "-U0", "--no-color", "--no-renames", "--", caminho)
    resultado, n = [], 0
    for linha in diff.splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", linha)
        if m:
            n = int(m.group(1))
        elif linha.startswith("+") and not linha.startswith("+++"):
            resultado.append((n, linha[1:]))
            n += 1
    return resultado


def verificar(arquivos=None, ler_linhas=linhas_adicionadas, aprovado=None):
    """Devolve (bloqueios, avisos) — listas de textos SEM valores de segredo."""
    arquivos = arquivos_staged() if arquivos is None else arquivos
    aprovado = (os.environ.get("AEGIS_APROVADO") == "1") if aprovado is None else aprovado
    bloqueios, avisos = [], []
    for status, caminho in arquivos:
        if status == "D":
            continue
        base = caminho.replace("\\", "/")
        e_exemplo = bool(PERMITIDOS.search(base))
        if not e_exemplo and any(p.search(base) for p in NOMES_PROIBIDOS):
            bloqueios.append(f"{caminho}: arquivo de segredo, sessão, backup ou amostra não pode ir para o repositório")
            continue
        if status == "A" and base.lower().endswith(EXTENSOES_DADOS) and not aprovado:
            bloqueios.append(f"{caminho}: arquivo NOVO de dados exige APROVADO do Aegis (AEGIS_APROVADO=1 git commit …)")
        if base in ("requirements.txt",) or base.endswith("/requirements.txt"):
            avisos.append(f"{caminho}: dependências mudaram — peça revisão ao Aegis")
        if base == ".gitignore" or base.endswith("/.gitignore"):
            avisos.append(f"{caminho}: .gitignore mudou — peça revisão ao Aegis")
        linhas = [(n, t) for n, t in ler_linhas(caminho) if "aegis:ok" not in t]
        if not linhas:
            continue
        achados = _ve.varrer_conteudo(caminho, "\n".join(t for _, t in linhas).encode("utf-8", "replace"))
        for a in achados:
            bloqueios.append(f"{a} (segredo no conteúdo adicionado)")
        for n, t in linhas:
            m = ATRIBUICAO.search(t)
            if m and not PLACEHOLDER.match(m.group(1)):
                bloqueios.append(f"{caminho}:{n}: atribuição literal a nome de segredo (use o cofre, não o código)")
            if e_exemplo:
                m = LINHA_ENV.match(t)
                if m and m.group(2).strip("\"'") and not PLACEHOLDER.match(m.group(2).strip("\"'")):
                    bloqueios.append(f"{caminho}:{n}: {m.group(1)} tem valor em arquivo de exemplo (deixe vazio ou <placeholder>)")
            if base.endswith(".py"):
                for nome in USO_ENV.findall(t):
                    avisos.append(f"{caminho}:{n}: variável de ambiente {nome} — peça revisão ao Aegis")
                if CHAMADA_REDE.search(t) and not base.startswith("tests/"):
                    avisos.append(f"{caminho}:{n}: chamada de rede — peça revisão ao Aegis")
    return sorted(set(bloqueios)), sorted(set(avisos))


def main():
    try:
        bloqueios, avisos = verificar()
    except Exception as e:  # falha fechada: sem poder verificar, não deixa passar
        print(f"[aegis] não consegui verificar o commit ({type(e).__name__}); commit bloqueado.")
        return 1
    for a in avisos:
        print(f"[aegis] aviso: {a}")
    if bloqueios:
        print("[aegis] COMMIT BLOQUEADO:")
        for b in bloqueios:
            print(f"  - {b}")
        print("[aegis] Remova o segredo do stage (git reset HEAD <arquivo>), use o cofre DPAPI e peça review ao Aegis.")
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
