"""Liga o portão de segurança do commit neste repositório (vale para todos os worktrees).

Uso: python tools/instalar_hook.py          (liga)
     python tools/instalar_hook.py --remover

Configura ``core.hooksPath = tools/githooks``; o hook ``pre-commit`` roda ``tools/verificar_staged.py`` e
bloqueia commits com segredo. Só altera a configuração local do repositório (``.git/config``).
"""
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOOKS = "tools/githooks"


def main(argv):
    if "--remover" in argv:
        subprocess.run(["git", "config", "--local", "--unset", "core.hooksPath"], cwd=RAIZ)
        print("Portão de segurança desligado.")
        return 0
    if not (RAIZ / HOOKS / "pre-commit").exists():
        print(f"{HOOKS}/pre-commit não encontrado.")
        return 1
    subprocess.run(["git", "config", "--local", "core.hooksPath", HOOKS], cwd=RAIZ, check=True)
    print(f"Portão de segurança ligado (core.hooksPath = {HOOKS}). Teste com: python tools/verificar_staged.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
