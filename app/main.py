"""
Ponto de entrada do app unificado (uma janela, dois módulos).

Uso: `python app/main.py` de QUALQUER diretório. Rollback: `python app/main.py --toxi` abre só o
ToxiCleaner (janela própria, como antes). `--diagnostico` não abre janela: carrega os módulos,
confere as bibliotecas e grava `diagnostico.txt` ao lado do app/.exe (útil no .exe, que não tem
console). A raiz do projeto entra no sys.path aqui, então `modulos.*`, `app.*` e `credenciais`
(opcional, ignorado no git) resolvem sem depender do cwd.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import flet as ft  # noqa: E402

from toxigarga_core.seguranca import instalar_mascara  # noqa: E402

instalar_mascara()   # segredos nunca chegam aos arquivos de log (cobre os handlers já criados)

from app import sem_console  # noqa: E402

sem_console.instalar()   # nenhum cmd/terminal aparece (processos filhos nascem sem janela)


def _identidade_windows():
    """Agrupa janela e barra de tarefas sob a identidade do app (não sob o python.exe) e usa o ícone dele."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ToxiCleaner.GamersClub.App")
    except Exception:
        pass  # fora do Windows ou sem permissão: só perde o agrupamento


def _pasta_assets():
    from app import tema
    from modulos.toxi.caminhos import recurso
    return recurso(tema.PASTA_ASSETS)


def _alvo():
    if "--toxi" in sys.argv:
        from modulos.toxi.toxi_flet import main as main_toxi
        return main_toxi
    from app.shell import main as main_unificado
    return main_unificado


def _com_mascara(alvo):
    """Reaplica a máscara depois que o módulo montou a interface (o Garga cria o FileHandler ao abrir)."""
    def _executar(page):
        try:
            return alvo(page)
        finally:
            instalar_mascara()
    return _executar


def _diagnostico() -> int:
    """Carrega cada módulo com uma página falsa e registra o resultado em diagnostico.txt."""
    import importlib
    import traceback
    from unittest.mock import MagicMock

    from app import tema
    from app.contexto import Contexto
    from app.shell import carregar_visoes
    from modulos.toxi.caminhos import raiz_dados

    linhas = [f"{tema.NOME_APP} v{tema.VERSAO_APP} (congelado: {getattr(sys, 'frozen', False)})"]
    falhas = 0
    for lib in ("flet", "selenium", "playwright", "supabase", "gspread", "google.genai",
                "google_auth_oauthlib", "dotenv", "requests", "cryptography", "plyer"):
        try:
            importlib.import_module(lib)
            linhas.append(f"[ok]    biblioteca {lib}")
        except Exception as e:
            falhas += 1
            linhas.append(f"[ERRO]  biblioteca {lib}: {type(e).__name__}: {e}")
    try:
        page = MagicMock()
        page.width, page.height = 1400, 900
        for chave, info in carregar_visoes(page, Contexto()).items():
            if info["erro"]:
                falhas += 1
                linhas.append(f"[ERRO]  módulo {chave}: {info['erro']}")
            else:
                ids = ", ".join(v.id for v in info["visoes"])
                linhas.append(f"[ok]    módulo {chave}: {len(info['visoes'])} visões ({ids})")
    except Exception:
        falhas += 1
        linhas.append("[ERRO]  falha ao carregar módulos:\n" + traceback.format_exc())
    linhas.append("RESULTADO: " + ("FALHAS" if falhas else "OK"))
    texto = "\n".join(linhas)
    try:
        with open(os.path.join(raiz_dados(), "diagnostico.txt"), "w", encoding="utf-8") as f:
            f.write(texto + "\n")
    except OSError:
        pass
    try:
        print(texto)
    except Exception:
        pass
    return 1 if falhas else 0


if __name__ == "__main__":
    if "--diagnostico" in sys.argv:
        code = _diagnostico()
        sys.stdout.flush() if sys.stdout else None
        os._exit(code)  # encerra mesmo com threads de fundo criadas pelas visões
    _identidade_windows()
    ft.app(target=_com_mascara(_alvo()), assets_dir=_pasta_assets())
