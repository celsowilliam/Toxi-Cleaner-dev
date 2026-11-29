"""Ponte entre o app único e o `smurf.py` do Replay GC. Nenhuma regra do Replay é reescrita aqui.

- Carrega o `smurf.py` do Replay por arquivo (pasta dada por `app_unico.replay_exe`; no executável, a embutida), só quando uma rota precisa, e redireciona a `PASTA` dele para dentro da pasta de arquivos do app
  (`%LOCALAPPDATA%\\ToxiGarga\\arquivos\\smurf_voz`), de onde a rota de arquivos (regra B) pode servir os áudios.
- Os Steams/IDs da GC saem da FICHA do Smurf (`estado_par`), por letra (A, B, C...). A tela nunca manda ID.
- Nos testes entra um falso por `definir_replay()` e `definir_ficha()`: nada de rede, navegador ou demo real.

Isolamento do `subprocess` (Lei de impacto): o `pastas.py` do Replay troca `subprocess.Popen.__init__` no processo INTEIRO, para o
ffmpeg/git do Replay não abrirem janela preta. Isso alcançaria o Playwright/Edge, o Selenium e qualquer subprocesso do app novo.
Aqui o `pastas.py` NUNCA troca nada: a marca `_sem_janela` que ele respeita é posta antes do import e retirada depois, e o
`CREATE_NO_WINDOW` vale só para os módulos do Replay, por um `subprocess` próprio de cada um (`_SubprocessSemJanela`). O Replay
original não muda. A importação é preguiçosa: só acontece na primeira rota que usa o Replay de verdade.
"""
import contextlib
import importlib.util
import os
import re
import subprocess
import sys
import threading
import types

from app_unico import config, replay_exe, voz_exe

LETRAS = "ABCDEF"                       # as mesmas do Painel (leitor_par.LETRAS)
GC_VALIDO = re.compile(r"^\d{3,12}$")
NOME_PASTA = "smurf_voz"

_trava = threading.Lock()
_backend = None
_ficha = None


def pasta_replay_padrao() -> str:
    return replay_exe.pasta_replay_padrao()


def pasta_replay() -> str:
    return replay_exe.pasta_replay()


def pasta_trabalho() -> str:
    """Onde ficam estado, áudios e a tabela de letras. Dentro da pasta de arquivos do app (fora do OneDrive e do repositório)."""
    return os.path.join(config.pasta_dados(), "arquivos", NOME_PASTA)


_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


class _SubprocessSemJanela(types.ModuleType):
    """`subprocess` só dos módulos do Replay: o que ele roda (ffmpeg, taskkill, o extrator) não abre janela de console, e o
    `subprocess` do resto do app continua o de sempre. Tudo o que não está aqui vem do `subprocess` de verdade."""

    def __init__(self):
        super().__init__("subprocess_sem_janela")

        class Popen(subprocess.Popen):
            def __init__(self, *args, **kw):
                kw["creationflags"] = kw.get("creationflags", 0) | _SEM_JANELA
                super().__init__(*args, **kw)

        def com_flag(nome):
            def chamar(*args, **kw):
                kw["creationflags"] = kw.get("creationflags", 0) | _SEM_JANELA
                return getattr(subprocess, nome)(*args, **kw)          # procura na hora: acompanha o `subprocess` de verdade
            return chamar

        self.Popen = Popen
        for nome in ("run", "call", "check_call", "check_output"):
            setattr(self, nome, com_flag(nome))

    def __getattr__(self, nome):
        return getattr(subprocess, nome)


_sub_do_replay = _SubprocessSemJanela()


def _do_replay(modulo):
    arquivo = getattr(modulo, "__file__", None)
    if not arquivo:
        return False
    return os.path.normcase(os.path.abspath(arquivo)).startswith(os.path.normcase(pasta_replay()) + os.sep)


def isolar_subprocess_do_replay():
    """Põe o `subprocess` sem janela em todo módulo do Replay já importado. Chamada a cada `replay()`: pega também os que o
    Replay importa depois (admin_gc, analise_voz_chat). Sem efeito fora deles. Em outro sistema que não o Windows, não faz nada."""
    if not _SEM_JANELA:
        return
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "subprocess", None) is subprocess and _do_replay(modulo):
            modulo.subprocess = _sub_do_replay


@contextlib.contextmanager
def _sem_trocar_o_popen():
    """O `pastas.py` só troca o Popen quando NÃO acha `Popen._sem_janela`. Põe a marca durante o import e a tira depois; confere
    por garantia que o `__init__` do Popen é o mesmo de antes (se algum outro módulo do Replay trocou, desfaz)."""
    original = subprocess.Popen.__init__
    tinha_marca = "_sem_janela" in vars(subprocess.Popen)
    if not tinha_marca:
        subprocess.Popen._sem_janela = True
    try:
        yield
    finally:
        if not tinha_marca:
            with contextlib.suppress(AttributeError):
                del subprocess.Popen._sem_janela
        if subprocess.Popen.__init__ is not original:
            subprocess.Popen.__init__ = original


sem_trocar_o_popen = _sem_trocar_o_popen          # público: a seção ferramentas_replay carrega os módulos do Replay do mesmo jeito


def _importar_replay():
    pasta = pasta_replay()
    arquivo = os.path.join(pasta, "smurf.py")
    if not os.path.isfile(arquivo):
        raise FileNotFoundError("replay_ausente")
    if pasta not in sys.path:
        sys.path.append(pasta)            # no fim: nunca esconde um módulo do ToxiBot com o mesmo nome
    spec = importlib.util.spec_from_file_location("replay_smurf", arquivo)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["replay_smurf"] = modulo          # registrado: o isolamento do subprocess o encontra
    with _sem_trocar_o_popen():
        try:
            spec.loader.exec_module(modulo)
        except BaseException:
            sys.modules.pop("replay_smurf", None)
            raise
    return redirecionar(travar_no_exe(modulo))


def travar_no_exe(modulo):
    """No executável, o `_rodar_python` do Replay abriria outra cópia do app (`sys.executable`) e a fila ficaria esperando.
    Com a voz embutida, vai para o modo dedicado do exe e os programas ficam na lista fechada; sem ela, erro na hora."""
    if replay_exe.congelado():
        if voz_exe.disponivel():
            modulo._rodar_python = lambda argumentos, cmp: voz_exe.rodar(modulo, argumentos, cmp)
            modulo.subprocess = voz_exe.SubprocessFechado()
        else:
            modulo._rodar_python = lambda argumentos, cmp: {"erro": replay_exe.AVISO_VOZ}
    return modulo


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
        isolar_subprocess_do_replay()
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
