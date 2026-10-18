"""Monta a string de pareamento de uma pessoa (TG1.…) para o Celso/admin entregar em canal privado.

Uso: python tools/gerar_pareamento.py URL_SUPABASE ANON_KEY
     (o código pessoal é pedido no prompt, sem eco, e a string é impressa UMA vez)

Não grava nada em disco e não registra nada. Quem tem o painel admin do app pode usar a própria tela
(ela monta a string ao criar/regerar o código). Este script serve de alternativa.
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from toxigarga_core.cofre.pareamento import montar_string  # noqa: E402


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    codigo = getpass.getpass("Código pessoal (tg_…): ").strip()
    if not codigo.startswith("tg_"):
        print("Código inválido (deve começar com tg_).")
        return 1
    print(montar_string(argv[1], argv[2], codigo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
