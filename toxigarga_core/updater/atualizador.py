"""Fluxo: obter manifesto -> comparar versão -> baixar para temporário -> validar -> disponibilizar.

O executável em uso nunca é alterado aqui. O download validado vira `<exe>.novo` (mais um
`<exe>.novo.json` com versão/hash/tamanho) ao lado do executável; a troca acontece em
`aplicar.aplicar_pendente`. Qualquer falha remove o temporário e deixa o app antigo intacto.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Callable, Optional, Union

from ..events.contrato import MODULO_SHELL, Evento
from .assinatura import ChavePublica, verificar_manifesto
from .erros import ErroAssinatura, ErroIntegridade
from .fontes import Fonte
from .chave_publica import chave_embutida
from .manifesto import Manifesto
from .protegidos import exigir_nao_protegido
from .versao import e_mais_nova

EVENTO_UPDATE_DISPONIVEL = "update_disponivel"
SUFIXO_NOVO = ".novo"
SUFIXO_META = ".novo.json"


def montar_evento_update(manifesto: Manifesto, versao_atual: str) -> Evento:
    """Evento `update_disponivel` (shell) para a interface mostrar o aviso."""
    return Evento(
        tipo=EVENTO_UPDATE_DISPONIVEL,
        modulo=MODULO_SHELL,
        payload={
            "versao": manifesto.versao,
            "versao_atual": versao_atual,
            "notas": list(manifesto.notas),
            "tamanho": manifesto.tamanho,
        },
    )


class Atualizador:
    def __init__(
        self,
        fonte: Fonte,
        versao_atual: str,
        caminho_exe: Union[str, Path],
        chave_publica: Optional[ChavePublica] = None,
        exigir_assinatura: bool = True,
        emitir: Optional[Callable[[Evento], None]] = None,
    ):
        self.fonte = fonte
        self.versao_atual = versao_atual
        self.caminho_exe = Path(caminho_exe)
        # Sem chave informada, usa a chave pública embutida (se houver). Padrão seguro:
        # a assinatura é OBRIGATÓRIA; só testes desligam explicitamente.
        self.chave_publica = chave_publica if chave_publica is not None else chave_embutida()
        self.exigir_assinatura = exigir_assinatura
        self.emitir = emitir

    # -- 1) manifesto e comparação ------------------------------------------------------
    def verificar(self) -> Optional[Manifesto]:
        """Devolve o manifesto se houver versão mais nova (e emite `update_disponivel`)."""
        manifesto = Manifesto.de_bytes(self.fonte.ler_manifesto())
        if self.chave_publica is not None:
            verificar_manifesto(manifesto, self.chave_publica)
        elif self.exigir_assinatura:
            raise ErroAssinatura("assinatura exigida, mas nenhuma chave pública foi configurada")
        if not e_mais_nova(manifesto.versao, self.versao_atual):
            return None
        if self.emitir:
            self.emitir(montar_evento_update(manifesto, self.versao_atual))
        return manifesto

    # -- 2) download e validação --------------------------------------------------------
    def baixar(self, manifesto: Manifesto) -> Path:
        """Baixa, valida tamanho e SHA-256 e só então grava `<exe>.novo`. Falha = recusa."""
        destino = self.caminho_exe.with_name(self.caminho_exe.name + SUFIXO_NOVO)
        meta = self.caminho_exe.with_name(self.caminho_exe.name + SUFIXO_META)
        exigir_nao_protegido(destino)
        pasta = destino.parent
        pasta.mkdir(parents=True, exist_ok=True)

        fd, nome_tmp = tempfile.mkstemp(prefix=".baixando-", suffix=".tmp", dir=pasta)
        tmp = Path(nome_tmp)
        try:
            h = hashlib.sha256()
            total = 0
            with os.fdopen(fd, "wb") as f:
                for bloco in self.fonte.abrir_artefato(manifesto.url):
                    total += len(bloco)
                    if total > manifesto.tamanho:
                        raise ErroIntegridade("artefato maior que o tamanho declarado no manifesto")
                    h.update(bloco)
                    f.write(bloco)
            if total != manifesto.tamanho:
                raise ErroIntegridade(f"download truncado: {total} de {manifesto.tamanho} bytes")
            if h.hexdigest() != manifesto.sha256.lower():
                raise ErroIntegridade("SHA-256 do artefato não confere com o manifesto")
            os.replace(tmp, destino)
            meta.write_text(
                json.dumps({"versao": manifesto.versao, "sha256": manifesto.sha256.lower(),
                            "tamanho": manifesto.tamanho, "manifesto": manifesto.para_dict()},
                           ensure_ascii=False),
                encoding="utf-8",
            )
            return destino
        except BaseException:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise

    def atualizar(self) -> Optional[Path]:
        """Atalho: verifica e, se houver versão nova, baixa e devolve o `.novo` pronto."""
        manifesto = self.verificar()
        return self.baixar(manifesto) if manifesto else None
