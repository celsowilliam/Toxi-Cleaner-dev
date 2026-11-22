"""Rota de arquivos segura (regra B): o servidor serve só o que está registrado, por ID opaco.

B1: nada de caminho na URL. `registrar()` guarda o arquivo num índice do servidor (ID aleatório) e só aceita arquivo que, depois
    do `realpath`, está DENTRO da pasta de dados do app; link simbólico, junção e `..` são recusados; não existe listagem.
B2: o tipo da resposta é decidido por quem REGISTRA (lista fechada), nunca pelo nome do arquivo ou pelo conteúdo.
B3: `Range` (áudio grande) e token `arquivo` preso ao caso (a validade do token está em tokens.py).
"""
from __future__ import annotations

import os
import secrets
import stat
import threading
from typing import Dict, Optional, Tuple

# B2: lista fechada. Nunca text/html, image/svg+xml, javascript.
TIPOS_PERMITIDOS = {
    "audio/mpeg", "audio/wav", "audio/ogg", "audio/mp4", "audio/webm", "audio/flac",
    "video/mp4", "video/webm", "application/octet-stream",
}


class ArquivoRecusado(Exception):
    pass


def _eh_link_ou_juncao(caminho: str) -> bool:
    try:
        st = os.lstat(caminho)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


class IndiceArquivos:
    def __init__(self, raiz: str):
        self._raiz = os.path.realpath(raiz)
        self._trava = threading.Lock()
        self._itens: Dict[str, Tuple[str, str, str]] = {}      # id -> (caminho real, caso, mime)

    def registrar(self, caminho: str, caso: str, mime: str = "application/octet-stream") -> str:
        """Devolve o ID opaco. Levanta ArquivoRecusado se o arquivo sai da pasta, é link ou não é arquivo comum."""
        if mime not in TIPOS_PERMITIDOS:
            raise ArquivoRecusado("tipo não permitido")
        if not str(caso or "").strip():
            raise ArquivoRecusado("caso obrigatório")
        bruto = os.path.abspath(caminho)
        # cada pedaço do caminho dentro da raiz precisa ser pasta/arquivo de verdade (sem link nem junção)
        resto = os.path.relpath(bruto, self._raiz)
        if resto.startswith("..") or os.path.isabs(resto):
            raise ArquivoRecusado("fora da pasta")
        atual = self._raiz
        for parte in resto.split(os.sep):
            atual = os.path.join(atual, parte)
            if _eh_link_ou_juncao(atual):
                raise ArquivoRecusado("link recusado")
        real = os.path.realpath(bruto)
        if os.path.commonpath([real, self._raiz]) != self._raiz or not os.path.isfile(real):
            raise ArquivoRecusado("fora da pasta")
        with self._trava:
            id_ = secrets.token_urlsafe(18)
            self._itens[id_] = (real, str(caso), mime)
            return id_

    def abrir(self, id_: str) -> Optional[Tuple[str, str, str]]:
        """(caminho, caso, mime) ou None (ID inexistente). Reconfere a pasta na hora de servir."""
        with self._trava:
            item = self._itens.get(str(id_ or ""))
        if item is None:
            return None
        real = os.path.realpath(item[0])
        if os.path.commonpath([real, self._raiz]) != self._raiz or _eh_link_ou_juncao(item[0]) or not os.path.isfile(real):
            return None
        return real, item[1], item[2]


def intervalo(cabecalho: str, tamanho: int) -> Optional[Tuple[int, int]]:
    """Interpreta `Range: bytes=a-b` (um só intervalo). None = inválido (416). Sem cabeçalho: use o arquivo todo."""
    c = (cabecalho or "").strip().lower()
    if not c.startswith("bytes=") or "," in c:
        return None
    ini, _, fim = c[6:].partition("-")
    try:
        if ini == "":
            n = int(fim)
            if n <= 0:
                return None
            a, b = max(tamanho - n, 0), tamanho - 1
        else:
            a = int(ini)
            b = int(fim) if fim != "" else tamanho - 1
    except ValueError:
        return None
    b = min(b, tamanho - 1)
    if a < 0 or a > b or a >= tamanho:
        return None
    return a, b
