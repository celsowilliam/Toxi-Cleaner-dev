"""
GC - ToxiCleaner NextGen (Flet Enterprise Edition)
Design UX Alinhado, Nomes de Parâmetros Corrigidos (snake_case).
"""
from selenium.common.exceptions import TimeoutException
import os
import sys
import webbrowser
import json
import queue
import threading
import time
import traceback
from datetime import datetime
import flet as ft

try:
    import requests
except ImportError:
    requests = None

try:
    from plyer import notification
    import winsound
except ImportError:
    notification = None

try:
    from credenciais import FIREBASE_URL, FIREBASE_SECRET
except ImportError:
    FIREBASE_URL = ""
    FIREBASE_SECRET = ""

# Raiz do projeto no path: permite `modulos.*` e `credenciais` de qualquer cwd.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
try:
    from modulos.toxi.bot import browser, scraper, evidence, actions, storage, drive_check, relatorio
except ImportError:
    pass

from app import tema
from modulos.toxi.caminhos import raiz_dados, recurso
from modulos.toxi.bot.duplicados import ordenar_crescente
from modulos.toxi.bot.runlog import FilaComRegistro, LogExecucao
from modulos.toxi.resumo import texto_parada
from toxigarga_core.acoes import classico, resolvido

VERSAO_ATUAL = "2.0"


def _motivo_leitura(erro) -> str:
    """Texto do motivo de uma falha de leitura: a mensagem própria do robô (report indisponível, não carregou) ou só o tipo."""
    from modulos.toxi.bot.scraper import ErroAbrirReport
    if isinstance(erro, ErroAbrirReport):
        return str(erro).split(" (")[0].replace("Message: ", "")
    return type(erro).__name__

def _antes_de_qualquer_clique(erro) -> bool:
    """Pode repetir o Inválido? Só se `actions` garante que nada foi clicado e não é uma recusa de verdade. Na dúvida, não."""
    from modulos.toxi.bot.actions import SemNumeroDoReport
    if getattr(erro, "houve_clique", True) or isinstance(erro, (classico.Recusado, SemNumeroDoReport)):
        return False
    return not (isinstance(erro, resolvido.NaoPendente) and getattr(erro, "motivo", "") == resolvido.RESOLVIDO)


def _motivo_cancelamento(erro) -> str:
    """Por que o Inválido não foi gravado: o tipo e a 1ª linha da mensagem (o Selenium anexa a pilha depois)."""
    linhas = str(erro).replace("Message: ", "").strip().splitlines()
    return f"{type(erro).__name__}: {linhas[0][:150]}" if linhas else type(erro).__name__


# ==========================================
# PALETA GARGA INTEL (preto e cinza; cor só onde indica estado)
# ==========================================
BG_BASE = tema.BG_BASE
BG_SURFACE = tema.BG_SURFACE
BG_INPUT = tema.BG_INPUT
BG_CARD = tema.BG_CARD
BORDER_COLOR = tema.BORDER_COLOR
COR_HOVER = tema.COR_HOVER
COLOR_BRAND = "#d4d4d4"
COLOR_SUCCESS = "#9fd3b0"
COLOR_DANGER = "#e07070"
COLOR_WARN = "#e0c27a"
COLOR_SMURF = "#b8a7d1"
TEXT_MAIN = "#fafafa"
TEXT_MUTED = tema.TEXT_MUTED
BORDER_HOVER = tema.BORDER_HOVER
COLOR_PRIMARY_BTN = "#e5e5e5"

# ==========================================
# BACKEND CORE (FUNÇÕES E BOT WORKER)
# ==========================================
def pasta_do_exe():
    return raiz_dados()

def base_dir(): return pasta_do_exe()

def carregar_preferencias_usuario():
    caminho = os.path.join(pasta_do_exe(), "preferencias_user.json")
    if os.path.exists(caminho):
        try:
            with open(caminho, "r", encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return {}

def salvar_preferencias_usuario(dados):
    caminho = os.path.join(pasta_do_exe(), "preferencias_user.json")
    try:
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    except Exception: pass

def carregar_config(fila_log=None):
    if requests is not None:
        url_config_nuvem = "https://raw.githubusercontent.com/celsowilliam/Toxi-Cleaner/refs/heads/master/config.json"
        try:
            r = requests.get(url_config_nuvem, timeout=4)
            if r.status_code == 200:
                if fila_log: fila_log.put(("log", "☁️ Regras carregadas da NUVEM!"))
                return r.json()
        except: pass
    caminho_local = recurso("config.json")
    if os.path.exists(caminho_local):
        with open(caminho_local, "r", encoding="utf-8") as f: return json.load(f)
    return {"whitelist_dominios": [], "blacklist_padroes": []}

def disparar_notificacao(titulo, mensagem):
    if notification:
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            notification.notify(title=titulo, message=mensagem, app_name="ToxiCleaner", timeout=5)
        except: pass

class BotWorker(threading.Thread):
    def __init__(self, config, staff_nome, staff_inicial, data_str, navegador, modo_automatico, quantidade_maxima, fila_eventos, headless=False, zona_teste=False, modo="limpar"):
        super().__init__(daemon=True)
        self.config = config
        self.staff_nome = staff_nome
        self.staff_inicial = staff_inicial
        self.data_str = data_str
        self.navegador = navegador
        self.modo_automatico = modo_automatico
        self.quantidade_maxima = quantidade_maxima
        self._runlog = LogExecucao(self._pasta_logs(config))
        self.fila = FilaComRegistro(fila_eventos, self._runlog)  # cada evento vira uma linha em logs/execucao_*.log
        self.headless = headless
        self.zona_teste = zona_teste
        self._ctx_arquivo = {}   # report -> (dados lidos, texto da página): vira o arquivo permanente ao tratar o report
        self.modo = modo  # "limpar" (fluxo atual) ou "analisar" (só lê/lista: não invalida nem grava nada)
        self.navegador_instance = None  
        self._parar = threading.Event()
        self._pausar = threading.Event()
        self._pausar.set()
        self._drive = None

    @staticmethod
    def _pasta_logs(config):
        try:
            from modulos.toxi.bot import storage as _st
            return os.path.dirname(_st._log_path(config))
        except Exception:
            return os.path.join(raiz_dados(), "logs")

    _porque = ""            # por que o robô não decidiu: vira a etiqueta da revisão manual
    _erro_da_rodada = None
    _tentou_gravar = False  # depois da 1ª tentativa, queda da rodada nunca afirma que nada foi gravado
    EXIGE_NOTIFICAR = False  # só o app novo: sem notificar, não salva (decisão do Celso)
    TENTATIVAS = 1          # o app novo repete (3); aqui uma vez, como sempre foi
    PAUSA_REPETIR = 3

    def _tentar(self, fazer, pode_repetir=lambda e: True):
        """Repete `fazer` em falha passageira. Quem grava só repete se nada foi clicado (`pode_repetir`)."""
        for n in range(1, self.TENTATIVAS + 1):
            try:
                return fazer()
            except Exception as e:
                if n == self.TENTATIVAS or self._parar.is_set() or not pode_repetir(e):
                    raise
                self.log(f"Falha passageira ({type(e).__name__}); tentando de novo ({n}/{self.TENTATIVAS - 1}).")
                time.sleep(self.PAUSA_REPETIR)

    def _motivo(self, erro, passo) -> str:
        if passo == "ler":
            return f"Erro ao ler: {_motivo_leitura(erro)}"
        if passo == "gravar":
            return f"Erro ao gravar: {_motivo_leitura(erro)}"
        return _motivo_cancelamento(erro) if passo == "outro" else str(erro)

    def parar(self):
        self._parar.set()
        self._pausar.set()

    def pausar(self): self._pausar.clear()
    def retomar(self): self._pausar.set()
    def log(self, msg): self.fila.put(("log", msg))

    def pedir_ok_manual(self, report_id):
        evento = threading.Event()
        resposta = {}
        self.fila.put(("pedir_ok_manual", report_id, evento, resposta))
        evento.wait()
        return resposta.get("ok", False)

    def emitir_resultado(self, numero, status, texto_provas, resumo_desc, id_partida, nick_reportado, id_original, categoria=""):
        self.fila.put(("resultado", numero, status, texto_provas, resumo_desc, id_partida, nick_reportado, id_original))
        ctx_dados, ctx_corpo = self._ctx_arquivo.pop(numero, (None, ""))
        if self._porque and not self.zona_teste:      # na análise quem usa é o card
            ctx_dados, self._porque = {**(ctx_dados or {}), "porque_revisao": self._porque}, ""
        if self.zona_teste:
            return
        try:
            storage.registrar(
                self.config, numero, self.data_str, self.staff_inicial, categoria or status,
                resumo_desc, evidence.extrair_links(texto_provas),
            )
        except Exception as e:
            self.log(f"⚠️ Não foi possível gravar o histórico do report #{numero}: {e}")
        try:   # arquivo permanente: o report fica salvo COM os dados (reportante, descrição, provas, texto da página)
            from modulos.toxi.bot import arquivo_reports
            arquivo_reports.salvar(self.config, arquivo_reports.montar_registro(
                numero, categoria or status, categoria, resumo_desc, evidence.extrair_links(texto_provas), self.data_str,
                self.staff_inicial, ctx_dados, ctx_corpo))
        except Exception as e:
            self.log(f"⚠️ Não foi possível salvar o report #{numero} no arquivo: {e}")
        try:   # a equipe vê este report quase na hora (envio em segundo plano; nunca segura o robô)
            from modulos.toxi import reports_equipe
            reports_equipe.avisar()
        except Exception:
            pass

    def _assentar_apos_salvar(self, driver, scraper):
        """Depois de Salvar a GC volta uma página no histórico. Ir para a lista faz essa volta cair nela, e não no report
        seguinte (sem isso o robô leu e gravou em reports errados)."""
        try:
            scraper.ir_para_pendentes(driver, self.config)
        except Exception as e:
            self.log(f"⚠ Não voltei à lista depois de salvar: {type(e).__name__}. O próximo report é conferido ao abrir.")

    def _racismo_sem_prova(self, numero, dados):
        """Guarda o número do report e a partida para a fila de checagem manual (só dados de caso, sem texto do jogador)."""
        import json, os
        try:
            from modulos.toxi.caminhos import raiz_dados
            caminho = os.path.join(str(raiz_dados()), "racismo_sem_prova.json")
            try:
                with open(caminho, encoding="utf-8") as f:
                    lista = json.load(f)
            except (OSError, ValueError):
                lista = []
            if not any(x.get("numero") == str(numero) for x in lista):
                lista.append({"numero": str(numero), "partida": str(dados.get("id_partida", "")),
                              "reportado": str(dados.get("id_reportado", "")), "checado": False})
                with open(caminho, "w", encoding="utf-8") as f:
                    json.dump(lista, f, ensure_ascii=False)
        except Exception as e:
            self.log(f"Report #{numero}: não consegui guardar na fila de racismo ({type(e).__name__}).")

    def _emitir_para_analisar(self, numero, dados, scraper, driver):
        """Modo Analisar: o card leva só os dados lidos do report (sem palpite do robô)."""
        from modulos.toxi import analise_report
        extraidos = analise_report.extrair_dados_report(scraper.texto_corpo(driver))
        self.fila.put(("dados_report", numero, extraidos))
        self.fila.put(("resultado", numero, "Para analisar", dados.get("texto_provas", ""), dados.get("resumo_desc", ""),
                       dados.get("id_partida", ""), dados.get("nick_reportado", ""), dados.get("id_original")))

    def _avaliar_drive(self, texto_provas, resultado, numero, com_print=False):
        """Checa todos os links do Drive da prova. Demo de 1 slide e sem permissão viram inválido. Com `com_print`, sem
        permissão só invalida se o print subir: sem a prova, vai para revisão manual."""
        links = [l for l in evidence.extrair_links(texto_provas) if drive_check.eh_link_drive(l)]
        if not links:
            return resultado

        if self._drive is None:
            self._drive = drive_check.VerificadorDrive(self.navegador)
        self.log(f"Report #{numero}: verificando {len(links)} link(s) do Drive...")
        avaliacoes = [self._drive.verificar(l, capturar=com_print) for l in links]
        for a in avaliacoes:
            self.log(f"Report #{numero}: Drive -> {a['status']} ({a['motivo']})")

        reprovados = [a for a in avaliacoes if a["status"] in ("so_demo", "sem_permissao")]
        sem_acesso = bool(reprovados) and reprovados[0]["status"] == "sem_permissao"
        link_print = self._enviar_print_sem_acesso(avaliacoes, numero, enviar=sem_acesso) if com_print else None
        if reprovados:
            if sem_acesso and com_print and not link_print:
                return {"status": "ambiguo", "motivo": "Link do Drive sem acesso, mas o print não foi enviado."}
            categoria = "Link sem acesso" if sem_acesso else "Link inválido"
            return {"status": "invalido", "motivo": reprovados[0]["motivo"], "categoria": categoria,
                    "link_print": link_print}
        if any(a["status"] == "indeterminado" for a in avaliacoes):
            return {"status": "ambiguo", "motivo": "Link do Drive não pôde ser verificado automaticamente."}
        return resultado

    def _enviar_print_sem_acesso(self, avaliacoes, numero, enviar=True):
        """Sobe o print do primeiro link sem acesso e apaga os arquivos locais. Devolve o link, ou None se não conseguir.
        Sem `enviar`, só apaga: o link do print é público e não deve existir se o comentário não for usá-lo."""
        caminhos = [a["print"] for a in avaliacoes if a.get("print")]
        try:
            if not caminhos or not enviar:
                return None
            from modulos.garga.core import _enviar_drive
            link = _enviar_drive(caminhos[0], interativo=False)
            self.log(f"Report #{numero}: print do Drive sem acesso enviado.")
            return link
        except Exception as e:
            self.log(f"⚠ Report #{numero}: print do Drive sem acesso não foi enviado ({type(e).__name__}).")
            return None
        finally:
            for caminho in caminhos:
                try:
                    os.remove(caminho)
                except OSError:
                    pass

    def _fechar_drive(self):
        if self._drive is not None:
            self._drive.fechar()
            self._drive = None

    def _aguardar_login(self, driver, browser, scraper):
        """Sem sessão: abre a janela do navegador, espera o login (sem clique) e volta ao modo fantasma."""
        if self.headless:
            driver.quit()
            driver = browser.abrir_navegador(self.navegador, self.config, headless=False)
            self.navegador_instance = driver
        self.log("⚠ Sessão não encontrada. Faça o login na janela do navegador; o robô continua sozinho.")
        self.fila.put(("login_necessario",))
        self.fila.put(("notificar", "Login necessário", "Faça o login na janela do navegador."))

        while not self._parar.is_set():
            time.sleep(2)
            try:
                # Enquanto o formulário de senha estiver na tela, ou a janela estiver no Google/Steam (incluindo a
                # tela "verifique no celular", sem campo de senha), não navega: o staff está no meio do login.
                formulario_aberto = (bool(driver.find_elements("css selector", "input[type='password']"))
                                     or scraper.login_em_andamento(driver.current_url, self.config["url_pendentes"]))
            except Exception:
                formulario_aberto = True
            if not formulario_aberto and scraper.esta_logado(driver, self.config, timeout=6):
                break
        if self._parar.is_set():
            return None

        self.fila.put(("login_ok",))
        if self.headless:
            driver.quit()
            driver = browser.abrir_navegador(self.navegador, self.config, headless=True)
            self.navegador_instance = driver
        return driver

    def _consultar_ia(self, scraper, numero, descricao):
        return scraper.consultar_ia_report(descricao)

    def run(self):
        try:
            from modulos.toxi.bot import browser, scraper, evidence, actions
        except ImportError:
            self.log("❌ Módulos do Bot não encontrados na pasta!")
            self.fila.put(("fim", 0, 0))
            return
            
        driver = None
        total_processados = 0
        reports = []
        encontrados_dia = 0
        motivo_parada = ""
        self._runlog.abrir()
        self._runlog.escrever(f"inicio | data={self.data_str} | modo={'automatico' if self.modo_automatico else 'manual'} "
                              f"| qtd_max={self.quantidade_maxima or 'todos'} | navegador={self.navegador} "
                              f"| staff={self.staff_inicial}" + (" | acao=analisar" if self.modo == "analisar" else "")
                              + (" | teste=1" if self.zona_teste else ""))
        actions.MEMORIA_REPORTS_VISTOS.clear()
        scraper.limpar_memoria_duplicados()  # a memória de duplicados não dura entre rodadas
        
        try:
            msg_head = "(Modo Fantasma 👻)" if self.headless else ""
            if self.zona_teste: self.log("🧪 ZONA DE TESTE ATIVA.")
            
            self.log(f"Iniciando abertura do {self.navegador} {msg_head}...")
            for _ in range(self.TENTATIVAS):
                driver = browser.abrir_navegador(self.navegador, self.config, headless=self.headless)
                if driver is not None:
                    break
                time.sleep(self.PAUSA_REPETIR)
            self.navegador_instance = driver
            if driver is None:   # abrir_navegador engole a falha e devolve None: sem isto o erro aparecia como "'NoneType'.get"
                motivo = getattr(browser, "ULTIMO_ERRO", "") or "motivo desconhecido"
                self.log(f"❌ ERRO CRÍTICO: não foi possível abrir o navegador ({self.navegador}). "
                         f"Feche janelas do robô presas e tente de novo.\n{motivo}")
                self.fila.put(("notificar", "Erro Crítico", "Não consegui abrir o navegador. Olhe o log!"))
                self.fila.put(("fim", 0, 0, "erro"))
                return

            self.log("Verificando status de login na Gamers Club...")
            if not scraper.esta_logado(driver, self.config, timeout=6):
                driver = self._aguardar_login(driver, browser, scraper)
                if driver is None:
                    self.fila.put(("fim", 0, 0))
                    return

            self.log("Acessando reports pendentes...")
            def listar():
                scraper.ir_para_pendentes(driver, self.config)
                self.log(f"Buscando reports do dia {self.data_str}...")
                return scraper.listar_reports_do_dia(driver, self.data_str)

            reports, diag = self._tentar(listar)
            self.log(f"Listagem: {len(reports)} report(s) do dia {self.data_str} "
                     f"({diag.get('linhas_do_dia_na_tabela', len(reports))} linha(s) do dia na tabela, "
                     f"{diag.get('scrolls_realizados', 0)} scroll(s)).")
            if diag.get("divergencia"):
                self.log(f"⚠ Listagem: {diag['divergencia']}")
            reports = ordenar_crescente(reports)  # o original (menor número) vem antes dos duplicados
            if not reports:
                self.log(f"⚠ Nenhum report pendente para a data {self.data_str}.")
                self.fila.put(("fim", 0, 0))
                return
            encontrados_dia = len(reports)
            if self.quantidade_maxima and len(reports) > self.quantidade_maxima:
                reports = reports[: self.quantidade_maxima]

            self.fila.put(("total_encontrado", len(reports), encontrados_dia))

            for index, numero in enumerate(reports):
                if self._parar.is_set(): 
                    self.log("🛑 Leitura interrompida pelo usuário.")
                    motivo_parada = "parada pelo usuário"
                    break
                    
                if not self._pausar.is_set():
                    self.log("⏸️ Bot pausado...")
                    self._pausar.wait()
                    if self._parar.is_set():
                        motivo_parada = "parada pelo usuário"
                        break
                    self.log("▶️ Bot retomado!")

                self.log(f"--- Abrindo report #{numero} ---")
                self.fila.put(("processando", numero))   # a lista mostra "limpando…" embaixo dos já limpos
                def ler():
                    nonlocal driver
                    try:
                        scraper.abrir_report_por_id(driver, self.config, numero)
                    except TimeoutException:
                        if scraper.esta_logado(driver, self.config, timeout=6):
                            raise
                        # a sessão da GC caiu no meio da rodada (a página vira o login): pede o login e refaz ESTE report,
                        # em vez de marcar todos os seguintes como "Erro de leitura"
                        self.log("⚠ A sessão da GC caiu no meio da leitura. Faça o login na janela do navegador; o robô continua sozinho.")
                        driver = self._aguardar_login(driver, browser, scraper)
                        if driver is None:
                            return None
                        scraper.abrir_report_por_id(driver, self.config, numero)
                    try:
                        return scraper.ler_report_atual(driver, report_id=numero)
                    except scraper.ReportTrocado:   # a página mudou sozinha depois de abrir: reabre uma vez
                        scraper.abrir_report_por_id(driver, self.config, numero)
                        return scraper.ler_report_atual(driver, report_id=numero)

                try:
                    dados = self._tentar(ler)
                    if dados is None:
                        motivo_parada = "parada pelo usuário"
                        break
                    if self.modo == "analisar":
                        # Somente leitura: sem classificar, sem IA, sem invalidar e sem gravar histórico.
                        self._emitir_para_analisar(numero, dados, scraper, driver)
                        total_processados += 1
                        self.fila.put(("contador", total_processados))
                        continue   # sem voltar à lista: o próximo report abre pela URL dele
                    classificar = evidence.classificar_links if self.EXIGE_NOTIFICAR else evidence.classificar_provas
                    resultado = classificar(dados["texto_provas"], self.config["whitelist_dominios"], self.config["blacklist_padroes"])
                    # app novo (10/12): link do Drive nunca é aberto nem analisado; passa como está
                    if not self.EXIGE_NOTIFICAR:
                        resultado = self._avaliar_drive(dados["texto_provas"], resultado, numero,
                                                        com_print=not self.zona_teste and not dados.get("eh_duplicado"))
                    if (self.EXIGE_NOTIFICAR and resultado["status"] == "invalido" and not dados.get("eh_duplicado")
                            and evidence.racismo_sem_prova(dados.get("descricao_completa", ""), dados.get("texto_provas", ""))):
                        self.log(f"Report #{numero}: racismo sem link -> passa como válido (sem marcar, sem notificar) para checagem manual.")
                        resultado = {"status": "valido", "motivo": "Racismo sem prova: checagem manual", "links": [], "racismo_sem_prova": True}
                        self._racismo_sem_prova(numero, dados)
                    corpo_pagina_original = self._tentar(lambda: scraper.texto_corpo(driver))
                except Exception as e:
                    self.log(f"❌ Erro ao ler report #{numero}: {e}")
                    # conta como tratado (com erro) para os cartões fecharem a soma do dia
                    self.emitir_resultado(numero, "Erro de leitura ❌", "", self._motivo(e, "ler"), "", "", None, categoria="Erro de leitura")
                    total_processados += 1
                    self.fila.put(("contador", total_processados))
                    continue

                texto_provas_bruto = dados.get('texto_provas', "Nenhuma prova informada")
                resumo_desc = dados.get('resumo_desc', "") 
                id_partida = dados.get('id_partida', "")
                nick_reportado = dados.get('nick_reportado', "")
                id_original = dados.get('id_original', None)

                self._ctx_arquivo[numero] = (dados, corpo_pagina_original)
                try:  # o report já fica disponível para Análise quando terminar de ser limpo (só dados lidos)
                    from modulos.toxi import analise_report
                    self.fila.put(("dados_report", numero, analise_report.extrair_dados_report(corpo_pagina_original)))
                except Exception:
                    pass
                
                tem_palavra_smurf = bool(scraper.PADRAO_SILENCIOSO.search(corpo_pagina_original))
                tem_toxicidade = bool(resumo_desc and resumo_desc != "Outros/Sem tags")
                eh_report_silencioso = tem_palavra_smurf and not tem_toxicidade
                eh_duplicado = dados.get("eh_duplicado", False)
                
                if eh_duplicado: self.log(f"⚠️ Report #{numero} ignorado -> {dados.get('motivo_duplicado', 'Duplicado')}")
                # Hack/smurf sem toxicidade: invalida em silêncio (sem notificar o jogador).
                # A IA só muda isso se encontrar toxicidade no texto -> revisão manual.
                if eh_report_silencioso and not eh_duplicado:
                    if resultado["status"] == "invalido":
                        getattr(self, "_prova_so_demo", set()).add(str(numero))      # o Analisar não deixa a IA mudar isso
                    veredito = self._consultar_ia(scraper, numero, dados.get("descricao_completa", ""))
                    decisao = (veredito or {}).get("decisao", "INDISPONIVEL")
                    if decisao == "VALIDO_POR_TOXICIDADE" and resultado["status"] == "invalido":
                        # a prova é só demo ou link da GC: sem prova de verdade o report é Inválido e o reportante é
                        # avisado, porque já não é "só hack/smurf" (Celso, 10/12). A IA não manda para revisão.
                        self.log(f"Report #{numero}: prova só demo/link da GC -> Inválido e notifica (a IA viu toxicidade).")
                        eh_report_silencioso = False
                        getattr(self, "_prova_so_demo", set()).add(str(numero))
                    elif decisao == "VALIDO_POR_TOXICIDADE":
                        motivo_ia = (veredito or {}).get("motivo", "")
                        self.log(f"Report #{numero}: hack/smurf, mas a IA encontrou toxicidade -> Revisão Manual. {motivo_ia}")
                        eh_report_silencioso = False
                        resultado["status"] = "revisao"
                        resultado["motivo"] = "IA achou toxicidade em report de hack/smurf"
                    elif decisao == "INDISPONIVEL":
                        self.log(f"Report #{numero}: IA indisponível; mantendo a regra local (só hack/smurf).")

                # Categoria final: vai para a observação da GC e para as estatísticas.
                if eh_duplicado:
                    categoria = "Duplicado"
                elif eh_report_silencioso:
                    categoria = scraper.classificar_silencioso(dados.get("descricao_completa", ""), dados.get("texto_provas", ""), corpo_pagina_original)
                else:
                    categoria = resultado.get("categoria", "")

                # decisão 23 (só no app novo): duplicado de antijogo/toxicidade com demo ou sem link válido também notifica
                notificar = bool(self.EXIGE_NOTIFICAR and eh_duplicado and not eh_report_silencioso and (
                    resultado["status"] == "invalido" or evidence.sem_prova_ou_so_demo(
                        texto_provas_bruto, self.config["whitelist_dominios"], self.config["blacklist_padroes"])))
                if eh_duplicado or eh_report_silencioso: resultado["status"] = "invalido"
                if resultado["status"] == "invalido" and not categoria:
                    categoria = "Sem provas" if not resultado.get("links") else "Link inválido"

                if self.zona_teste:
                    if eh_duplicado: status_fmt = "Inválido - Duplicado ❌ (Simulado)"
                    elif eh_report_silencioso: status_fmt = f"Inválido - {categoria} ❌ (Simulado)"
                    elif resultado["status"] == "invalido": status_fmt = "inválido ❌ (Simulado)"
                    elif resultado["status"] in ("revisao", "ambiguo"): status_fmt = "Revisão Manual ⚠️ (Simulado)"
                    else: status_fmt = "válido ✅ (Simulado)"
                    self._porque = resultado.get("motivo", "")
                    self.emitir_resultado(numero, status_fmt, texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria=categoria)
                    total_processados += 1
                    self.fila.put(("contador", total_processados))
                    continue

                if resultado["status"] == "invalido":
                    self.log(f"Report #{numero}: inválido -> {categoria}.")
                    try:
                        inicial_usada = self.staff_inicial
                        if not self.modo_automatico:
                            self.fila.put(("notificar", "Ação Necessária (Manual)", f"Valide o report #{numero}."))
                        
                        self._tentou_gravar = True
                        self._tentar(lambda: actions.marcar_como_invalido(
                            driver, self.config, inicial_usada, self.modo_automatico,
                            callback_aguardar_manual=lambda rid=numero: self.pedir_ok_manual(rid),
                            eh_duplicado=eh_duplicado, eh_hack=eh_report_silencioso, report_id=numero,
                            exigir_notificacao=self.EXIGE_NOTIFICAR, notificar=notificar,
                            motivo=actions.motivo_do_comentario(
                                categoria, self.config, id_original if eh_duplicado else None,
                                resultado.get("link_print") if categoria == "Link sem acesso" else None),
                        ), _antes_de_qualquer_clique)
                        status_card = "Inválido - Duplicado ❌" if eh_duplicado else f"Inválido - {categoria} ❌" if eh_report_silencioso else "inválido ❌"
                        self.emitir_resultado(numero, status_card, texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria=categoria)
                        self._assentar_apos_salvar(driver, scraper)
                    except scraper.ReportTrocado as e:
                        self.log(f"❌ Report #{numero} não foi gravado: {_motivo_leitura(e)}.")
                        self.emitir_resultado(numero, "Erro de leitura ❌", texto_provas_bruto, self._motivo(e, "gravar"), id_partida, nick_reportado, None, categoria="Erro de leitura")
                    except classico.Recusado as e:   # trava G3: o próprio registro barrou; nada foi clicado
                        self.log(f"⚠️ Report #{numero} não foi marcado: {e}")
                        self.emitir_resultado(numero, "Cancelado 🛑", texto_provas_bruto, self._motivo(e, "recusa"), id_partida, nick_reportado, id_original, categoria="Cancelado")
                    except (resolvido.NaoPendente, actions.SemNumeroDoReport) as e:   # trava entre PCs: não gravou, segue o próximo
                        self.log(f"⚠️ Report #{numero} não gravado: {e}")
                        self.emitir_resultado(numero, "Cancelado 🛑", texto_provas_bruto, self._motivo(e, "recusa"), id_partida, nick_reportado, id_original, categoria="Cancelado")
                    except Exception as e:
                        motivo = self._motivo(e, "outro")
                        self.log(f"⚠️ Report #{numero} cancelado: {motivo}")
                        self.emitir_resultado(numero, "Cancelado 🛑", texto_provas_bruto, motivo, id_partida, nick_reportado, id_original, categoria="Cancelado")
                        
                elif resultado["status"] == "valido":
                    self.emitir_resultado(numero, "válido ✅", texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria="Válido")
                else:
                    self._porque = resultado.get("motivo", "")
                    self.emitir_resultado(numero, "Revisão Manual ⚠️", texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria="Revisão manual")

                total_processados += 1
                self.fila.put(("contador", total_processados))

            if not motivo_parada and encontrados_dia > len(reports):
                motivo_parada = "quantidade máxima"
            self.log(f"✅ Processo concluído! Total: {total_processados}")
            aviso_parcial = texto_parada(total_processados, encontrados_dia, motivo_parada)
            if aviso_parcial:
                self.log(f"⚠ {aviso_parcial}")
            self.fila.put(("fim", total_processados, encontrados_dia or len(reports), motivo_parada))

        except Exception as e:
            import traceback
            self._erro_da_rodada = e
            self.log("❌ ERRO CRÍTICO DETALHADO NO BOT:\n" + traceback.format_exc())
            self.fila.put(("notificar", "Erro Crítico", "O bot parou inesperadamente. Olhe o log!"))
            self.fila.put(("fim", total_processados, encontrados_dia, "erro"))
        finally:
            self._fechar_drive()

# --------------------------
# APP FLET (FRONTEND ENTERPRISE ALINHADO)
# --------------------------
def main(page: ft.Page):
    """Modo standalone (rollback): janela própria do Toxi, mesmo visual de antes."""
    from modulos.toxi import visoes

    page.title = f"GC ToxiCleaner v{VERSAO_ATUAL}"
    page.bgcolor = BG_BASE
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(font_family="Inter", color_scheme_seed=COLOR_BRAND)

    try:
        page.window.width = 1180
        page.window.height = 860
        page.window.min_width = 980
        page.window.min_height = 680
        page.window.prevent_close = True
    except AttributeError:
        page.window_width = 1180
        page.window_height = 860
        page.window_prevent_close = True

    h = visoes.construir(page)

    def on_close_app(e):
        if e.data == "close":
            h.ao_fechar()
            try: page.window.destroy()
            except AttributeError: page.window_destroy()

    try: page.window.on_event = on_close_app
    except AttributeError: page.on_window_event = on_close_app

    # ==========================================
    # NAVEGAÇÃO LATERAL E MONTAGEM
    # ==========================================
    paginas = {
        "triagem": h.pagina_triagem,
        "rp_partida": h.pagina_rp_partida,
        "rp_jogador": h.pagina_rp_jogador,
        "historico": h.pagina_estatisticas,
        "config": h.pagina_config,
    }
    conteudo = ft.Container(content=h.pagina_triagem, expand=True, padding=ft.padding.only(left=24, right=24, top=20, bottom=16), bgcolor=BG_BASE, image=tema.fundo_grade())
    itens_rail = {}

    def _marcar_rail(chave):
        for k, (cont, icone, texto) in itens_rail.items():
            ativo = k == chave
            cont.bgcolor = BG_INPUT if ativo else None
            icone.color = COLOR_BRAND if ativo else TEXT_MUTED
            texto.color = TEXT_MAIN if ativo else TEXT_MUTED

    def mostrar(chave):
        conteudo.content = paginas[chave]
        _marcar_rail(chave)
        if chave == "historico":
            h.atualizar_estatisticas()
        page.update()

    def _item_rail(chave, icone, rotulo, dica, acao=None):
        ic = ft.Icon(icone, size=22, color=TEXT_MUTED)
        tx = ft.Text(rotulo, size=10, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER)
        cont = ft.Container(
            content=ft.Column([ic, tx], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER),
            width=72, height=60, border_radius=12, ink=True, tooltip=dica,
            on_click=lambda e: acao() if acao else mostrar(chave),
        )
        if acao is None:
            itens_rail[chave] = (cont, ic, tx)
        return cont

    rail = ft.Container(
        content=ft.Column([
            ft.Container(content=ft.Icon(ft.Icons.SHIELD_ROUNDED, color=COLOR_BRAND, size=26), width=72, height=52,
                         alignment=ft.alignment.center, tooltip=f"ToxiCleaner v{VERSAO_ATUAL}"),
            _item_rail("triagem", ft.Icons.FACT_CHECK_ROUNDED, "Limpar Toxi", "Limpar Toxi: reports do dia"),
            _item_rail("historico", ft.Icons.BAR_CHART_ROUNDED, "Histórico", "Histórico GC: resultados e motivos de invalidação"),
            _item_rail("rp_partida", ft.Icons.PAID_ROUNDED, "RP partida", "Devolver RP por partida"),
            _item_rail("rp_jogador", ft.Icons.PERSON_ROUNDED, "RP jogador", "Devolver ou retirar RP de um jogador"),
            ft.Container(expand=True),
            _item_rail("config", ft.Icons.SETTINGS_ROUNDED, "Config", "Modo fantasma, navegador, quantidade e interface"),
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        width=88, bgcolor=BG_SURFACE, padding=ft.padding.symmetric(vertical=12),
        border=ft.border.only(right=ft.border.BorderSide(1, BORDER_COLOR)),
    )

    _marcar_rail("triagem")
    page.add(ft.Row([rail, conteudo], expand=True, spacing=0))
    h.atualizar_layout_colunas()

if __name__ == "__main__":
    ft.app(target=main)