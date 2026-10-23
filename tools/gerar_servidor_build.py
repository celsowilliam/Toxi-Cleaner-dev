"""Gera ``toxigarga_core/cofre/servidor_build.py`` (ignorado pelo git) para o build de PRODUÇÃO.

Lê ``TOXI_BUILD_URL`` e ``TOXI_BUILD_CHAVE`` (valores públicos: URL e anon key do Supabase). Nunca recebe o código da
equipe nem a service_role. Uso:  python tools/gerar_servidor_build.py   |   python tools/gerar_servidor_build.py --remover
"""
import os
import re
import sys

ALVO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "toxigarga_core", "cofre", "servidor_build.py")


def main(argv) -> int:
    if "--remover" in argv:
        if os.path.exists(ALVO):
            os.remove(ALVO)
        return 0
    url = os.environ.get("TOXI_BUILD_URL", "").strip().rstrip("/")
    chave = os.environ.get("TOXI_BUILD_CHAVE", "").strip()
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url):
        print("ERRO: TOXI_BUILD_URL deve ser https://<projeto>.supabase.co")
        return 1
    if not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", chave) or "service_role" in chave or chave.startswith("sb_secret"):
        print("ERRO: TOXI_BUILD_CHAVE deve ser a anon key (JWT)")
        return 1
    with open(ALVO, "w", encoding="utf-8") as f:
        f.write(f'"""Gerado pelo build de produção. Valores públicos. NÃO versionar."""\nURL = {url!r}\nCHAVE = {chave!r}\n')
    print("ok:", ALVO)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
