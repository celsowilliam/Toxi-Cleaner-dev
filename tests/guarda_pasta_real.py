"""Nenhum teste escreve nas pastas reais deste PC (08/12: testes gravaram 8 linhas falsas no histórico real da tela Punir).

Duas camadas: o perfil do Windows dos testes é uma pasta descartável (tudo o que parte de `~` ou de %LOCALAPPDATA% cai nela),
e um gancho de auditoria recusa e anota qualquer escrita nas pastas reais, mesmo com caminho montado antes do desvio.
"""
import os
import sys
import tempfile

_CASA = os.path.expanduser("~")
_LOCAL = os.environ.get("LOCALAPPDATA") or os.path.join(_CASA, "AppData", "Local")
_TRABALHO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROIBIDAS = tuple(os.path.normcase(os.path.abspath(p)) + os.sep for p in (
    os.path.join(_CASA, "GargaIntelData"), os.path.join(_LOCAL, "ToxiGarga"), os.path.join(_TRABALHO, "planilha_toxi")))
tentativas: list = []


def _proibido(caminho) -> bool:
    if isinstance(caminho, bytes):
        caminho = os.fsdecode(caminho)
    if not isinstance(caminho, (str, os.PathLike)):
        return False
    alvo = os.fspath(caminho)
    if alvo.startswith("file:"):
        if "mode=ro" in alvo:
            return False
        alvo = alvo[5:].split("?")[0]
    return (os.path.normcase(os.path.abspath(alvo)) + os.sep).startswith(PROIBIDAS)


def _gancho(evento, args):
    if evento == "open":
        caminho, modo, flags = args
        escreve = any(c in modo for c in "wax+") if isinstance(modo, str) else bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        alvos = [caminho] if escreve else []
    elif evento in ("os.remove", "os.rmdir", "os.mkdir", "sqlite3.connect", "shutil.rmtree"):
        alvos = [args[0]]
    elif evento in ("os.rename", "shutil.move", "shutil.copyfile"):
        alvos = list(args[:2]) if evento != "shutil.copyfile" else [args[1]]
    else:
        return
    for alvo in alvos:
        if _proibido(alvo):
            tentativas.append(f"{evento} {os.path.basename(os.fspath(alvo))}")
            raise PermissionError(f"teste tentou escrever na pasta real: {evento} {os.path.basename(os.fspath(alvo))}")


def desviar() -> None:
    falsa = tempfile.mkdtemp(prefix="casa_de_teste_")
    os.environ["USERPROFILE"] = os.environ["HOME"] = falsa
    os.environ["LOCALAPPDATA"] = os.path.join(falsa, "AppData", "Local")
    os.makedirs(os.environ["LOCALAPPDATA"], exist_ok=True)


sys.addaudithook(_gancho)
