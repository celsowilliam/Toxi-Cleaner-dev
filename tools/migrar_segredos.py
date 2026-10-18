"""Migrador de segredos para o cofre local (DPAPI). MODO ATUAL: somente --dry-run.

Uso:  python tools/migrar_segredos.py --dry-run [--dados PASTA] [--raiz PASTA]

Relata, SEM imprimir valores, o que existe e o que seria migrado: arquivos de segredo (existência,
tamanho), NOMES das variáveis do .env e de credenciais.py, estado da chave mestra e da OneDrive.
Não grava, não apaga e não altera nada. A aplicação e o apagamento virão em etapas separadas, com
confirmação explícita do Celso.
"""
import argparse
import ast
import os
import re
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from toxigarga_core.cofre import migracao  # noqa: E402
from toxigarga_core.cofre.cifra import caminho_chave_garga  # noqa: E402

_NOME_ENV = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


def na_onedrive(caminho: Path) -> bool:
    return "onedrive" in str(caminho).lower()


def nomes_env(caminho: Path):
    nomes = []
    for linha in caminho.read_text(encoding="utf-8", errors="ignore").splitlines():
        if linha.lstrip().startswith("#"):
            continue
        m = _NOME_ENV.match(linha)
        if m:
            nomes.append(m.group(1))
    return nomes


def nomes_py(caminho: Path):
    arvore = ast.parse(caminho.read_text(encoding="utf-8", errors="ignore"))
    return [t.id for n in arvore.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)]


def descrever(caminho: Path, nomes=None):
    if not caminho.exists():
        return f"  [ausente]   {caminho}"
    extra = f"  nomes: {', '.join(nomes)}" if nomes else ""
    aviso = "  !! NA ONEDRIVE" if na_onedrive(caminho) else ""
    return f"  [existe]    {caminho}  ({caminho.stat().st_size} bytes){aviso}{extra}"


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="obrigatório nesta versão")
    ap.add_argument("--dados", default=str(Path.home() / "GargaIntelData"))
    ap.add_argument("--raiz", default=str(RAIZ_PROJETO), help="pasta do ToxiBot (onde fica credenciais.py)")
    args = ap.parse_args(argv)
    if not args.dry_run:
        print("Esta versão só executa --dry-run (nenhuma escrita/apagamento autorizado).")
        return 2
    dados, raiz = Path(args.dados), Path(args.raiz)
    print("== Segredos a migrar para o cofre (valores NUNCA exibidos) ==")
    env = dados / ".env"
    print(descrever(env, nomes_env(env) if env.exists() else None))
    cred = raiz / "credenciais.py"
    print(descrever(cred, nomes_py(cred) if cred.exists() else None))
    for nome in ("credentials.json", "google-oauth-client.json"):
        print(descrever(dados / nome))
    print("== Chave mestra do Garga ==")
    chave = caminho_chave_garga(dados)
    print(f"  {chave}: {migracao.estado_chave(chave)}")
    print("== Sessões de navegador (mover para fora da OneDrive; ver T6) ==")
    for p in (raiz / "browser_profile", raiz / "browser_profile_drive", dados / "PerfilGarga"):
        print(descrever(p))
    print("Nada foi alterado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
