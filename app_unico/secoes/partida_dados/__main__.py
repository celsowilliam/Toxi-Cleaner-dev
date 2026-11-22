import json
import sys

from .importador import DestinoInvalido, importar

try:
    print(json.dumps(importar(), ensure_ascii=False, indent=1))
except DestinoInvalido as e:
    print(json.dumps({"ok": False, "erro": str(e)}))
    sys.exit(2)
