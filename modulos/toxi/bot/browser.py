import os
import sys
from modulos.toxi.caminhos import raiz_dados
import subprocess
from selenium import webdriver
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions


def _encerrar_do_perfil(nome_processo, perfil):
    """Encerra só os processos cujo perfil (--user-data-dir) é o do bot. O navegador do usuário não é tocado."""
    trecho = perfil.replace("'", "''")
    comando = (
        f"Get-CimInstance Win32_Process -Filter \"Name='{nome_processo}'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{trecho}*' }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True)


def _limpar_processos_trava(navegador, perfil):
    """Mata drivers e navegadores órfãos do bot que travam a pasta de perfil."""
    try:
        if navegador == "edge":
            subprocess.run("taskkill /F /IM msedgedriver.exe /T", shell=True, capture_output=True)
            _encerrar_do_perfil("msedge.exe", perfil)
        elif navegador == "chrome":
            subprocess.run("taskkill /F /IM chromedriver.exe /T", shell=True, capture_output=True)
            _encerrar_do_perfil("chrome.exe", perfil)
    except Exception:
        pass


def _base_dir():
    """Funciona tanto rodando o .py quanto rodando o .exe empacotado (PyInstaller)."""
    return raiz_dados()


def _profile_path(config):
    path = os.path.join(_base_dir(), config["pasta_perfil_navegador"])
    os.makedirs(path, exist_ok=True)
    return path


ULTIMO_ERRO = ""   # motivo da última falha ao abrir o navegador (traceback), para o log do robô


def abrir_navegador(navegador, config, headless=False):
    navegador = navegador.lower().strip()
    
    # 🧹 LIMPEZA AUTOMÁTICA: Limpa processos presos antes de tentar instanciar
    perfil = _profile_path(config)
    _limpar_processos_trava(navegador, perfil)

    try:
        if navegador == "edge":
            opts = EdgeOptions()
            opts.add_argument(f"--user-data-dir={perfil}")
            opts.add_argument("--profile-directory=Default")
            
            # 🛡️ Proteções essenciais contra crash
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--disable-software-rasterizer")
            opts.add_argument("--disable-extensions")
            opts.add_argument("--remote-allow-origins=*")
            
            # 🕵️ EVASÃO ANTI-CLOUDFLARE
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_experimental_option("useAutomationExtension", False)
            
            if headless:
                opts.add_argument("--headless=new")
                opts.add_argument("--window-size=1920,1080")
                opts.add_argument("--remote-debugging-pipe")
                opts.add_argument("--disable-crash-reporter")
                opts.add_argument("--disable-in-process-stack-traces")
                opts.add_argument("--log-level=3")
                
            driver = webdriver.Edge(options=opts)
            
            try:
                driver.execute_cdp_cmd(
                    "Page.addScriptToEvaluateOnNewDocument",
                    {
                        "source": """
                            Object.defineProperty(navigator, 'webdriver', {
                                get: () => undefined
                            })
                        """
                    },
                )
            except Exception:
                pass

            if not headless:
                try:
                    driver.maximize_window()
                except Exception:
                    pass

            return driver  # 🚨 RETORNO ESSENCIAL DO EDGE

        elif navegador == "chrome":
            opts = ChromeOptions()
            opts.add_argument(f"--user-data-dir={perfil}")
            opts.add_argument("--profile-directory=Default")
            
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--disable-software-rasterizer")
            opts.add_argument("--disable-extensions")
            opts.add_argument("--remote-allow-origins=*")
            
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_experimental_option("useAutomationExtension", False)
            
            if headless:
                opts.add_argument("--headless=new")
                opts.add_argument("--window-size=1920,1080")
                opts.add_argument("--remote-debugging-pipe")
                opts.add_argument("--disable-crash-reporter")
                opts.add_argument("--disable-in-process-stack-traces")
                opts.add_argument("--log-level=3")
                
            driver = webdriver.Chrome(options=opts)
            
            try:
                driver.execute_cdp_cmd(
                    "Page.addScriptToEvaluateOnNewDocument",
                    {
                        "source": """
                            Object.defineProperty(navigator, 'webdriver', {
                                get: () => undefined
                            })
                        """
                    },
                )
            except Exception:
                pass

            if not headless:
                try:
                    driver.maximize_window()
                except Exception:
                    pass

            return driver  # 🚨 RETORNO ESSENCIAL DO CHROME

        elif navegador == "firefox":
            opts = FirefoxOptions()
            opts.add_argument("-profile")
            opts.add_argument(perfil)
            
            opts.set_preference("dom.webdriver.enabled", False)
            opts.set_preference("useAutomationExtension", False)
            
            if headless:
                opts.add_argument("--headless")
                opts.add_argument("--window-size=1920,1080")

            driver = webdriver.Firefox(options=opts)

            if not headless:
                try:
                    driver.maximize_window()
                except Exception:
                    pass

            return driver  # 🚨 RETORNO ESSENCIAL DO FIREFOX

        else:
            raise ValueError(f"Navegador não suportado: {navegador}")

    except Exception as e:
        global ULTIMO_ERRO
        import traceback
        ULTIMO_ERRO = traceback.format_exc()
        print(f"Erro crítico ao abrir navegador: {e}")
        return None