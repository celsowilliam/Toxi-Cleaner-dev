"""Confere que o ToxiCleaner.exe NÃO contém segredos, perfis de navegador, logs nem dados do usuário.

Uso: python tools/verificar_exe.py dist\\ToxiCleaner.exe
Lê o sumário (TOC) do arquivo PyInstaller sem executar o programa. Sai com código 1 se achar algo
proibido, 2 se não conseguir ler o arquivo. Também confere que o essencial está presente.
"""
import re
import sys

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


def listar(caminho):
    from PyInstaller.archive.readers import CArchiveReader
    leitor = CArchiveReader(caminho)
    return [str(nome) for nome in leitor.toc.keys()]


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        nomes = listar(sys.argv[1])
    except Exception as e:
        print(f"ERRO: não foi possível ler {sys.argv[1]}: {e}")
        return 2
    # Os módulos .py ficam dentro do PYZ; inclui os nomes de módulo do PYZ no mesmo critério.
    try:
        from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
        leitor = CArchiveReader(sys.argv[1])
        for nome in leitor.toc.keys():
            if str(nome).endswith(".pyz") or str(nome) == "PYZ-00.pyz":
                import io
                dados = leitor.extract(nome)
                tmp = io.BytesIO(dados)
                # ZlibArchiveReader precisa de arquivo; cai em escrita temporária
                import os
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pyz") as f:
                    f.write(dados)
                    caminho_pyz = f.name
                try:
                    zr = ZlibArchiveReader(caminho_pyz)
                    nomes += [str(n) for n in zr.toc.keys()]
                finally:
                    os.unlink(caminho_pyz)
    except Exception as e:
        print(f"aviso: não foi possível listar o PYZ ({e}); conferindo só o arquivo externo")
    achados = [n for n in nomes for p in PROIBIDOS if re.search(p, n, re.IGNORECASE)]
    print(f"{len(nomes)} entradas no executável.")
    faltando = [e for e in ESPERADOS if not any(e in n for n in nomes)]
    for f in faltando:
        print(f"AVISO: não encontrei '{f}' no executável")
    if achados:
        print("PROIBIDO no executável:")
        for a in sorted(set(achados)):
            print("  -", a)
        return 1
    print("OK: nenhum segredo, perfil, log ou dado de usuário no executável.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
