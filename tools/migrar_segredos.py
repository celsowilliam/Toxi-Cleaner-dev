r"""Migrador de segredos para o cofre local (DPAPI).

Uso:  python tools/migrar_segredos.py --dry-run  [--dados PASTA] [--raiz PASTA]
      python tools/migrar_segredos.py --aplicar  [--dados PASTA] [--raiz PASTA]

--dry-run: relata, SEM imprimir valores, o que existe e o que seria migrado (nomes, tamanhos,
           estado da chave mestra e da OneDrive). Não altera nada.
--aplicar: lê cada segredo EM MEMÓRIA e o grava no cofre (DPAPI, %LOCALAPPDATA%\GargaIntel\cofre),
           faz backup protegido por DPAPI dos arquivos de origem em <cofre>\backup, lê de volta e
           confere por SHA-256. Só reporta OK/FALHA por NOME. NUNCA apaga nem altera os originais:
           apagar é etapa separada, com confirmação do Celso.
Nomes no cofre: variáveis do .env e de credenciais.py com o próprio nome (ex.: SUPABASE_KEY);
arquivos JSON inteiros como ARQUIVO.<nome do arquivo> (ex.: ARQUIVO.credentials.json).
"""
import argparse
import ast
import hashlib
import os
import re
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from toxigarga_core.cofre import dpapi, migracao  # noqa: E402
from toxigarga_core.cofre.cifra import caminho_chave_garga  # noqa: E402
from toxigarga_core.cofre.segredos import CABECALHO, CofreSegredos, pasta_padrao  # noqa: E402

_NOME_ENV = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_ENTROPIA_BACKUP = b"toxigarga-backup-v1"


def na_onedrive(caminho: Path) -> bool:
    return "onedrive" in str(caminho).lower()


def pares_env(caminho: Path):
    pares = {}
    for linha in caminho.read_text(encoding="utf-8", errors="ignore").splitlines():
        if linha.lstrip().startswith("#"):
            continue
        m = _NOME_ENV.match(linha)
        if m:
            valor = linha.split("=", 1)[1].strip()
            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
                valor = valor[1:-1]
            pares[m.group(1)] = valor
    return pares


def pares_py(caminho: Path):
    """Atribuições literais de texto de credenciais.py (via ast, sem executar o arquivo)."""
    pares = {}
    for n in ast.parse(caminho.read_text(encoding="utf-8", errors="ignore")).body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                v = ast.literal_eval(n.value)
            except ValueError:
                continue
            if isinstance(v, str) and v:
                pares[n.targets[0].id] = v
    return pares


def nomes_env(caminho: Path):
    return list(pares_env(caminho))


def nomes_py(caminho: Path):
    arvore = ast.parse(caminho.read_text(encoding="utf-8", errors="ignore"))
    return [t.id for n in arvore.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)]


def _h(valor: str) -> str:
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def coletar(dados: Path, raiz: Path):
    """(nome_no_cofre, valor, arquivo_de_origem). Valores só em memória."""
    itens = []
    if (dados / ".env").exists():
        itens += [(k, v, dados / ".env") for k, v in pares_env(dados / ".env").items()]
    if (raiz / "credenciais.py").exists():
        itens += [(k, v, raiz / "credenciais.py") for k, v in pares_py(raiz / "credenciais.py").items()]
    for nome in ("credentials.json", "google-oauth-client.json"):
        arq = dados / nome
        if arq.exists():
            itens.append((f"ARQUIVO.{nome}", arq.read_text(encoding="utf-8"), arq))
    return itens


def aplicar(dados: Path, raiz: Path, cofre: CofreSegredos, pasta_backup: Path):
    """Grava no cofre, protege backup dos originais e valida por hash. Devolve [(nome, ok)]."""
    itens = coletar(dados, raiz)
    pasta_backup.mkdir(parents=True, exist_ok=True)
    for origem in sorted({o for _, _, o in itens}):
        destino = pasta_backup / (origem.name + ".dpapi")
        if not destino.exists():  # preserva o primeiro backup
            destino.write_bytes(CABECALHO + dpapi.proteger(origem.read_bytes(), _ENTROPIA_BACKUP))
    resultado = []
    for nome, valor, _ in itens:
        cofre.guardar(nome, valor)
        resultado.append((nome, _h(cofre.ler(nome) or "") == _h(valor)))
    return resultado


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
    ap.add_argument("--dry-run", action="store_true", help="só relata, não altera nada")
    ap.add_argument("--aplicar", action="store_true", help="grava no cofre e valida; não apaga originais")
    ap.add_argument("--dados", default=str(Path.home() / "GargaIntelData"))
    ap.add_argument("--raiz", default=str(RAIZ_PROJETO), help="pasta do ToxiBot (onde fica credenciais.py)")
    args = ap.parse_args(argv)
    if args.dry_run == args.aplicar:
        print("Informe exatamente um: --dry-run ou --aplicar.")
        return 2
    dados, raiz = Path(args.dados), Path(args.raiz)
    if args.aplicar:
        if not dpapi.disponivel():
            print("DPAPI indisponível: o cofre só funciona no Windows.")
            return 1
        cofre = CofreSegredos()
        resultado = aplicar(dados, raiz, cofre, pasta_padrao() / "backup")
        for nome, ok in resultado:
            print(f"  [{'OK' if ok else 'FALHA'}] {nome}")
        print(f"Cofre: {cofre.caminho}")
        print(f"Backup protegido: {pasta_padrao() / 'backup'}")
        print("Originais NÃO foram alterados nem apagados.")
        return 0 if resultado and all(ok for _, ok in resultado) else 1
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
