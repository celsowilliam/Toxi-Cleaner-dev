"""Monta a string de pareamento da EQUIPE (TG1.…, a mesma para todos) para o Celso entregar em canal privado.

Uso: python tools/gerar_pareamento.py URL_SUPABASE ANON_KEY
     (o código da equipe, gerado por tools/gerar_codigo_equipe.py, é pedido no prompt, sem eco)

Não grava nada em disco e não registra nada. Depois de rotacionar o código, rode de novo e passe a string nova.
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
    codigo = getpass.getpass("Código da equipe: ").strip()
    if len(codigo) < 16 or " " in codigo:
        print("Código inválido.")
        return 1
    print(montar_string(argv[1], argv[2], codigo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
