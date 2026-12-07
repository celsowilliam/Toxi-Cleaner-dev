"""
Checagem dos links do Google Drive enviados como prova (arquivo ou pasta).

Status:
  - "so_demo"         : só há arquivos .dem (demo de CS)                -> inválido (regra de demo)
  - "sem_permissao"   : o Drive pede permissão de acesso ou redireciona  -> inválido (regra de acesso)
                        para login
  - "outros_arquivos" : há outros arquivos além do demo (áudio, vídeo,  -> não invalida
                        imagem, documento)
  - "indeterminado"   : não deu para avaliar (página vazia, arquivo     -> revisão manual
                        inexistente, pasta sem lista)
  - "ok"              : nada detectado                                  -> sem mudança

Segurança:
  - Usa um navegador NOVO, com perfil temporário: nunca o perfil logado do staff.
  - Downloads são bloqueados; o robô só lê a página (nunca clica em nada).
  - Nunca clica em "Solicitar acesso".
"""
import os
import re
import sys
import tempfile
from modulos.toxi.caminhos import raiz_dados
import time
import unicodedata
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.options import Options as EdgeOptions

HOSTS_DRIVE = ("drive.google.com", "docs.google.com")

PADROES_SEM_PERMISSAO = (
    "solicitar acesso",
    "pedir acesso",
    "request access",
    "voce precisa de permissao",
    "voce precisa de acesso",
    "voce precisa ter acesso",
    "acesso negado",
    "you need access",
    "you need permission",
    "precisa de permissao para",
)

PADROES_INDISPONIVEL = (
    "arquivo solicitado nao existe",
    "o arquivo que voce solicitou nao existe",
    "pagina nao encontrada",
    "o arquivo nao existe",
    "file you requested does not exist",
    "file not found",
)

EXT_DEMO = "dem"
EXT_OUTROS = (
    "mp3", "wav", "ogg", "m4a", "aac", "flac", "opus",
    "mp4", "mov", "mkv", "avi", "webm",
    "png", "jpg", "jpeg", "gif", "webp",
    "pdf", "txt", "doc", "docx", "zip", "rar", "7z",
)

# Linha de lista de pasta que termina com extensão: "nome_do_arquivo.dem"
REGEX_EXT_FIM_DE_LINHA = re.compile(r"\.([a-z0-9]{2,5})$")
# Título de página de arquivo: "nome.dem - Google Drive"
REGEX_EXT_TITULO_ARQUIVO = re.compile(r"\.([a-z0-9]{2,5})\s+-\s+google drive$")


# Antes do print (o link dele é público): esconde a conta do verificador, mascara e-mails e carimba o link testado e a
# hora, porque o print não mostra a barra de endereço. Devolve false se ainda sobrar algo que possa identificar alguém
# (um '@' em qualquer lugar visível, ou um iframe, que o script não enxerga): aí o print não é tirado.
JS_PREPARAR_PRINT = r"""
const email = /[\w.+-]+@[\w-]+(\.[\w-]+)+/g;
document.querySelectorAll("a[href*='SignOutOptions'], a[aria-label*='@'], img[src*='googleusercontent']")
  .forEach(el => { el.style.visibility = 'hidden'; });
const andar = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
while (andar.nextNode()) {
  const no = andar.currentNode;
  no.nodeValue = no.nodeValue.replace(email, 'e-mail oculto');
}
const visivel = el => { const r = el.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
const todos = [...document.querySelectorAll('*')];
const sobrou = document.body.innerText.includes('@')
  || todos.some(el => el.shadowRoot && (el.shadowRoot.textContent || '').includes('@'))
  || todos.some(el => (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') && (el.value || '').includes('@'))
  || todos.some(el => (el.tagName === 'IFRAME' || el.tagName === 'FRAME') && visivel(el));
if (sobrou) { return false; }
const faixa = document.createElement('div');
faixa.textContent = arguments[0];
faixa.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:#000;color:#fff;' +
  'font:14px Arial,sans-serif;padding:8px 12px;word-break:break-all';
document.body.appendChild(faixa);
return true;
"""


def _norm(texto):
    """Minúsculas e sem acentos, para comparar textos de página com segurança."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def eh_link_drive(url):
    try:
        return urlparse(url).hostname in HOSTS_DRIVE
    except ValueError:
        return False


def eh_pasta(url):
    return "/folders/" in url


def extensoes_da_lista(texto):
    """Extensões das linhas da página que terminam em nome de arquivo."""
    exts = []
    for linha in texto.splitlines():
        m = REGEX_EXT_FIM_DE_LINHA.search(_norm(linha.strip()))
        if m:
            exts.append(m.group(1))
    return exts


def decidir_por_extensoes(exts):
    if not exts:
        return "indeterminado", "Não foi possível listar os arquivos do Drive."
    if any(e in EXT_OUTROS for e in exts):
        return "outros_arquivos", "Há outros arquivos além do demo (áudio, vídeo, imagem ou documento)."
    if all(e == EXT_DEMO for e in exts):
        return "so_demo", f"Só há arquivo demo (.dem): {len(exts)} arquivo(s)."
    return "outros_arquivos", "Há arquivos de outro tipo além do demo."


def classificar_pagina(url, titulo, texto):
    """Decide o status a partir da URL final, do título e do texto visível da página."""
    t = _norm(texto)
    titulo_n = _norm(titulo).strip()

    # Google responde 404 para pastas/arquivos sem compartilhamento público (quem não está logado não vê).
    if "erro 404" in titulo_n or "nao foi encontrado neste servidor" in t:
        return "indeterminado", "Link não acessível sem login (o Google responde 404); precisa de revisão manual."
    if _em_tela_de_login(url):
        return "indeterminado", "Sessão Google expirada ou sem login; precisa de revisão manual."
    if any(p in t for p in PADROES_SEM_PERMISSAO) or "acesso negado" in titulo_n:
        return "sem_permissao", "O Drive pediu permissão de acesso."
    if any(p in t for p in PADROES_INDISPONIVEL) or "pagina nao encontrada" in titulo_n:
        return "indeterminado", "Arquivo indisponível no Drive; precisa de revisão manual."
    # Página sem texto legível não pode virar "ok" por falta de informação.
    if len(t.strip()) < 40:
        return "indeterminado", "A página do Drive não carregou o conteúdo para análise."

    if eh_pasta(url):
        return decidir_por_extensoes(extensoes_da_lista(texto))

    m = REGEX_EXT_TITULO_ARQUIVO.search(titulo_n)
    if m:
        return decidir_por_extensoes([m.group(1)])

    return "ok", "Arquivo do Drive sem problemas detectados."


def pasta_base():
    return raiz_dados()


# Perfil SEPARADO do bot e do seu Chrome: só o verificador usa esta conta Google.
PERFIL_DRIVE = os.path.join(pasta_base(), "browser_profile_drive")
URL_MEU_DRIVE = "https://drive.google.com/drive/my-drive"


def criar_navegador_drive(navegador="edge", visivel=False):
    """Navegador com o perfil dedicado do verificador (conta Google autorizada).
    Downloads são bloqueados e o robô só lê páginas."""
    os.makedirs(PERFIL_DRIVE, exist_ok=True)
    if navegador == "chrome":
        opts = ChromeOptions()
        driver_cls = webdriver.Chrome
    else:
        opts = EdgeOptions()
        driver_cls = webdriver.Edge

    opts.add_argument(f"--user-data-dir={PERFIL_DRIVE}")
    opts.add_argument("--profile-directory=Default")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-extensions")
    opts.add_argument("--window-size=1280,900")
    opts.add_argument("--log-level=3")
    if not visivel:
        opts.add_argument("--headless=new")
    # 1 = permitir, 3 = bloquear todos os downloads
    opts.add_experimental_option("prefs", {"download_restrictions": 3})

    driver = driver_cls(options=opts)
    driver.set_page_load_timeout(25)
    return driver


def _texto_pagina(driver, espera=10):
    """Espera o texto da página aparecer e devolve (título, texto)."""
    fim = time.time() + espera
    texto = ""
    while time.time() < fim:
        try:
            texto = driver.find_element("tag name", "body").text
        except Exception:
            texto = ""
        if len(texto.strip()) > 40:
            break
        time.sleep(0.5)
    return driver.title or "", texto


def _em_tela_de_login(url):
    return "accounts.google." in (urlparse(url).hostname or "")


class VerificadorDrive:
    """Abre os links do Drive com a conta autorizada, reaproveitando o navegador entre os reports."""

    def __init__(self, navegador="edge"):
        self.navegador = navegador
        self._driver = None
        self.sessao_ok = None

    def _garantir_sessao(self):
        """Confere, uma vez por execução, se a conta do verificador está logada."""
        if self._driver is None:
            self._driver = criar_navegador_drive(self.navegador)
        if self.sessao_ok is None:
            self._driver.get(URL_MEU_DRIVE)
            _, texto = _texto_pagina(self._driver)
            self.sessao_ok = (not _em_tela_de_login(self._driver.current_url)) and len(texto.strip()) > 40
        return self.sessao_ok

    def _capturar_print(self, url):
        """Caminho do print da página aberta, ou None. Quem pediu o print apaga o arquivo."""
        descritor, caminho = tempfile.mkstemp(prefix="sem_acesso_", suffix=".png")
        os.close(descritor)
        try:
            carimbo = f"ToxiCleaner | {time.strftime('%d/%m/%Y %H:%M:%S')} | {url}"
            if self._driver.execute_script(JS_PREPARAR_PRINT, carimbo) is True and self._driver.save_screenshot(caminho):
                return caminho
        except Exception:
            pass
        try:
            os.remove(caminho)
        except OSError:
            pass
        return None

    def verificar(self, url, capturar=False):
        """Com `capturar`, um link sem permissão volta com o caminho do print em 'print' (None se o print falhar)."""
        if not eh_link_drive(url):
            return {"link": url, "status": "ok", "motivo": "Não é link do Drive."}
        try:
            if not self._garantir_sessao():
                return {"link": url, "status": "indeterminado",
                        "motivo": "Conta Google do verificador não está logada (rode: python -m bot.drive_check --login)."}
            self._driver.get(url)
            titulo, texto = _texto_pagina(self._driver)
            status, motivo = classificar_pagina(self._driver.current_url, titulo, texto)
            if capturar and status == "sem_permissao":
                return {"link": url, "status": status, "motivo": motivo, "print": self._capturar_print(url)}
        except Exception as e:
            status, motivo = "indeterminado", f"Erro ao abrir o link do Drive: {e}"
        return {"link": url, "status": status, "motivo": motivo}

    def fechar(self):
        # O perfil fica salvo em PERFIL_DRIVE para as próximas execuções.
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None


def modo_login(navegador="edge", espera_max=900):
    """Abre uma janela visível para VOCÊ fazer o login na conta Google. A senha nunca passa pelo robô."""
    driver = criar_navegador_drive(navegador, visivel=True)
    try:
        driver.get(URL_MEU_DRIVE)
        print("Janela aberta. Faça o login no Google nessa janela. Aguardando...", flush=True)
        fim = time.time() + espera_max
        logado = False
        while time.time() < fim:
            time.sleep(4)
            try:
                if not _em_tela_de_login(driver.current_url) and "drive.google.com" in driver.current_url:
                    texto = driver.find_element("tag name", "body").text
                    if len(texto.strip()) > 40:
                        logado = True
                        break
            except Exception:
                pass
        print("LOGADO" if logado else "NAO_LOGADO_NO_TEMPO", flush=True)
        return logado
    finally:
        driver.quit()


if __name__ == "__main__":
    # Login da conta do verificador (uma vez):   python -m bot.drive_check --login
    # Calibrar um link:                           python -m bot.drive_check <url> [edge|chrome]
    if len(sys.argv) >= 2 and sys.argv[1] == "--login":
        modo_login(sys.argv[2] if len(sys.argv) > 2 else "edge")
        sys.exit(0)
    if len(sys.argv) < 2:
        print("Uso: python -m bot.drive_check --login | <url> [edge|chrome]")
        sys.exit(1)
    verificador = VerificadorDrive(sys.argv[2] if len(sys.argv) > 2 else "edge")
    try:
        print(verificador.verificar(sys.argv[1]))
    finally:
        verificador.fechar()
