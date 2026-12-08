"""Remove do histórico local do Garga as 8 linhas que testes gravaram em 08/12/2026 13:22. Só com `--aplicar`.

Antes de mexer, copia o arquivo ao lado. Se não achar exatamente 8 linhas iguais às dos testes, não faz nada.
Feche o app antes de aplicar.
"""
import datetime
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modulos.garga import core  # noqa: E402

ESPERADAS = 8


def de_teste(x) -> bool:
    return (str(x.get("data", "")).startswith("08/12/2026 13:22") and (str(x.get("id")), x.get("nick")) in {("111", "Ana"), ("222", "Bia")}
            and x.get("prova") == "https://youtu.be/x")


def main() -> int:
    historico = core.load_history()
    falsas = [x for x in historico if de_teste(x)]
    print(f"{len(historico)} linhas no histórico; {len(falsas)} são de teste")
    for x in falsas:
        print("  ", x["data"], x["nick"], x["id"], x.get("status"))
    if len(falsas) != ESPERADAS:
        print(f"Esperava {ESPERADAS}: nada foi alterado.")
        return 1
    if "--aplicar" not in sys.argv:
        print("Só conferência. Para remover, rode de novo com --aplicar.")
        return 0
    copia = f"{core.LOCAL_HISTORY_FILE}.antes-limpeza-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    shutil.copy2(core.LOCAL_HISTORY_FILE, copia)
    fica = [x for x in historico if not de_teste(x)]
    core.save_history(fica)
    print(f"Cópia de segurança: {copia}")
    print(f"Agora: {len(core.load_history())} linhas (esperado {len(fica)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
