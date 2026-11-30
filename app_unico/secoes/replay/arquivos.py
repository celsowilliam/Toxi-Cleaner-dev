"""Partida pela demo (E2) e áudio que a pessoa já tem: o "Escolher arquivo" da aba Voz.

A tela não manda caminho: ela escolhe, por um `ref` opaco, um arquivo que o Python listou em Downloads ou em `Demos_GC`. O app
copia o arquivo para o Replay (que faz a própria cópia; o original não é movido nem apagado).
"""
import hashlib
import os
import re
import stat
import time

from app_unico import replay_exe
from app_unico.contrato import ErroDeRota

from . import motor
from .campos import RE_ITEM_VOZ, RE_PARTIDA, campos, limpo, livre, ok, texto

RE_REF = re.compile(r"[0-9a-f]{16}")
EXTENSOES_AUDIO = (".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac", ".opus", ".mp4", ".mkv", ".webm", ".mov")
LIMITE = 2 * 1024 ** 3                        # o mesmo do Replay
MAXIMO = 100


def pastas():
    """[(rótulo, caminho, extensões aceitas)]."""
    casa = os.path.expanduser("~")
    baixados = replay_exe.variavel("APP_UNICO_DOWNLOADS") or os.path.join(casa, "Downloads")
    demos = replay_exe.variavel("APP_UNICO_REPLAY_DEMOS") or os.path.join(casa, "Demos_GC")
    return [("Downloads", baixados, (".dem",) + EXTENSOES_AUDIO), ("Demos_GC", demos, (".dem",))]


def _juncao(caminho):
    try:
        st = os.lstat(caminho)
    except OSError:
        return True
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def _arquivos():
    """Do mais novo para o mais velho. Downloads: só o primeiro nível; Demos_GC: com subpastas. Link e junção ficam de fora."""
    achados = []
    for rotulo, raiz, extensoes in pastas():
        for atual, subpastas, nomes in os.walk(raiz):
            if rotulo == "Downloads":
                subpastas.clear()
            subpastas[:] = [d for d in subpastas if not _juncao(os.path.join(atual, d))]      # o os.walk segue junção
            for nome in nomes:
                if not nome.lower().endswith(extensoes):
                    continue
                caminho = os.path.join(atual, nome)
                try:
                    st = os.lstat(caminho)
                except OSError:
                    continue
                if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400 or not 0 < st.st_size <= LIMITE:
                    continue
                ref = hashlib.sha256(os.path.normcase(caminho).encode("utf-8", "surrogatepass")).hexdigest()[:16]
                achados.append({"ref": ref, "caminho": caminho, "nome": nome, "pasta": rotulo, "bytes": st.st_size, "quando": st.st_mtime})
    return sorted(achados, key=lambda a: -a["quando"])


def rota_arquivos(params):
    campos(params, ())
    return ok(arquivos=[{"ref": a["ref"], "nome": limpo(a["nome"]), "pasta": a["pasta"], "demo": a["nome"].lower().endswith(".dem"),
                         "bytes": a["bytes"], "quando": time.strftime("%d/%m/%Y %H:%M", time.localtime(a["quando"]))}
                        for a in _arquivos()[:MAXIMO]])


def rota_arquivo_enviar(params):
    """Manda o arquivo escolhido ao Replay: demo -> separa a voz de cada jogador; áudio -> transcreve."""
    p = campos(params, ("ref",), ("nome", "partida"))
    ref = texto(p["ref"], RE_REF, "arquivo_invalido")
    achado = next((a for a in _arquivos() if a["ref"] == ref), None)
    if achado is None:
        raise ErroDeRota(404, "arquivo_inexistente")
    nome = livre(p.get("nome", ""), 32, "nome_invalido") or os.path.splitext(achado["nome"])[0][:32]
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida") if p.get("partida") else ""
    novo = str(motor.enviar_arquivo(achado["caminho"], nome, achado["nome"], partida).get("id", ""))
    if not RE_ITEM_VOZ.fullmatch(novo):
        raise ErroDeRota(502, "replay_falhou")
    return ok(item=novo)


ROTAS_LER = {"arquivos": rota_arquivos}
ROTAS_LOCAIS = {"arquivo_enviar": rota_arquivo_enviar}
