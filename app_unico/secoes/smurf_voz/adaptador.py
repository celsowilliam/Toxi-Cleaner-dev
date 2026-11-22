"""Ponte entre o app único e o `smurf.py` do Replay GC. Nenhuma regra do Replay é reescrita aqui.

- Carrega o `smurf.py` do Replay por arquivo (pasta em `APP_UNICO_REPLAY_DIR`; padrão: a pasta `Replay GC` ao lado do
  worktree), só quando uma rota precisa, e redireciona a `PASTA` dele para dentro da pasta de arquivos do app
  (`%LOCALAPPDATA%\\ToxiGarga\\arquivos\\smurf_voz`), de onde a rota de arquivos (regra B) pode servir os áudios.
- Os Steams/IDs da GC saem da FICHA do Smurf (`estado_par`), por letra (A, B, C...). A tela nunca manda ID.
- Nos testes entra um falso por `definir_replay()` e `definir_ficha()`: nada de rede, navegador ou demo real.

Atenção (Lei de impacto): importar o `smurf.py` do Replay importa o `pastas.py` dele, que troca `subprocess.Popen` no processo
inteiro (para o ffmpeg/git não abrirem janela preta). Por isso a importação é preguiçosa e só acontece na primeira rota que
usa o Replay de verdade.
"""
import importlib.util
import os
import re
import sys
import threading

from app_unico import config

LETRAS = "ABCDEF"                       # as mesmas do Painel (leitor_par.LETRAS)
GC_VALIDO = re.compile(r"^\d{3,12}$")
NOME_PASTA = "smurf_voz"

_trava = threading.Lock()
_backend = None
_ficha = None


def pasta_replay_padrao() -> str:
    return os.path.realpath(os.path.join(config.RAIZ_REPOSITORIO, "..", "Replay GC"))


def pasta_replay() -> str:
    return os.path.realpath(os.environ.get("APP_UNICO_REPLAY_DIR") or pasta_replay_padrao())


def pasta_trabalho() -> str:
    """Onde ficam estado, áudios e a tabela de letras. Dentro da pasta de arquivos do app (fora do OneDrive e do repositório)."""
    return os.path.join(config.pasta_dados(), "arquivos", NOME_PASTA)


def _importar_replay():
    pasta = pasta_replay()
    arquivo = os.path.join(pasta, "smurf.py")
    if not os.path.isfile(arquivo):
        raise FileNotFoundError("replay_ausente")
    if pasta not in sys.path:
        sys.path.append(pasta)            # no fim: nunca esconde um módulo do ToxiBot com o mesmo nome
    spec = importlib.util.spec_from_file_location("replay_smurf", arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return redirecionar(modulo)


def redirecionar(modulo):
    """Aponta a pasta de trabalho do Replay para a do app. O Replay lê `PASTA` a cada chamada, então basta trocar."""
    pasta = pasta_trabalho()
    os.makedirs(pasta, exist_ok=True)
    modulo.PASTA = pasta
    return modulo


def replay():
    global _backend
    with _trava:
        if _backend is None:
            _backend = _importar_replay()
        return _backend


def definir_replay(modulo):
    """Testes (e quem quiser outro backend). `None` volta ao carregamento normal."""
    global _backend
    with _trava:
        _backend = modulo


def definir_ficha(funcao):
    """`funcao()` devolve a foto da ficha (`estado_par.foto()`). `None` volta ao padrão (o motor da seção Smurf)."""
    global _ficha
    _ficha = funcao


def ficha():
    if _ficha is not None:
        return _ficha()
    from app_unico.secoes.smurf import api as smurf_api       # import tardio: puxa o painel do Garga
    return smurf_api.motor().estado_par.foto()


def letras_para_gc(letras, foto, maximo):
    """['A', 'B'] + ficha -> [('A', '<id da GC>'), ('B', '<id da GC>')]. ValueError com CÓDIGO curto (sem dado de jogador)."""
    if (not isinstance(letras, list) or not all(isinstance(x, str) and len(x) == 1 for x in letras)
            or len(set(letras)) != len(letras)):
        raise ValueError("letras_invalidas")
    if not 2 <= len(letras) <= maximo:
        raise ValueError("quantidade_de_contas")
    foto = foto or {}
    validas = LETRAS[:len(foto.get("steams") or [])]
    if not all(x in validas for x in letras):
        raise ValueError("letra_inexistente")
    contas = foto.get("contas") or {}
    saida = []
    for letra in letras:
        gc = str((((contas.get(letra) or {}).get("emac")) or {}).get("gc_id") or "")
        if not GC_VALIDO.fullmatch(gc):
            raise ValueError("ficha_sem_id_gc")
        saida.append((letra, gc))
    if len({gc for _, gc in saida}) != len(saida):
        raise ValueError("contas_repetidas")
    return saida
