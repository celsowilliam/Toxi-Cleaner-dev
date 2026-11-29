"""Onde está o código do Replay GC, no desenvolvimento e no executável, e o que o `.spec` precisa embutir.

Todas as seções que usam o Replay acham a pasta por `pasta_replay()`:
- fora do executável: `APP_UNICO_REPLAY_DIR` ou a pasta `Replay GC` ao lado do worktree;
- no executável (`sys.frozen`): SEMPRE `sys._MEIPASS\\replay`. Nenhuma variável `APP_UNICO_*` de pasta, porta ou banco vale
  (aviso Aegis: quem controlasse o ambiente trocaria o código carregado ou os dados lidos e apagados).

No `.spec`:
    from app_unico import replay_exe
    datas += replay_exe.datas(PASTA_DO_REPLAY)
    hiddenimports += replay_exe.hiddenimports(PASTA_DO_REPLAY)

Os `.py` do Replay vão como DADOS (carregados por arquivo), então o PyInstaller não vê o que eles importam: daí a lista.

Não funciona no executável (falha com `AVISO_VOZ`): tirar a voz da demo na comparação do Smurf. O `smurf.py` roda um Python à
parte (no exe, `sys.executable` é o próprio app) e precisa de `replay.py`, `fala.py`, demoparser2, numpy e ffmpeg, que não vão
embutidos; o whisper (transcrição) também não.
"""
from __future__ import annotations

import ast
import os
import sys

from app_unico import config

SUBPASTA = "replay"
# Lista FECHADA: só o que as seções carregam (e o que esses módulos importam entre si). Nada de dados, segredo ou voz.
MODULOS = ("pastas", "analise_voz_chat", "banidos", "report_dados", "limpeza", "diagnostico_partida", "log_gc", "smurf",
           "admin_gc")
PAGINAS = ("index.html", "voz.html", "chat.html")          # as de secoes/partida/paginas.PAGINAS
# Importados pelo Replay só dentro de funções que o executável não roda.
MODULOS_FORA = ("replay", "fala", "conferencia")
PESADOS = ("demoparser2", "faster_whisper", "ctranslate2", "numpy", "pandas", "awpy", "torch", "av")
AVISO_VOZ = "Tirar voz de demo não funciona no executável. Use o Replay GC clássico."


def congelado() -> bool:
    return bool(getattr(sys, "frozen", False))


def variavel(nome: str):
    """Variável de ambiente de desenvolvimento/teste. No executável é como se não existisse."""
    return None if congelado() else (os.environ.get(nome) or None)


def pasta_replay_padrao() -> str:
    if congelado():
        base = getattr(sys, "_MEIPASS", None)
        if not base:               # sem a pasta do pacote não há código confiável: caminho que nunca existe
            return os.path.join(os.devnull, SUBPASTA)
        return os.path.realpath(os.path.join(base, SUBPASTA))
    return os.path.realpath(os.path.join(config.RAIZ_REPOSITORIO, "..", "Replay GC"))


def pasta_replay() -> str:
    escolhida = variavel("APP_UNICO_REPLAY_DIR")
    return os.path.realpath(escolhida) if escolhida else pasta_replay_padrao()


# ---------------------------------------------------------------- para o .spec
def _arquivos(origem: str):
    """[(caminho, destino)] da lista fechada. Falta de arquivo ou arquivo que leva para fora da origem derruba o build."""
    raiz = os.path.realpath(origem)
    pedidos = [(os.path.join(raiz, f"{m}.py"), SUBPASTA) for m in MODULOS]
    pedidos += [(os.path.join(raiz, "replay_modelo", p), os.path.join(SUBPASTA, "replay_modelo")) for p in PAGINAS]
    for caminho, _ in pedidos:
        nome = os.path.basename(caminho)
        if not os.path.isfile(caminho):
            raise FileNotFoundError(f"falta no Replay GC: {nome}")
        real = os.path.realpath(caminho)
        if os.path.normcase(real) != os.path.normcase(caminho) or os.stat(caminho).st_nlink > 1:
            raise ValueError(f"link recusado no Replay GC: {nome}")
    return pedidos


def datas(origem: str | None = None):
    return _arquivos(origem or pasta_replay_padrao())


def hiddenimports(origem: str | None = None):
    """O que os módulos embutidos importam de fora do Replay (sem os pesados)."""
    raiz = os.path.realpath(origem or pasta_replay_padrao())
    achados = set()
    for caminho, _ in _arquivos(raiz):
        if not caminho.endswith(".py"):
            continue
        with open(caminho, encoding="utf-8-sig") as f:
            arvore = ast.parse(f.read())
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom) and not no.level:
                nomes = [no.module]
            else:
                continue
            for nome in nomes:
                topo = nome.split(".")[0]
                if topo in MODULOS or topo in PESADOS or topo in MODULOS_FORA:
                    continue
                if os.path.exists(os.path.join(raiz, f"{topo}.py")):      # módulo novo do Replay: tem de entrar numa lista
                    raise ValueError(f"módulo do Replay fora das listas: {topo}")
                achados.add(nome)
    return sorted(achados)
