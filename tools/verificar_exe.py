"""Confere que o ToxiCleaner NÃO contém segredos, perfis de navegador, logs nem dados do usuário.

Uso: python tools/verificar_exe.py dist\\ToxiCleaner            (pasta onedir: exe + _internal)
     python tools/verificar_exe.py dist\\ToxiCleaner.exe        (arquivo único onefile)
Lê o sumário (TOC) do arquivo PyInstaller e, na pasta, a lista de arquivos, sem executar o programa.
Sai com código 1 se achar algo proibido, 2 se não conseguir ler. Também confere que o essencial existe.
"""
import os
import re
import sys
import tempfile

PROIBIDOS = [
    r"(^|[\\/])credenciais(\.py|\.pyc|\.pyz)?$",
    r"(^|[\\/])\.env($|\.)",
    r"(^|[\\/])preferencias_user\.json$",
    r"browser_profile",
    r"PerfilGarga",
    r"GargaIntelData",
    r"(^|[\\/])(logs|resumos)[\\/]",
    r"processed_reports\.csv$",
    r"credentials?[^\\/]*\.json$",
    r"\.key$",
    r"service_account[^\\/]*\.json$",   # chave de conta de serviço (os módulos google.oauth2.service_account são só código)
    r"google-oauth-client",
]
ESPERADOS = ["config.json", "versao.json", "gc_logo.png", "grade_20.png", "modulos.toxi.visoes",
             "modulos.garga", "toxigarga_core", "app.shell"]


def nomes_do_exe(caminho_exe):
    """Entradas do arquivo PyInstaller (CArchive) e dos módulos dentro do PYZ."""
    from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
    leitor = CArchiveReader(caminho_exe)
    nomes = [str(n) for n in leitor.toc.keys()]
    for nome in list(leitor.toc.keys()):
        if str(nome).endswith(".pyz"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pyz") as f:
                f.write(leitor.extract(nome))
                tmp = f.name
            try:
                nomes += [str(n) for n in ZlibArchiveReader(tmp).toc.keys()]
            finally:
                os.unlink(tmp)
    return nomes


def listar(alvo):
    if os.path.isdir(alvo):
        exe = os.path.join(alvo, "ToxiCleaner.exe")
        nomes = nomes_do_exe(exe)
        for pasta, _dirs, arquivos in os.walk(alvo):
            for a in arquivos:
                nomes.append(os.path.relpath(os.path.join(pasta, a), alvo))
        return nomes
    return nomes_do_exe(alvo)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        nomes = listar(sys.argv[1])
    except Exception as e:
        print(f"ERRO: não foi possível ler {sys.argv[1]}: {e}")
        return 2
    achados = [n for n in nomes for p in PROIBIDOS if re.search(p, n, re.IGNORECASE)]
    print(f"{len(nomes)} entradas no pacote.")
    faltando = [e for e in ESPERADOS if not any(e in n for n in nomes)]
    for f in faltando:
        print(f"AVISO: não encontrei '{f}' no pacote")
    if achados:
        print("PROIBIDO no pacote:")
        for a in sorted(set(achados)):
            print("  -", a)
        return 1
    print("OK: nenhum segredo, perfil, log ou dado de usuário no pacote.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
