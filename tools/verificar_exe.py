"""Confere que o ToxiCleaner NÃO contém segredos, perfis de navegador, logs nem dados do usuário.

Uso: python tools/verificar_exe.py dist\\ToxiCleaner            (pasta onedir: exe + _internal)
     python tools/verificar_exe.py dist\\ToxiCleaner.exe        (arquivo único onefile)
Lê o sumário (TOC) do arquivo PyInstaller e, na pasta, a lista de arquivos, sem executar o programa.
Sai com código 1 se achar algo proibido (ou um JWT que não dá para ler), 2 se não conseguir ler alguma parte do
pacote: o que não foi lido nunca conta como limpo. Também confere que o essencial existe.
"""
import base64
import json
import marshal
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
# Padrões de CONTEÚDO (alta especificidade, para não acusar código de bibliotecas).
PADROES_CONTEUDO = [
    ("chave de API Google (AIza...)", re.compile(rb"AIza[0-9A-Za-z_-]{35}")),
    ("segredo de cliente OAuth Google (GOCSPX-)", re.compile(rb"GOCSPX-[0-9A-Za-z_-]{20,}")),
    ("chave secreta Supabase (sb_secret_)", re.compile(rb"sb_secret_[0-9A-Za-z_-]{16,}")),
    ("chave privada PEM com corpo", re.compile(rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----(?:\\[rn]|\s)*[A-Za-z0-9+/]{40,}")),
    ("código pessoal da equipe (tg_…)", re.compile(rb"\btg_[0-9a-f]{40}\b")),
    ("string de pareamento (TG1.…)", re.compile(rb"\bTG1\.[A-Za-z0-9_-]{40,}")),
    ("JWT", re.compile(rb"eyJ[A-Za-z0-9_-]{10,}\.(eyJ[A-Za-z0-9_-]{10,})\.[A-Za-z0-9_-]{10,}")),
    ("FIREBASE_SECRET/SERVICE_ROLE atribuído", re.compile(rb"(?i)(firebase_secret|service_role_key|supabase_service_role)[\"']?\s*[:=]\s*[\"'][^\"']{8,}")),
]
EXTENSOES_TEXTO = (".json", ".txt", ".py", ".env", ".cfg", ".ini", ".toml", ".yaml", ".yml", ".csv", ".md", ".html", ".js")


def _jwt_de_servico(bruto):
    """JWT do Supabase com role service_role (anon/authenticated são públicos por desenho). None: não deu para ler."""
    try:
        corpo = bruto.split(b".")[1]
        dados = json.loads(base64.urlsafe_b64decode(corpo + b"=" * (-len(corpo) % 4)))
        return dados.get("role") == "service_role"
    except Exception:
        return None


def varrer_conteudo(nome, dados):
    """Devolve descrições (sem o valor) dos segredos achados em `dados` (bytes)."""
    achados = []
    for rotulo, padrao in PADROES_CONTEUDO:
        for m in padrao.finditer(dados):
            tipo = rotulo
            if rotulo == "JWT":
                servico = _jwt_de_servico(m.group(0))
                if servico is False:
                    continue
                tipo = "JWT service_role" if servico else "JWT que não consegui ler"
            achados.append(f"{nome}: {tipo}")
            break
    return achados


def conteudos_do_exe(caminho_exe):
    """(nome, bytes) dos módulos do PYZ (constantes serializadas) para varredura. Módulo ilegível ou pacote sem PYZ
    levanta erro no fim: a varredura não pode dar OK sem ter lido tudo."""
    from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
    leitor = CArchiveReader(caminho_exe)
    lidos, ilegiveis = 0, []
    for nome in list(leitor.toc.keys()):
        if str(nome).endswith(".pyz"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pyz") as f:
                f.write(leitor.extract(nome))
                tmp = f.name
            try:
                z = ZlibArchiveReader(tmp)
                for modulo in z.toc.keys():
                    try:
                        dados = marshal.dumps(z.extract(modulo))
                    except Exception:
                        ilegiveis.append(str(modulo))
                        continue
                    lidos += 1
                    yield str(modulo), dados
            finally:
                os.unlink(tmp)
    if ilegiveis:
        raise RuntimeError(f"{len(ilegiveis)} módulo(s) sem leitura: {', '.join(ilegiveis[:10])}")
    if not lidos:
        raise RuntimeError("nenhum módulo Python lido no pacote")


def _falhar(erro):
    raise erro


def conteudos_da_pasta(pasta):
    for dirpath, _d, arquivos in os.walk(pasta, onerror=_falhar):
        for a in arquivos:
            caminho = os.path.join(dirpath, a)
            if a.lower().endswith(EXTENSOES_TEXTO):             # sem teto de tamanho: arquivo grande também é lido
                with open(caminho, "rb") as f:
                    yield os.path.relpath(caminho, pasta), f.read()


def _exe_de(alvo):
    """O .exe do pacote: o próprio alvo, ou ToxiUnico.exe / ToxiCleaner.exe dentro da pasta."""
    if not os.path.isdir(alvo):
        return alvo
    unico = os.path.join(alvo, "ToxiUnico.exe")
    return unico if os.path.isfile(unico) else os.path.join(alvo, "ToxiCleaner.exe")


def varrer_pacote(alvo):
    achados = []
    exe = _exe_de(alvo)
    fontes = [conteudos_do_exe(exe)]
    if os.path.isdir(alvo):
        fontes.append(conteudos_da_pasta(alvo))
    for fonte in fontes:
        for nome, dados in fonte:
            achados += varrer_conteudo(nome, dados)
    return achados


ESPERADOS = ["config.json", "versao.json", "gc_logo.png", "gc_logo_64.png", "app_icone_gc.ico", "grade_20.png", "modulos.toxi.visoes",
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
        exe = _exe_de(alvo)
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
    try:
        achados += varrer_pacote(sys.argv[1])
    except Exception as e:
        print(f"ERRO: varredura de conteúdo falhou: {e}")
        return 2
    if achados:
        print("PROIBIDO no pacote:")
        for a in sorted(set(achados)):
            print("  -", a)
        return 1
    print("OK: nenhum segredo, perfil, log ou dado de usuário no pacote.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
