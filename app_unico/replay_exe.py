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

Tirar a voz da demo na comparação do Smurf só funciona no executável quando o build pediu (`TOXI_FFMPEG`) e embutiu tudo
(`voz()`); quem roda é o próprio exe num modo dedicado (`app_unico.voz_exe`). Sem isso falha com `AVISO_VOZ`. O whisper
(transcrição) nunca vai.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import sys

from app_unico import config

SUBPASTA = "replay"
# Lista FECHADA: só o que as seções carregam (e o que esses módulos importam entre si). Nada de dados, segredo ou voz.
MODULOS = ("pastas", "analise_voz_chat", "banidos", "report_dados", "limpeza", "diagnostico_partida", "log_gc", "smurf",
           "admin_gc", "executavel")
PAGINAS = ("index.html", "voz.html", "chat.html")          # as de secoes/partida/paginas.PAGINAS
# Importados pelo Replay só dentro de funções; no executável, só o modo de voz (`voz_exe`) os carrega.
MODULOS_FORA = ("replay", "fala", "conferencia")
# Voz do Smurf (opcional no build): o que vai a mais, o que o modo dedicado carrega (nesta ordem) e as dependências.
MODULOS_VOZ = MODULOS_FORA
MODULOS_VOZ_CARGA = ("pastas", "analise_voz_chat", "log_gc", "conferencia", "fala", "replay", "smurf")
PACOTES_VOZ = ("demoparser2", "numpy", "av", "pandas", "polars", "pyarrow")
VAR_FFMPEG = "TOXI_FFMPEG"                  # só de BUILD: caminho do ffmpeg.exe a embutir
# Só a transcrição usa (importado dentro de função): nunca vai neste pacote, nem na voz do Smurf.
SO_TRANSCRICAO = ("groq_whisper",)
PESADOS = ("demoparser2", "faster_whisper", "ctranslate2", "numpy", "pandas", "awpy", "torch", "av")
AVISO_VOZ = "Tirar voz de demo não funciona no executável. Use o Replay GC clássico."
AVISO_DEMO = "Voz indisponível: não consegui ler esta demo."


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
def _arquivos(origem: str, modulos=MODULOS):
    """[(caminho, destino)] da lista fechada. Falta de arquivo ou arquivo que leva para fora da origem derruba o build."""
    raiz = os.path.realpath(origem)
    pedidos = [(os.path.join(raiz, f"{m}.py"), SUBPASTA) for m in modulos]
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


def voz(origem: str | None = None, ffmpeg: str | None = None):
    """Para o `.spec`: (datas, binaries, hiddenimports, pacotes a coletar) da voz do Smurf. Sem `ffmpeg`, tudo vazio (voz
    desligada). Com ele, qualquer peça que falte derruba o build: nunca sai um exe com meia voz."""
    if not ffmpeg:
        return [], [], [], []
    if os.path.basename(ffmpeg).lower() != "ffmpeg.exe" or not os.path.isfile(ffmpeg):
        raise FileNotFoundError(f"{VAR_FFMPEG} tem de apontar para um ffmpeg.exe")
    faltam = [p for p in PACOTES_VOZ if importlib.util.find_spec(p) is None]
    if faltam:
        raise ModuleNotFoundError(f"faltam no Python do build: {', '.join(faltam)}")
    raiz = os.path.realpath(origem or pasta_replay_padrao())
    todos = MODULOS + MODULOS_VOZ
    dados = [i for i in _arquivos(raiz, todos) if os.path.splitext(os.path.basename(i[0]))[0] in MODULOS_VOZ]
    return dados, [(os.path.realpath(ffmpeg), "ffmpeg")], hiddenimports(raiz, todos), list(PACOTES_VOZ)


def hiddenimports(origem: str | None = None, modulos=MODULOS):
    """O que os módulos embutidos importam de fora do Replay (sem os pesados)."""
    raiz = os.path.realpath(origem or pasta_replay_padrao())
    achados = set()
    for caminho, _ in _arquivos(raiz, modulos):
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
                if topo in modulos or topo in PESADOS or topo in MODULOS_FORA or topo in SO_TRANSCRICAO:
                    continue
                if os.path.exists(os.path.join(raiz, f"{topo}.py")):      # módulo novo do Replay: tem de entrar numa lista
                    raise ValueError(f"módulo do Replay fora das listas: {topo}")
                achados.add(nome)
    return sorted(achados)
