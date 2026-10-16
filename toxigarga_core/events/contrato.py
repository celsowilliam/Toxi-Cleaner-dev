"""Contrato de eventos do robo -> interface.

Evento(tipo, modulo, versao, payload). Tipos de shell (sem prefixo) sao
genericos e entendidos por qualquer interface; os demais sao do dominio e
levam o prefixo do projeto: ``garga.<nome>`` ou ``toxi.<nome>``.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

VERSAO_CONTRATO = 1

MODULO_SHELL = "shell"
MODULO_GARGA = "garga"
MODULO_TOXI = "toxi"
MODULOS = (MODULO_SHELL, MODULO_GARGA, MODULO_TOXI)

# tipo -> campos do payload com seus valores padrao
TIPOS_SHELL: Mapping[str, Mapping[str, Any]] = {
    "progresso": {"atual": 0, "total": 0, "mensagem": ""},
    "resultado": {"dados": {}},
    "pedir_login": {"mensagem": ""},
    "login_resolvido": {},
    "alvo": {"id": "", "estado": "", "detalhe": ""},
    "toast": {"mensagem": "", "nivel": "info"},
    "erro": {"mensagem": ""},
    "fim": {"resumo": {}},
    # Aviso do atualizador: "nova versao, clique para atualizar"
    "update_disponivel": {"versao": "", "versao_atual": "", "notas": "", "tamanho": 0},
}
NIVEIS_TOAST = ("info", "success", "warning", "error")


class CanalResposta:
    """Canal de resposta da interface para o robo (ex.: confirmacao manual).

    Envolve um ``threading.Event`` e um dict mutavel, como o ToxiBot ja usa:
    a interface chama ``responder`` e a thread do robo sai do ``aguardar``.
    """

    def __init__(self, evento: Optional[threading.Event] = None,
                 resposta: Optional[dict] = None):
        self.evento = evento if evento is not None else threading.Event()
        self.resposta = resposta if resposta is not None else {}

    def responder(self, **dados: Any) -> None:
        self.resposta.update(dados)
        self.evento.set()

    def aguardar(self, timeout: Optional[float] = None) -> bool:
        return self.evento.wait(timeout)


@dataclass(frozen=True)
class Evento:
    tipo: str
    modulo: str = MODULO_SHELL
    versao: int = VERSAO_CONTRATO
    payload: dict = field(default_factory=dict)
    # Fora do payload porque nao e serializavel; ignorado em comparacao e repr.
    resposta: Optional[CanalResposta] = field(default=None, compare=False, repr=False)

    def e_shell(self) -> bool:
        return self.tipo in TIPOS_SHELL

    def para_dict(self) -> dict:
        """Forma serializavel (sem o canal de resposta)."""
        return {"tipo": self.tipo, "modulo": self.modulo,
                "versao": self.versao, "payload": dict(self.payload)}

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "Evento":
        return cls(
            tipo=str(dados.get("tipo", "")),
            modulo=str(dados.get("modulo", MODULO_SHELL)),
            versao=int(dados.get("versao", VERSAO_CONTRATO)),
            payload=dict(dados.get("payload") or {}),
        )


def evento_shell(tipo: str, **payload: Any) -> Evento:
    """Cria um evento de shell preenchendo os padroes do tipo."""
    padrao = TIPOS_SHELL.get(tipo)
    if padrao is None:
        raise ValueError(f"tipo de shell desconhecido: {tipo!r}")
    completo = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in padrao.items()}
    completo.update(payload)
    return Evento(tipo=tipo, modulo=MODULO_SHELL, payload=completo)


def evento_dominio(modulo: str, nome: str, **payload: Any) -> Evento:
    """Cria um evento de dominio ``<modulo>.<nome>``."""
    if modulo not in (MODULO_GARGA, MODULO_TOXI):
        raise ValueError(f"modulo de dominio invalido: {modulo!r}")
    return Evento(tipo=f"{modulo}.{nome}", modulo=modulo, payload=dict(payload))


def valido(evento: Evento) -> bool:
    """Confere prefixo/modulo coerentes (nao levanta excecao)."""
    if evento.modulo not in MODULOS:
        return False
    if evento.modulo == MODULO_SHELL:
        return evento.tipo in TIPOS_SHELL
    return evento.tipo.startswith(evento.modulo + ".") and len(evento.tipo) > len(evento.modulo) + 1
