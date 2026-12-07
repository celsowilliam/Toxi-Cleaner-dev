"""Envio da fila do historico para a tabela ``historico`` do Supabase via REST.

- POST {url}/rest/v1/historico?on_conflict=id, em lote, com ``apikey`` e
  ``Authorization: Bearer`` da chave publica (publishable/anon).
- ``Prefer: return=minimal,resolution=ignore-duplicates``: ids ja existentes
  sao ignorados pelo servidor; 409 tambem conta como sucesso (reenvio seguro).
- So INSERT: o nucleo nunca faz SELECT (a leitura e fechada de proposito).
- Transporte injetavel (testes sem rede); a chave nunca aparece em log/erro.
"""
from __future__ import annotations

import json
import logging
import random
import socket
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from .erros import ErroEnvio, ErroPermanente, ErroTemporario
from .store import FilaEnvio

log = logging.getLogger("toxigarga.history")

# (metodo, url, cabecalhos, corpo, timeout) -> (status http, texto da resposta)
Transporte = Callable[[str, str, Mapping[str, str], Optional[bytes], float], Tuple[int, str]]

# Limites da migration 0001_historico.sql
_LIMITES_TEXTO = {"tipo": 80, "admin_id": 40, "alvo": 200, "app_versao": 40}
_LIMITE_PAYLOAD = 20000
_TEMPORARIOS = {408, 425, 429}


def transporte_urllib(metodo: str, url: str, cabecalhos: Mapping[str, str],
                      corpo: Optional[bytes], timeout: float) -> Tuple[int, str]:
    req = urllib.request.Request(url, data=corpo, method=metodo, headers=dict(cabecalhos))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            texto = e.read().decode("utf-8", "replace")
        except Exception:
            texto = ""
        return e.code, texto
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
        raise ErroTemporario(f"rede indisponivel ({type(e).__name__})") from None


def ajustar_limites(linha: Mapping[str, Any]) -> Dict[str, Any]:
    """Respeita os checks da tabela (senao o servidor recusaria o lote com 400)."""
    saida = dict(linha)
    for campo, maximo in _LIMITES_TEXTO.items():
        valor = str(saida.get(campo, ""))
        saida[campo] = valor[:maximo]
    payload = saida.get("payload") or {}
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > _LIMITE_PAYLOAD:
        payload = {"truncado": True}
    saida["payload"] = payload
    return saida


def _portador(chave: str) -> str:
    from . import conta            # importa este módulo: por isso aqui dentro
    return conta.portador(chave)


class EnviadorSupabase:
    """Callable ``enviador(linhas) -> ids aceitos`` para usar em ``FilaEnvio``."""

    def __init__(self, url: str, chave: str, tabela: str = "historico",
                 transporte: Optional[Transporte] = None, timeout: float = 30.0,
                 tentativas: int = 4, espera_base: float = 1.0, espera_max: float = 30.0,
                 dormir: Callable[[float], None] = time.sleep,
                 aleatorio: Callable[[], float] = random.random,
                 codigo: Optional[str] = None, admin_gcid: str = "", admin_nome: str = "") -> None:
        """Com ``codigo`` (código da equipe) envia pela RPC ``registrar_eventos`` junto com o admin (GCID + nome);
        sem ele, usa o INSERT direto antigo (só enquanto a escrita anônima não for fechada no servidor)."""
        url = (url or "").strip().rstrip("/")
        if not chave or not url:
            raise ValueError("URL e chave sao obrigatorias")
        local = url.startswith("http://localhost") or url.startswith("http://127.0.0.1")
        if not (url.startswith("https://") or local):
            raise ValueError("a URL do Supabase deve usar https")
        self._codigo = codigo or None
        self._gcid = str(admin_gcid or "").strip()
        self._nome = str(admin_nome or "").strip()
        if self._codigo:
            self._url = f"{url}/rest/v1/rpc/registrar_eventos"
        else:
            self._url = f"{url}/rest/v1/{tabela}?on_conflict=id"
        self._chave = chave
        self._transporte = transporte or transporte_urllib
        self._timeout = timeout
        self._tentativas = max(1, tentativas)
        self._espera_base = espera_base
        self._espera_max = espera_max
        self._dormir = dormir
        self._aleatorio = aleatorio

    def __repr__(self) -> str:  # sem a chave
        return f"EnviadorSupabase(url={self._url!r})"

    # -- HTTP ---------------------------------------------------------------
    def _cabecalhos(self) -> Dict[str, str]:
        return {
            "apikey": self._chave,
            "Authorization": f"Bearer {_portador(self._chave)}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal,resolution=ignore-duplicates",
        }

    def _espera(self, tentativa: int) -> float:
        return min(self._espera_max, self._espera_base * (2 ** tentativa)) * (0.5 + self._aleatorio())

    @staticmethod
    def _interpretar_rpc(texto: str) -> str:
        """Resposta 200 da RPC: 'ok' | 'rejeitado' | 'temporario'; acesso negado é erro permanente."""
        try:
            dados = json.loads(texto)
        except ValueError:
            raise ErroPermanente("resposta inválida do servidor") from None
        if isinstance(dados, dict) and dados.get("ok") is True:
            return "ok"
        erro = str(dados.get("erro")) if isinstance(dados, dict) else ""
        if erro == "acesso_negado":
            try:
                from . import conexao
                conexao.notificar_revogado()
            except Exception:
                pass
            raise ErroPermanente("código da equipe inválido ou revogado")
        if erro == "limite_excedido":
            return "temporario"
        return "rejeitado"

    def _post(self, linhas: List[Dict[str, Any]]) -> str:
        """'ok' | 'duplicado' | 'rejeitado'. Levanta ErroTemporario/ErroPermanente."""
        if self._codigo:
            corpo = json.dumps({"p_codigo": self._codigo, "p_gcid": self._gcid, "p_nome": self._nome,
                                "p_eventos": linhas}, ensure_ascii=False).encode("utf-8")
        else:
            corpo = json.dumps(linhas, ensure_ascii=False).encode("utf-8")
        ultimo = "sem resposta"
        for tentativa in range(self._tentativas):
            try:
                status, texto = self._transporte("POST", self._url, self._cabecalhos(), corpo, self._timeout)
            except ErroTemporario as e:
                ultimo = str(e)
            else:
                if self._codigo and status == 200:
                    veredito = self._interpretar_rpc(texto)
                    if veredito != "temporario":
                        return veredito
                    ultimo = "limite de uso do servidor"
                elif 200 <= status < 300:
                    return "ok"
                elif status == 409:
                    return "duplicado"
                elif status in (400, 422):
                    return "rejeitado"
                elif status in _TEMPORARIOS or status >= 500:
                    ultimo = f"HTTP {status}"
                else:
                    raise ErroPermanente(f"HTTP {status}: credencial ou politica recusada")
            if tentativa < self._tentativas - 1:
                self._dormir(self._espera(tentativa))
        raise ErroTemporario(f"{ultimo} apos {self._tentativas} tentativas")

    # -- API -----------------------------------------------------------------
    def __call__(self, linhas: List[Dict[str, Any]]) -> List[str]:
        linhas = [ajustar_limites(l) for l in linhas]
        if not linhas:
            return []
        resultado = self._post(linhas)
        if resultado == "ok":
            return [l["id"] for l in linhas]
        if len(linhas) == 1 and resultado == "duplicado":
            return [linhas[0]["id"]]
        # 409/400 num lote: separa para nao perder os registros novos nem travar nos ruins
        aceitos: List[str] = []
        for l in linhas:
            r = self._post([l])
            if r in ("ok", "duplicado"):
                aceitos.append(l["id"])
            else:
                log.warning("Registro %s recusado pelo servidor (dados invalidos); segue pendente", l["id"])
        return aceitos


class EnvioEmSegundoPlano:
    """Thread que esvazia a fila sem bloquear a UI; offline = tudo fica no arquivo local."""

    def __init__(self, fila: FilaEnvio, espera_ociosa: float = 300.0,
                 backoff_min: float = 30.0, backoff_max: float = 900.0,
                 espera_progresso: float = 1.0) -> None:
        self._fila = fila
        self._ociosa = espera_ociosa
        self._bmin = backoff_min
        self._bmax = backoff_max
        self._progresso = espera_progresso
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def iniciar(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._parar.clear()
            self._thread = threading.Thread(target=self._rodar, name="toxigarga-historico", daemon=True)
            self._thread.start()

    def acordar(self) -> None:
        """Pede uma tentativa imediata (ex.: registro novo)."""
        self._acordar.set()

    def parar(self, timeout: float = 5.0) -> None:
        self._parar.set()
        self._acordar.set()
        t = self._thread
        if t and t.is_alive():
            t.join(timeout)

    def _rodar(self) -> None:
        espera = 0.0  # primeira rodada logo, para drenar o que ficou de sessoes anteriores
        backoff = self._bmin
        while not self._parar.is_set():
            self._acordar.wait(espera)
            self._acordar.clear()
            if self._parar.is_set():
                break
            try:
                enviados, restantes = self._fila.processar()
            except Exception:
                log.exception("Erro inesperado no envio do historico")
                enviados, restantes = 0, 1
            if restantes == 0:
                espera, backoff = self._ociosa, self._bmin
            elif enviados > 0:
                espera = self._progresso
            else:
                espera = backoff
                backoff = min(self._bmax, backoff * 2)
