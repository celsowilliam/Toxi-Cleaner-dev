"""Caminhos do módulo ToxiCleaner, independentes do diretório de trabalho (cwd).

Os dados do usuário (config.json, preferencias_user.json, logs/, resumos/, perfis de
navegador) ficam na RAIZ do projeto, ao lado do executável quando empacotado. A raiz é a
pasta que contém `app/` e `modulos/`; mover os fontes de lugar não muda onde os dados ficam.
"""
import os
import sys

# modulos/toxi/caminhos.py -> raiz = duas pastas acima de modulos/
RAIZ_PROJETO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


_pasta_fixa = None


def definir_raiz_dados(pasta):
    """Só o executável do app único usa: os dados ficam na pasta do Clássico, indicada por um arquivo ao lado do .exe."""
    global _pasta_fixa
    _pasta_fixa = pasta


def raiz_dados():
    """Pasta dos dados: ao lado do .exe (PyInstaller) ou a raiz do projeto (rodando o .py)."""
    if _pasta_fixa:
        return _pasta_fixa
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return RAIZ_PROJETO


def abrir_pasta(caminho):
    """Abre a pasta no Explorer (cria se não existir). Devolve (ok, texto): nunca levanta."""
    try:
        os.makedirs(caminho, exist_ok=True)
        os.startfile(caminho)   # só existe no Windows
        return True, caminho
    except Exception as e:
        return False, f"{caminho} ({type(e).__name__})"


def recurso(nome):
    """Caminho de um arquivo de dados: o da pasta de dados (editável) ou, no .exe, o embutido."""
    externo = os.path.join(raiz_dados(), nome)
    if os.path.exists(externo):
        return externo
    embutido = os.path.join(getattr(sys, "_MEIPASS", RAIZ_PROJETO), nome)
    return embutido if os.path.exists(embutido) else externo
