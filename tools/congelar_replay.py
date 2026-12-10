"""Congela o Replay GC numa pasta `replay_exe` dentro do pacote do app único (só no BUILD; nada disto roda no app).

Uso: python tools/congelar_replay.py <pasta do Replay GC> <pasta destino> <ffmpeg.exe> [workpath]
Roda com o Python que tem as dependências do Replay (demoparser2, pyarrow, polars, pandas, numpy, av, websocket-client) e o PyInstaller.
Fica de fora de propósito: Whisper local, awpy, anthropic, torch. O ffmpeg.exe vai ao lado do ReplayGC.exe.
Só entram os .py da raiz do Replay (menos os de build/atalho/painel) e a pasta replay_modelo; nunca dados, perfil ou chave."""
import glob
import os
import shutil
import subprocess
import sys

FORA = {"replay_congelado.py", "gerar_exe.py", "iniciar_replay.py", "painel_time.py"}


def main(replay: str, destino: str, ffmpeg: str, trabalho: str) -> int:
    if not os.path.isfile(os.path.join(replay, "replay_congelado.py")) or not os.path.isfile(ffmpeg):
        print("ERRO: pasta do Replay sem replay_congelado.py ou ffmpeg.exe não encontrado")
        return 1
    mods = [os.path.splitext(os.path.basename(f))[0] for f in sorted(glob.glob(os.path.join(glob.escape(replay), "*.py")))
            if os.path.basename(f) not in FORA]
    pasta_saida = os.path.join(trabalho, "replay_saida")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--noconsole", "--name", "ReplayGC",
           "--distpath", pasta_saida, "--workpath", os.path.join(trabalho, "replay_work"), "--specpath", os.path.join(trabalho, "replay_work"),
           "--paths", replay, "--add-data", os.path.join(replay, "replay_modelo") + ";replay_modelo"]
    for m in ("faster_whisper", "ctranslate2", "awpy", "anthropic", "torch", "tkinter", "matplotlib", "scipy", "IPython"):
        cmd += ["--exclude-module", m]
    for m in mods:
        cmd += ["--hidden-import", m]
    for m in ("demoparser2", "pyarrow", "polars", "pandas"):
        cmd += ["--collect-all", m]
    cmd.append(os.path.join(replay, "replay_congelado.py"))
    if subprocess.run(cmd).returncode != 0:
        print("ERRO: PyInstaller do Replay falhou")
        return 1
    origem = os.path.join(pasta_saida, "ReplayGC")
    if os.path.isdir(destino):
        shutil.rmtree(destino)
    shutil.copytree(origem, destino)
    for raiz, pastas, _ in os.walk(destino):          # testes das bibliotecas: peso morto (nada importa deles)
        for nome in list(pastas):
            if nome == "tests" and os.path.basename(raiz) in ("pandas", "pyarrow", "polars", "numpy", "core", "_testing", "io"):
                shutil.rmtree(os.path.join(raiz, nome), ignore_errors=True)
                pastas.remove(nome)
    shutil.copy2(ffmpeg, os.path.join(destino, "ffmpeg.exe"))
    print("Replay congelado em", destino)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit("uso: congelar_replay.py <pasta do Replay> <destino> <ffmpeg.exe> [workpath]")
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "build"))
