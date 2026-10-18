"""Troca do executável no Windows.

Escolha documentada: APLICAR NA PRÓXIMA INICIALIZAÇÃO, sem helper externo.

No Windows um .exe em execução não pode ser sobrescrito nem apagado, mas PODE ser renomeado.
Então, logo no começo da inicialização, o app chama `aplicar_pendente(caminho_exe)`:
  1. confere `<exe>.novo` contra `<exe>.novo.json` (tamanho e SHA-256 recalculados);
  2. renomeia o exe atual para `<exe>.antigo`;
  3. renomeia `<exe>.novo` para `<exe>`;
  4. se o passo 3 falhar, desfaz o passo 2 (o app antigo volta ao lugar).
O processo corrente segue rodando o código antigo; a versão nova vale na abertura seguinte.
`limpar_antigo` remove o `.antigo` numa inicialização posterior, quando ele já não estiver em uso.

Vantagens: nenhum script .bat/PowerShell gerado em tempo de execução (menos superfície para
antivírus e para injeção de comando) e nenhuma espera por encerramento de processo.
Se for preciso aplicar na hora, o app pode se reiniciar depois de `aplicar_pendente`.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Optional, Union

from .assinatura import ChavePublica, verificar_manifesto
from .atualizador import SUFIXO_META, SUFIXO_NOVO
from .chave_publica import chave_embutida
from .erros import ErroAtualizacao
from .manifesto import Manifesto
from .protegidos import exigir_nao_protegido

SUFIXO_ANTIGO = ".antigo"


def _sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def _descartar(*caminhos: Path) -> None:
    for c in caminhos:
        try:
            c.unlink()
        except OSError:
            pass


def aplicar_pendente(caminho_exe: Union[str, Path], chave_publica: Optional[ChavePublica] = None,
                     exigir_assinatura: bool = True) -> Optional[str]:
    """Aplica `<exe>.novo` se existir e estiver íntegro. Devolve a versão aplicada, ou None.

    Além de tamanho/SHA-256, revalida a ASSINATURA do manifesto guardado no `.novo.json`
    (quem só escreve ao lado do exe não consegue forjar a pendência). Sem chave pública
    (nem embutida) e com assinatura exigida, recusa e descarta a pendência.
    """
    exe = Path(caminho_exe)
    novo = exe.with_name(exe.name + SUFIXO_NOVO)
    meta = exe.with_name(exe.name + SUFIXO_META)
    antigo = exe.with_name(exe.name + SUFIXO_ANTIGO)
    for p in (novo, antigo):
        exigir_nao_protegido(p)
    if not novo.exists():
        return None
    try:
        dados = json.loads(meta.read_text(encoding="utf-8"))
        ok = (novo.stat().st_size == dados["tamanho"]
              and _sha256_arquivo(novo) == str(dados["sha256"]).lower())
        if ok:
            chave = chave_publica if chave_publica is not None else chave_embutida()
            if chave is not None or exigir_assinatura:
                if chave is None:
                    raise ErroAtualizacao("assinatura exigida sem chave pública")
                m = Manifesto.de_dict(dados["manifesto"])
                verificar_manifesto(m, chave)
                ok = (m.sha256.lower() == str(dados["sha256"]).lower() and m.tamanho == dados["tamanho"]
                      and m.versao == str(dados.get("versao")))
    except (OSError, ValueError, KeyError, TypeError, ErroAtualizacao):
        ok = False
    if not ok:  # pendência adulterada/incompleta: descarta e mantém o exe atual
        _descartar(novo, meta)
        return None

    if antigo.exists():
        _descartar(antigo)
    trocou = False
    try:
        os.replace(exe, antigo)
        trocou = True
        os.replace(novo, exe)
    except OSError:
        if trocou and not exe.exists():
            try:
                os.replace(antigo, exe)  # desfaz: o app antigo volta ao lugar
            except OSError:
                pass
        return None
    _descartar(meta)
    return str(dados.get("versao", ""))


def limpar_antigo(caminho_exe: Union[str, Path]) -> bool:
    """Apaga `<exe>.antigo` se possível. Falha silenciosa se ainda estiver em uso."""
    exe = Path(caminho_exe)
    antigo = exe.with_name(exe.name + SUFIXO_ANTIGO)
    try:
        antigo.unlink()
        return True
    except OSError:
        return False
