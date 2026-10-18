"""Fontes do manifesto e do artefato. Nenhuma URL fixa: o canal oficial é decisão pendente."""
from __future__ import annotations

import abc
import os
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterator, Union

from .erros import ErroFonte
from .manifesto import TAMANHO_MAX_MANIFESTO

TAMANHO_BLOCO = 64 * 1024


class Fonte(abc.ABC):
    """Interface: de onde vêm o manifesto (bytes) e o artefato (blocos de bytes)."""

    @abc.abstractmethod
    def ler_manifesto(self) -> bytes: ...

    @abc.abstractmethod
    def abrir_artefato(self, url: str) -> Iterator[bytes]:
        """`url` é o campo do manifesto (pode ser relativo à fonte)."""


class FonteArquivo(Fonte):
    """Manifesto e artefato em disco (pasta de rede, pen drive ou testes)."""

    def __init__(self, caminho_manifesto: Union[str, "os.PathLike[str]"]):
        self.caminho_manifesto = Path(caminho_manifesto)
        self.base = self.caminho_manifesto.resolve().parent

    def ler_manifesto(self) -> bytes:
        try:
            with open(self.caminho_manifesto, "rb") as f:
                return f.read(TAMANHO_MAX_MANIFESTO + 1)
        except OSError as e:
            raise ErroFonte(f"não foi possível ler o manifesto: {e}") from None

    def abrir_artefato(self, url: str) -> Iterator[bytes]:
        alvo = Path(url)
        if not alvo.is_absolute():
            alvo = self.base / alvo
        alvo = alvo.resolve()
        try:
            alvo.relative_to(self.base)
        except ValueError:
            raise ErroFonte("artefato fora da pasta do manifesto") from None
        try:
            with open(alvo, "rb") as f:
                while True:
                    bloco = f.read(TAMANHO_BLOCO)
                    if not bloco:
                        return
                    yield bloco
        except OSError as e:
            raise ErroFonte(f"não foi possível ler o artefato: {e}") from None


class FonteHttp(Fonte):
    """Manifesto e artefato por HTTP(S). HTTP puro só para localhost (testes)."""

    _LOCAIS = {"127.0.0.1", "localhost", "::1"}

    def __init__(self, url_manifesto: str, timeout: float = 15.0, permitir_http_local: bool = True):
        self.url_manifesto = url_manifesto
        self.timeout = timeout
        self.permitir_http_local = permitir_http_local
        self._checar(url_manifesto)

    def _checar(self, url: str) -> None:
        p = urllib.parse.urlparse(url)
        if p.scheme == "https":
            return
        if p.scheme == "http" and self.permitir_http_local and p.hostname in self._LOCAIS:
            return
        raise ErroFonte(f"URL não permitida (use https): {url}")

    def _abrir(self, url: str):
        self._checar(url)
        req = urllib.request.Request(url, headers={"User-Agent": "toxigarga-updater"})
        fonte = self

        class _Redirecionamento(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                fonte._checar(newurl)  # redirecionamento https -> http (fora do local) é recusado
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        try:
            return urllib.request.build_opener(_Redirecionamento).open(req, timeout=self.timeout)
        except Exception as e:
            if isinstance(e, ErroFonte):
                raise
            raise ErroFonte(f"falha de rede: {e}") from None

    def ler_manifesto(self) -> bytes:
        resp = self._abrir(self.url_manifesto)
        try:
            return resp.read(TAMANHO_MAX_MANIFESTO + 1)
        except Exception as e:
            raise ErroFonte(f"falha ao ler o manifesto: {e}") from None
        finally:
            resp.close()

    def abrir_artefato(self, url: str) -> Iterator[bytes]:
        completa = urllib.parse.urljoin(self.url_manifesto, url)
        resp = self._abrir(completa)
        try:
            while True:
                bloco = resp.read(TAMANHO_BLOCO)
                if not bloco:
                    return
                yield bloco
        except Exception as e:
            raise ErroFonte(f"download interrompido: {e}") from None
        finally:
            resp.close()
