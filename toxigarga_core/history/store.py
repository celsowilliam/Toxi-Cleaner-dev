"""HistoricoStore: arquivo local cifrado + fila de envio para a nuvem.

- Escrita atomica (via ``Cofre.salvar_arquivo``: arquivo temporario + replace).
- ``FilaEnvio`` recebe a funcao de envio por injecao: o nucleo nao conhece o
  Supabase nem guarda credenciais. O envio deve ser idempotente por ``id``
  (insert com ``on_conflict=id`` ignorando duplicados), entao reenviar e seguro.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ..cofre import Cofre
from .erros import ErroEnvio
from .registro import Registro

log = logging.getLogger("toxigarga.history")

VERSAO_ARQUIVO = 1


class HistoricoStore:
    def __init__(self, caminho: os.PathLike, cofre: Cofre) -> None:
        self._caminho = os.fspath(caminho)
        self._cofre = cofre
        self._lock = threading.RLock()
        self._registros: Optional[List[Registro]] = None

    # -- persistencia ----------------------------------------------------
    def _carregar(self) -> List[Registro]:
        if self._registros is None:
            dados = self._cofre.carregar_arquivo(self._caminho, {"versao": VERSAO_ARQUIVO, "registros": []})
            itens = dados.get("registros", []) if isinstance(dados, dict) else []
            lidos: List[Registro] = []
            for d in itens:
                try:
                    lidos.append(Registro.de_dict(d))
                except Exception:
                    log.exception("Registro invalido ignorado no historico local")
            self._registros = lidos
        return self._registros

    def _persistir(self) -> bool:
        dados = {"versao": VERSAO_ARQUIVO, "registros": [r.para_dict() for r in self._registros or []]}
        return self._cofre.salvar_arquivo(self._caminho, dados)

    # -- API ---------------------------------------------------------------
    def adicionar(self, registro: Registro) -> Registro:
        """Grava o registro. Se a gravacao falhar, desfaz na memoria e levanta OSError."""
        with self._lock:
            regs = self._carregar()
            if any(r.id == registro.id for r in regs):
                return next(r for r in regs if r.id == registro.id)
            regs.append(registro)
            if not self._persistir():
                regs.pop()
                raise OSError("falha ao gravar o historico local")
            return registro

    def adicionar_varios(self, registros: Iterable[Registro]) -> int:
        """Adiciona so os ids novos, com uma unica gravacao. Devolve quantos entraram."""
        with self._lock:
            regs = self._carregar()
            existentes = {r.id for r in regs}
            novos = [r for r in registros if r.id not in existentes]
            if not novos:
                return 0
            regs.extend(novos)
            if not self._persistir():
                del regs[-len(novos):]
                raise OSError("falha ao gravar o historico local")
            return len(novos)

    def listar(self, modulo: Optional[str] = None, tipo: Optional[str] = None,
               admin_id: Optional[str] = None) -> List[Registro]:
        with self._lock:
            return [r for r in self._carregar()
                    if (modulo is None or r.modulo == modulo)
                    and (tipo is None or r.tipo == tipo)
                    and (admin_id is None or r.admin_id == admin_id)]

    def pendentes(self) -> List[Registro]:
        with self._lock:
            return [r for r in self._carregar() if not r.enviado]

    def marcar_enviados(self, ids: Sequence[str]) -> int:
        with self._lock:
            alvo = set(ids)
            mudou = 0
            for r in self._carregar():
                if r.id in alvo and not r.enviado:
                    r.enviado = True
                    mudou += 1
            if mudou and not self._persistir():
                for r in self._carregar():
                    if r.id in alvo:
                        r.enviado = False
                raise OSError("falha ao gravar o historico local")
            return mudou

    def __len__(self) -> int:
        with self._lock:
            return len(self._carregar())


Enviar = Callable[[List[Dict]], None]


class FilaEnvio:
    """Envia em lotes os registros pendentes; falha de rede mantem tudo pendente."""

    def __init__(self, store: HistoricoStore, enviar: Enviar, tamanho_lote: int = 50) -> None:
        self._store = store
        self._enviar = enviar
        self._lote = max(1, tamanho_lote)

    def processar(self) -> Tuple[int, int]:
        """Devolve (enviados, restantes). Nunca levanta por falha de envio."""
        enviados = 0
        pend = self._store.pendentes()
        for i in range(0, len(pend), self._lote):
            lote = pend[i:i + self._lote]
            try:
                aceitos = self._enviar([r.para_linha_nuvem() for r in lote])
            except Exception as e:
                if isinstance(e, ErroEnvio):
                    log.warning("Falha ao enviar o historico (%s); %d registros seguem pendentes",
                                e, len(pend) - enviados)
                else:
                    log.exception("Falha ao enviar o historico; %d registros seguem pendentes",
                                  len(pend) - enviados)
                break
            # None = lote inteiro aceito; lista de ids = aceitacao parcial (o resto segue pendente)
            ids = [r.id for r in lote] if aceitos is None else [i for i in aceitos]
            self._store.marcar_enviados(ids)
            enviados += len(ids)
        return enviados, len(pend) - enviados
