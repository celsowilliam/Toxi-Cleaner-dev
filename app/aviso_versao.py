"""Aviso de versão nova: ao abrir, o app consulta o versao.json público e, se houver versão maior, oferece baixar.

Só avisa e abre o link no navegador: não baixa nem instala sozinho (isso exigiria o exe assinado). Sem internet ou com
resposta estranha, fica em silêncio. O link só é aceito se for de uma release deste repositório.
"""
from __future__ import annotations

import re
import threading

URL_VERSAO = "https://raw.githubusercontent.com/celsowilliam/Toxi-Cleaner/refs/heads/master/versao.json"
PREFIXO_DOWNLOAD = "https://github.com/celsowilliam/Toxi-Cleaner/releases/download/"
TEMPO_LIMITE = 5
RE_LINK = re.compile(re.escape(PREFIXO_DOWNLOAD) + r"[\w.-]+/[\w.-]+")


def versao_nova(dados, atual):
    """(versão, link) quando `dados` traz versão maior que `atual` com link válido; senão None."""
    from toxigarga_core.updater import e_mais_nova

    try:
        versao, link = str(dados["versao"]), str(dados["url_exe"])
        if RE_LINK.fullmatch(link) and ".." not in link and e_mais_nova(versao, atual):
            return versao, link
    except (KeyError, TypeError, ValueError):
        pass
    return None


def verificar(atual, avisar):
    """Em segundo plano: chama `avisar(versao, link)` se houver versão nova. Nunca levanta erro."""
    def consultar():
        try:
            import requests

            resposta = requests.get(URL_VERSAO, timeout=TEMPO_LIMITE)
            nova = versao_nova(resposta.json(), atual) if resposta.status_code == 200 else None
            if nova:
                avisar(*nova)
        except Exception:
            pass

    threading.Thread(target=consultar, daemon=True, name="aviso-versao").start()
