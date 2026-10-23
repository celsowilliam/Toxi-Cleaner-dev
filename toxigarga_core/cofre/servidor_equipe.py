"""Onde fica o endereço do servidor da equipe (URL do Supabase + anon key). Os dois são PÚBLICOS por desenho (a segurança
está no código da equipe e nas RPC), mas a anon key de TESTE nunca vai para o repositório.

Ordem de busca (a primeira que tiver URL e chave vence):
1. variáveis de ambiente ``TOXI_EQUIPE_URL`` e ``TOXI_EQUIPE_CHAVE``;
2. arquivo local ``equipe_servidor.json`` ao lado do .exe (ou na raiz do projeto), ignorado pelo git:
   ``{"url": "https://SEU-PROJETO.supabase.co", "chave": "<anon key>"}``;
3. o módulo ``servidor_build`` (gerado por ``tools/gerar_servidor_build.py`` só na hora do build de produção, ignorado
   pelo git, a partir das variáveis ``TOXI_BUILD_URL``/``TOXI_BUILD_CHAVE``), e por fim as constantes abaixo.

Não lê ``config.json`` de propósito: esse arquivo é atualizado a partir do GitHub e não deve poder redirecionar para
onde o código da equipe é enviado.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional, Tuple

# Vazios no repositório. O build de produção os traz pelo módulo ``servidor_build`` (ver acima).
SERVIDOR_URL = ""
SERVIDOR_CHAVE = ""

try:  # existe só no build de produção
    from toxigarga_core.cofre import servidor_build as _build
    _BUILD = (getattr(_build, "URL", ""), getattr(_build, "CHAVE", ""))
except ImportError:
    _BUILD = ("", "")

ARQUIVO = "equipe_servidor.json"


def _pasta_dados() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def servidor_equipe(pasta: Optional[str] = None, ambiente=None) -> Optional[Tuple[str, str]]:
    """(url, chave_anon) ou None se este app ainda não sabe qual é o servidor. A URL precisa ser https."""
    amb = os.environ if ambiente is None else ambiente
    candidatos = [(amb.get("TOXI_EQUIPE_URL"), amb.get("TOXI_EQUIPE_CHAVE"))]
    try:
        with open(os.path.join(pasta or _pasta_dados(), ARQUIVO), encoding="utf-8-sig") as f:
            dados = json.load(f)
        candidatos.append((dados.get("url"), dados.get("chave")))
    except (OSError, ValueError, AttributeError):
        pass
    candidatos.append(_BUILD)
    candidatos.append((SERVIDOR_URL, SERVIDOR_CHAVE))
    for url, chave in candidatos:
        url, chave = str(url or "").strip().rstrip("/"), str(chave or "").strip()
        if url.startswith("https://") and chave:
            return url, chave
    return None
