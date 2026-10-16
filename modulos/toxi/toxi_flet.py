"""
GC - ToxiCleaner NextGen (Flet Enterprise Edition)
Design UX Alinhado, Nomes de Parâmetros Corrigidos (snake_case).
"""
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

from modulos.toxi.caminhos import raiz_dados

VERSAO_ATUAL = "2.0"

# ==========================================
# PALETA GARGA INTEL (preto e cinza; cor só onde indica estado)
# ==========================================
BG_BASE = "#0a0a0a"
BG_SURFACE = "#111111"
BG_INPUT = "#1a1a1a"
BG_CARD = "#141414"
BORDER_COLOR = "#262626"
COR_HOVER = "#1f1f1f"
COLOR_BRAND = "#d4d4d4"
COLOR_SUCCESS = "#9fd3b0"
COLOR_DANGER = "#e07070"
COLOR_WARN = "#e0c27a"
COLOR_SMURF = "#b8a7d1"
TEXT_MAIN = "#fafafa"
TEXT_MUTED = "#8c8c8c"
BORDER_HOVER = "#3f3f46"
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
    caminho_local = os.path.join(pasta_do_exe(), "config.json")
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
    def __init__(self, config, staff_nome, staff_inicial, data_str, navegador, modo_automatico, quantidade_maxima, fila_eventos, headless=False, zona_teste=False, lista_massa=None, motivo_massa="Inválido (Padrão)"):
        super().__init__(daemon=True)
        self.config = config
        self.staff_nome = staff_nome
        self.staff_inicial = staff_inicial
        self.data_str = data_str
        self.navegador = navegador
        self.modo_automatico = modo_automatico
        self.quantidade_maxima = quantidade_maxima
        self.fila = fila_eventos
        self.headless = headless
        self.zona_teste = zona_teste
        self.lista_ids_forcados = lista_massa
        self.motivo_massa = motivo_massa
        self.navegador_instance = None  
        self._parar = threading.Event()
        self._pausar = threading.Event()
        self._pausar.set()
        self._drive = None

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
        if self.zona_teste:
            return
        try:
            storage.registrar(
                self.config, numero, self.data_str, self.staff_inicial, categoria or status,
                resumo_desc, evidence.extrair_links(texto_provas),
            )
        except Exception as e:
            self.log(f"⚠️ Não foi possível gravar o histórico do report #{numero}: {e}")

    def _avaliar_drive(self, texto_provas, resultado, numero):
        """Checa todos os links do Drive da prova. Demo de 1 slide e sem permissão viram inválido."""
        links = [l for l in evidence.extrair_links(texto_provas) if drive_check.eh_link_drive(l)]
        if not links:
            return resultado

        if self._drive is None:
            self._drive = drive_check.VerificadorDrive(self.navegador)
        self.log(f"Report #{numero}: verificando {len(links)} link(s) do Drive...")
        avaliacoes = [self._drive.verificar(l) for l in links]
        for a in avaliacoes:
            self.log(f"Report #{numero}: Drive -> {a['status']} ({a['motivo']})")

        reprovados = [a for a in avaliacoes if a["status"] in ("so_demo", "sem_permissao")]
        if reprovados:
            categoria = "Link sem acesso" if reprovados[0]["status"] == "sem_permissao" else "Link inválido"
            return {"status": "invalido", "motivo": reprovados[0]["motivo"], "categoria": categoria}
        if any(a["status"] == "indeterminado" for a in avaliacoes):
            return {"status": "ambiguo", "motivo": "Link do Drive não pôde ser verificado automaticamente."}
        return resultado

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
                # Enquanto o formulário de senha estiver na tela, não recarrega nada (o staff está digitando).
                formulario_aberto = bool(driver.find_elements("css selector", "input[type='password']"))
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
        actions.MEMORIA_REPORTS_VISTOS.clear()
        
        try:
            msg_head = "(Modo Fantasma 👻)" if self.headless else ""
            if self.zona_teste: self.log("🧪 ZONA DE TESTE ATIVA.")
            
            self.log(f"Iniciando abertura do {self.navegador} {msg_head}...")
            driver = browser.abrir_navegador(self.navegador, self.config, headless=self.headless)
            self.navegador_instance = driver

            self.log("Verificando status de login na Gamers Club...")
            if not scraper.esta_logado(driver, self.config, timeout=6):
                driver = self._aguardar_login(driver, browser, scraper)
                if driver is None:
                    self.fila.put(("fim", 0, 0))
                    return

            if self.lista_ids_forcados:
                self.log("Modo Invalidação em Massa ativado.")
                reports = self.lista_ids_forcados
            else:
                self.log("Acessando reports pendentes...")
                scraper.ir_para_pendentes(driver, self.config)
                self.log(f"Buscando reports do dia {self.data_str}...")
                reports, _ = scraper.listar_reports_do_dia(driver, self.data_str)
                if not reports:
                    self.log(f"⚠ Nenhum report pendente para a data {self.data_str}.")
                    self.fila.put(("fim", 0, 0))
                    return
                if self.quantidade_maxima and len(reports) > self.quantidade_maxima:
                    reports = reports[: self.quantidade_maxima]

            self.fila.put(("total_encontrado", len(reports)))

            for index, numero in enumerate(reports):
                if self._parar.is_set(): 
                    self.log("🛑 Leitura interrompida pelo usuário.")
                    break
                    
                if not self._pausar.is_set():
                    self.log("⏸️ Bot pausado...")
                    self._pausar.wait()
                    if self._parar.is_set(): break
                    self.log("▶️ Bot retomado!")

                self.log(f"--- Abrindo report #{numero} ---")
                try:
                    scraper.abrir_report_por_id(driver, self.config, numero)
                    if self.lista_ids_forcados:
                        dados = {"texto_provas": f"Invalidação forçada - {self.motivo_massa}"}
                        resultado = {"status": "invalido", "motivo": "Invalidação em massa", "categoria": {"Sem Provas": "Sem provas", "Duplicado": "Duplicado"}.get(self.motivo_massa, "Inválido")}
                    else:
                        dados = scraper.ler_report_atual(driver, report_id=numero)
                        resultado = evidence.classificar_provas(dados["texto_provas"], self.config["whitelist_dominios"], self.config["blacklist_padroes"])
                        resultado = self._avaliar_drive(dados["texto_provas"], resultado, numero)
                except Exception as e:
                    self.log(f"❌ Erro ao ler report #{numero}: {e}")
                    continue

                texto_provas_bruto = dados.get('texto_provas', "Nenhuma prova informada")
                resumo_desc = dados.get('resumo_desc', "") 
                id_partida = dados.get('id_partida', "")
                nick_reportado = dados.get('nick_reportado', "")
                id_original = dados.get('id_original', None)

                corpo_pagina_original = scraper.texto_corpo(driver)
                
                tem_palavra_smurf = bool(scraper.PADRAO_SILENCIOSO.search(corpo_pagina_original))
                tem_toxicidade = bool(resumo_desc and resumo_desc != "Outros/Sem tags")
                eh_report_silencioso = tem_palavra_smurf and not tem_toxicidade
                eh_duplicado = dados.get("eh_duplicado", False)
                
                if eh_duplicado: self.log(f"⚠️ Report #{numero} ignorado -> {dados.get('motivo_duplicado', 'Duplicado')}")
                # Hack/smurf sem toxicidade: invalida em silêncio (sem notificar o jogador).
                # A IA só muda isso se encontrar toxicidade no texto -> revisão manual.
                if eh_report_silencioso and not eh_duplicado and not self.lista_ids_forcados:
                    veredito = scraper.consultar_ia_report(dados.get("descricao_completa", ""))
                    decisao = (veredito or {}).get("decisao", "INDISPONIVEL")
                    if decisao == "VALIDO_POR_TOXICIDADE":
                        motivo_ia = (veredito or {}).get("motivo", "")
                        self.log(f"Report #{numero}: hack/smurf, mas a IA encontrou toxicidade -> Revisão Manual. {motivo_ia}")
                        eh_report_silencioso = False
                        resultado["status"] = "revisao"
                    elif decisao == "INDISPONIVEL":
                        self.log(f"Report #{numero}: IA indisponível; mantendo a regra local (só hack/smurf).")

                # Categoria final: vai para a observação da GC e para as estatísticas.
                if self.lista_ids_forcados:
                    categoria = resultado.get("categoria", "Inválido")
                elif eh_duplicado:
                    categoria = "Duplicado"
                elif eh_report_silencioso:
                    categoria = scraper.classificar_silencioso(dados.get("descricao_completa", ""), dados.get("texto_provas", ""), corpo_pagina_original)
                else:
                    categoria = resultado.get("categoria", "")

                if eh_duplicado or eh_report_silencioso: resultado["status"] = "invalido"
                if resultado["status"] == "invalido" and not categoria:
                    categoria = "Sem provas" if not resultado.get("links") else "Link inválido"

                if self.zona_teste:
                    if eh_duplicado: status_fmt = "Inválido - Duplicado ❌ (Simulado)"
                    elif eh_report_silencioso: status_fmt = "Inválido - Hack/Smurf ❌ (Simulado)"
                    elif resultado["status"] == "invalido": status_fmt = "inválido ❌ (Simulado)"
                    elif resultado["status"] in ("revisao", "ambiguo"): status_fmt = "Revisão Manual ⚠️ (Simulado)"
                    else: status_fmt = "válido ✅ (Simulado)"
                    self.emitir_resultado(numero, status_fmt, texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original)
                    total_processados += 1
                    self.fila.put(("contador", total_processados))
                    if not self.lista_ids_forcados: scraper.ir_para_pendentes(driver, self.config)
                    continue

                if resultado["status"] == "invalido":
                    self.log(f"Report #{numero}: inválido -> {categoria}.")
                    try:
                        inicial_usada = self.staff_inicial
                        if not self.modo_automatico:
                            self.fila.put(("notificar", "Ação Necessária (Manual)", f"Valide o report #{numero}."))
                        
                        actions.marcar_como_invalido(
                            driver, self.config, inicial_usada, self.modo_automatico, 
                            callback_aguardar_manual=lambda rid=numero: self.pedir_ok_manual(rid),
                            eh_duplicado=eh_duplicado, eh_hack=eh_report_silencioso, motivo=categoria
                        )
                        status_card = "Inválido - Duplicado ❌" if eh_duplicado else "Inválido - Hack/Smurf ❌" if eh_report_silencioso else "inválido ❌"
                        self.emitir_resultado(numero, status_card, texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria=categoria)
                    except Exception as e:
                        self.log("⚠️ Ação cancelada pelo usuário ou falhou.")
                        self.emitir_resultado(numero, "Cancelado 🛑", texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria="Cancelado")
                        
                elif resultado["status"] == "valido":
                    self.emitir_resultado(numero, "válido ✅", texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria="Válido")
                else:
                    self.emitir_resultado(numero, "Revisão Manual ⚠️", texto_provas_bruto, resumo_desc, id_partida, nick_reportado, id_original, categoria="Revisão manual")

                total_processados += 1
                self.fila.put(("contador", total_processados))
                if not self.lista_ids_forcados: scraper.ir_para_pendentes(driver, self.config)

            self.log(f"✅ Processo concluído! Total: {total_processados}")
            self.fila.put(("fim", total_processados, len(reports)))

        except Exception as e:
            import traceback
            self.log("❌ ERRO CRÍTICO DETALHADO NO BOT:\n" + traceback.format_exc())
            self.fila.put(("notificar", "Erro Crítico", "O bot parou inesperadamente. Olhe o log!"))
            self.fila.put(("fim", 0, 0))
        finally:
            self._fechar_drive()

# --------------------------
# APP FLET (FRONTEND ENTERPRISE ALINHADO)
# --------------------------
def main(page: ft.Page):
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

    fila_eventos = queue.Queue()
    config_data = carregar_config(fila_eventos)
    prefs = carregar_preferencias_usuario()
    worker_ativo = None
    resultados_globais = []
    total_encontrados_sessao = 0
    filtro = {"atual": "todos"}

    def on_close_app(e):
        if e.data == "close":
            try: page.window.destroy()
            except AttributeError: page.window_destroy()

    try: page.window.on_event = on_close_app
    except AttributeError: page.on_window_event = on_close_app

    # ==========================================
    # UTILITÁRIOS
    # ==========================================
    def mostrar_aviso(msg, cor=COLOR_SUCCESS):
        page.snack_bar = ft.SnackBar(content=ft.Text(msg, color=ft.Colors.WHITE), bgcolor=cor)
        page.snack_bar.open = True
        page.update()

    def add_log(msg):
        cor_txt = COLOR_DANGER if "❌" in msg else COLOR_WARN if "⚠" in msg else COLOR_SUCCESS if "✅" in msg else TEXT_MUTED
        txt_logs.controls.append(ft.Text(f"{datetime.now().strftime('%H:%M:%S')}  {msg}", color=cor_txt, size=12, font_family="Consolas", selectable=True))
        lbl_log_ultimo.value = msg
        page.update()

    def auto_salvar(*args):
        dados = {
            "nome": val_nome.value, "inicial": val_inicial.value, "modo": val_modo.value,
            "mostrar_smurfs": cfg_smurfs.value,
            "exibir_terminal": cfg_logs.value,
            "modo_fantasma": cfg_fantasma.value,
            "navegador": val_nav.value,
        }
        # Inicial sai do nome (primeiro nome), para o comentário da GC.
        val_inicial.value = (val_nome.value or "").strip().split(" ")[0]
        salvar_preferencias_usuario(dados)
        atualizar_layout_colunas()

    def campo(rotulo, controle, expand=1):
        controle.label = rotulo
        controle.expand = expand
        return controle

    # ==========================================
    # CAMPOS (identificação e execução)
    # ==========================================
    SOMBRA = ft.BoxShadow(blur_radius=32, spread_radius=-8, color="#000000cc", offset=ft.Offset(0, 14))

    def _rotulo_secao(titulo):
        return ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED, style=ft.TextStyle(letter_spacing=1.4))

    estilo_campo = dict(bgcolor=BG_INPUT, border_width=1, border_color="transparent", focused_border_color="#a3a3a3", border_radius=10, text_size=14, content_padding=ft.padding.symmetric(horizontal=14, vertical=12), label_style=ft.TextStyle(color=TEXT_MUTED, size=13))

    val_nome = ft.TextField(value=prefs.get("nome", ""), on_change=auto_salvar, **estilo_campo)
    val_inicial = ft.TextField(value=prefs.get("inicial", ""), on_change=auto_salvar, **estilo_campo)
    val_data = ft.TextField(value=datetime.now().strftime("%d/%m/%Y"), on_change=None, **estilo_campo)
    nav_salvo = prefs.get("navegador", "edge")
    val_nav = ft.Dropdown(options=[ft.dropdown.Option("edge"), ft.dropdown.Option("chrome")], value=nav_salvo if nav_salvo in ("edge", "chrome") else "edge", on_change=auto_salvar, **estilo_campo)
    # Rótulos curtos; o BotWorker recebe "auto" in valor.lower(), então "Automático" continua valendo.
    OPCOES_MODO = ["Automático", "Manual"]
    modo_salvo = str(prefs.get("modo", OPCOES_MODO[0]))
    val_modo = ft.Dropdown(
        options=[ft.dropdown.Option(o) for o in OPCOES_MODO],
        value="Manual" if "manual" in modo_salvo.lower() else "Automático",
        tooltip="Automático: o robô clica em Notificar sozinho. Manual: você confirma cada invalidação.",
        on_change=auto_salvar, **estilo_campo)
    val_qtd = ft.TextField(hint_text="Todos", **estilo_campo)
    val_qtd.label = "Quantidade máxima (vazio = todos)"
    val_nav.label = "Navegador"

    campos_setup = [val_nome, val_inicial, val_data, val_nav, val_modo, val_qtd]

    # ==========================================
    # CONFIGURAÇÕES (página própria)
    # ==========================================
    cfg_fantasma = ft.Switch(value=prefs.get("modo_fantasma", True), active_color=COLOR_BRAND, on_change=auto_salvar)
    cfg_smurfs = ft.Switch(label="Mostrar filtro de Smurfs na lista", value=prefs.get("mostrar_smurfs", False), active_color=COLOR_BRAND, on_change=auto_salvar)
    cfg_logs = ft.Switch(label="Mostrar painel de atividade", value=prefs.get("exibir_terminal", True), active_color=COLOR_BRAND, on_change=auto_salvar)

    # ==========================================
    # ESTADO DA TRIAGEM
    # ==========================================
    lbl_estado = ft.Text("Pronto para iniciar", size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
    lbl_detalhe = ft.Text("Preencha nome, modo e data e clique em Iniciar.", size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    progresso = ft.ProgressBar(value=0, color=COLOR_BRAND, bgcolor=BG_INPUT, height=4, border_radius=2)
    icone_estado = ft.Icon(ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED, size=22, color=TEXT_MUTED)

    ICONE_POR_COR = {
        COLOR_BRAND: ft.Icons.HOURGLASS_BOTTOM_ROUNDED,
        COLOR_WARN: ft.Icons.WARNING_AMBER_ROUNDED,
        COLOR_SUCCESS: ft.Icons.TASK_ALT_ROUNDED,
    }

    def definir_estado(titulo, cor, detalhe=None, icone=None):
        # Único ponto que muda texto, cor e ícone do estado da triagem.
        lbl_estado.value = titulo
        lbl_estado.color = cor
        icone_estado.name = icone or ICONE_POR_COR.get(cor, ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED)
        icone_estado.color = cor
        progresso.color = cor if cor != TEXT_MAIN else COLOR_BRAND
        if detalhe is not None:
            lbl_detalhe.value = detalhe

    txt_logs = ft.ListView(expand=True, spacing=6, padding=ft.padding.only(right=8))
    lbl_log_ultimo = ft.Text("Nenhuma atividade ainda", size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, font_family="Consolas")

    # ==========================================
    # LISTA DE RESULTADOS (uma só, com filtros)
    # ==========================================
    lista_resultados = ft.ListView(expand=True, spacing=8, padding=ft.padding.only(right=10))
    contagens = {"todos": 0, "valido": 0, "invalido": 0, "smurf": 0, "revisao": 0}
    chips = {}

    CATEGORIAS = [
        ("todos", "Todos"),
        ("valido", "Válidos"),
        ("invalido", "Inválidos"),
        ("smurf", "Smurfs"),
        ("revisao", "Revisão"),
    ]

    CORES_CATEGORIA = {"valido": COLOR_SUCCESS, "invalido": COLOR_DANGER, "smurf": COLOR_SMURF, "revisao": COLOR_WARN}

    def categoria(status):
        st = status.lower()
        if "smurf" in st or "hack" in st or "xit" in st:
            return "smurf" if cfg_smurfs.value else "invalido"
        if "inválido" in st or "duplicado" in st:
            return "invalido"
        if "válido" in st:
            return "valido"
        return "revisao"

    def cor_do_status(status):
        st = status.lower()
        if "duplicado" in st: return COLOR_WARN
        if "hack" in st or "xit" in st: return COLOR_DANGER
        if "inválido" in st: return "#f0a0a0"
        if "válido" in st: return COLOR_SUCCESS
        return COLOR_WARN

    def selecionar_filtro(chave):
        filtro["atual"] = chave
        atualizar_chips()
        renderizar_lista()

    def _chip(chave, rotulo):
        texto = ft.Text(rotulo, size=12, color=TEXT_MUTED)
        cont = ft.Container(
            content=texto, padding=ft.padding.symmetric(horizontal=12, vertical=6), border_radius=8,
            on_click=lambda e, k=chave: selecionar_filtro(k), ink=True,
            tooltip=f"Mostrar somente: {rotulo.lower()}",
        )
        chips[chave] = (cont, texto, rotulo)
        return cont

    linha_filtros = ft.Row([_chip(k, r) for k, r in CATEGORIAS], spacing=4, wrap=True)

    def _pct(parte, total):
        return f"{round(parte * 100 / total)}%" if total else "—"

    def atualizar_chips():
        total_processado = contagens["todos"]
        passou = contagens["valido"]
        nao_passou = total_processado - passou
        lbl_passou.value = str(passou)
        lbl_nao_passou.value = str(nao_passou)
        lbl_passou_pct.value = _pct(passou, total_processado)
        lbl_nao_passou_pct.value = _pct(nao_passou, total_processado)
        for chave, (cont, texto, rotulo) in chips.items():
            # "Inválidos" conta tudo o que não passou, igual ao resumo do topo.
            qtd = nao_passou if chave == "invalido" else contagens[chave]
            texto.value = f"{rotulo}  {qtd}"
            ativo = filtro["atual"] == chave
            cont.bgcolor = BG_INPUT if ativo else None
            texto.color = TEXT_MAIN if ativo else TEXT_MUTED
            texto.weight = ft.FontWeight.BOLD if ativo else ft.FontWeight.NORMAL
            if chave == "smurf":
                cont.visible = cfg_smurfs.value
            elif chave == "revisao":
                # Revisão só aparece quando há algo para revisar.
                cont.visible = contagens["revisao"] > 0 or ativo
        if filtro["atual"] == "smurf" and not cfg_smurfs.value:
            filtro["atual"] = "todos"
            atualizar_chips()

    def _estado_vazio(titulo="Nenhum report nesta categoria ainda", texto="Os resultados aparecem aqui conforme a triagem avança.", icone=ft.Icons.INBOX_ROUNDED):
        return ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Icon(icone, size=26, color=TEXT_MUTED),
                    width=60, height=60, border_radius=30, bgcolor=BG_INPUT, alignment=ft.alignment.center,
                ),
                ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, text_align=ft.TextAlign.CENTER),
                ft.Text(texto, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
            alignment=ft.alignment.center, padding=ft.padding.symmetric(vertical=48, horizontal=16),
        )

    # Seleção da lista (padrão lista e detalhe). None = o detalhe acompanha o report mais recente.
    selecao = {"id": None}

    def _url_report(report_id):
        return config_data.get("url_analisar_template", "https://cx.gamersclub.com.br/admin/toxicidade/analisar/{id}").replace("{id}", str(report_id))

    def copiar_url(report_id):
        page.set_clipboard(_url_report(report_id))
        mostrar_aviso(f"URL do report #{report_id} copiada", COLOR_BRAND)

    def abrir_report(report_id):
        webbrowser.open(_url_report(report_id))

    def selecionar_report(report_id):
        selecao["id"] = report_id
        renderizar_lista()

    def _motivo(resumo_desc):
        return resumo_desc if resumo_desc and resumo_desc.strip() not in ["", "Outros/Sem tags"] else "Sem motivo detalhado"

    def criar_card(resultado):
        report_id, status, resumo_desc = resultado[0], resultado[1], resultado[4]
        cor_st = cor_do_status(status)
        selecionado = selecao["id"] == report_id
        fundo = COR_HOVER if selecionado else BG_CARD

        def _hover(e):
            if selecao["id"] == report_id:
                return
            e.control.bgcolor = COR_HOVER if e.data == "true" else BG_CARD
            e.control.update()

        conteudo = ft.Container(
            content=ft.Row([
                ft.Container(width=8, height=8, border_radius=4, bgcolor=cor_st),
                ft.Column([
                    ft.Row([
                        ft.Text(f"#{report_id}", weight=ft.FontWeight.BOLD, size=14, color=TEXT_MAIN),
                        ft.Text(status, color=cor_st, size=12, weight=ft.FontWeight.W_500, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                    ], spacing=10),
                    ft.Text(_motivo(resumo_desc), size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=2, expand=True),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=fundo, padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=10,
            border=ft.border.only(left=ft.border.BorderSide(3, COLOR_BRAND)) if selecionado else None,
            tooltip="Clique: ver detalhe · Duplo clique: abrir na GC · Botão direito: copiar URL",
            on_hover=_hover,
        )
        return ft.GestureDetector(
            content=conteudo, mouse_cursor=ft.MouseCursor.CLICK,
            on_tap=lambda e: selecionar_report(report_id),
            on_double_tap=lambda e: abrir_report(report_id),
            on_secondary_tap=lambda e: copiar_url(report_id),
        )

    def atualizar_contadores():
        contagens["todos"] = len(resultados_globais)
        for chave in ("valido", "invalido", "smurf", "revisao"):
            contagens[chave] = 0
        for res in resultados_globais:
            contagens[categoria(res[1])] += 1
        atualizar_chips()
        page.update()

    def _itens_filtrados():
        chave = filtro["atual"]
        if chave == "todos":
            return list(resultados_globais)
        if chave == "invalido":
            return [r for r in resultados_globais if categoria(r[1]) != "valido"]
        return [r for r in resultados_globais if categoria(r[1]) == chave]

    def renderizar_lista():
        itens = _itens_filtrados()
        if itens:
            # Mais recente primeiro: quem acompanha a triagem vê o último report no topo.
            lista_resultados.controls = [criar_card(r) for r in reversed(itens)]
        elif resultados_globais:
            lista_resultados.controls = [_estado_vazio("Nenhum report nesta categoria ainda", "Escolha outro filtro para ver os demais reports.")]
        else:
            lista_resultados.controls = [_estado_vazio("Nenhum report ainda", "Clique em Iniciar. Os reports aparecem aqui conforme a triagem avança.")]
        renderizar_detalhe()
        page.update()

    def renderizar_card(*args):
        # Mantido para compatibilidade com o poller: qualquer novo resultado reconstrói a lista.
        renderizar_lista()

    def atualizar_layout_colunas(*args):
        txt_logs_visivel = cfg_logs.value
        log_tile.visible = txt_logs_visivel
        atualizar_contadores()
        renderizar_lista()

    # ==========================================
    # DIÁLOGOS
    # ==========================================
    def abrir_modal_massa(e):
        txt_massa = ft.TextField(multiline=True, min_lines=6, bgcolor=BG_INPUT, border_width=0, border_radius=8, text_size=13, hint_text="Um ID por linha")
        cb_massa = ft.Dropdown(
            label="Motivo", options=[ft.dropdown.Option(x) for x in ["Inválido (Padrão)", "Duplicado", "Sem Provas"]],
            value="Inválido (Padrão)", bgcolor=BG_INPUT, border_width=0, border_radius=8)

        def _executar_massa(e):
            ids = [i.strip() for i in txt_massa.value.split('\n') if i.strip().isdigit()]
            if ids:
                dlg_massa.open = False
                iniciar_triagem(None, lista_massa=ids, motivo_massa=cb_massa.value)
            page.update()

        dlg_massa = ft.AlertDialog(
            title=ft.Text("Invalidação em massa", weight=ft.FontWeight.BOLD),
            content=ft.Column([ft.Text("Cole os IDs dos reports a invalidar:", size=13, color=TEXT_MUTED), txt_massa, cb_massa], tight=True, width=420),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: setattr(dlg_massa, 'open', False) or page.update()),
                ft.FilledButton("Invalidar", bgcolor=COLOR_DANGER, color="white", on_click=_executar_massa),
            ],
            bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
        )
        page.open(dlg_massa)

    def abrir_modal_login(mensagem, evento_btn, resposta_btn):
        def _ok(e): resposta_btn["ok"] = True; evento_btn.set(); dlg_log.open = False; page.update()
        def _cancel(e): resposta_btn["ok"] = False; evento_btn.set(); dlg_log.open = False; page.update()

        dlg_log = ft.AlertDialog(
            modal=True, title=ft.Text("Login necessário", color=COLOR_WARN, weight=ft.FontWeight.BOLD),
            content=ft.Text(mensagem, size=14),
            actions=[
                ft.TextButton("Cancelar", on_click=_cancel, style=ft.ButtonStyle(color=COLOR_DANGER)),
                ft.FilledButton("Já fiz login", bgcolor=COLOR_SUCCESS, color="white", on_click=_ok),
            ],
            bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
        )
        page.open(dlg_log)

    # ==========================================
    # CONTROLE DO MOTOR
    # ==========================================
    def _bloquear_setup(bloquear):
        for c in campos_setup:
            c.disabled = bloquear

    def iniciar_triagem(e, lista_massa=None, motivo_massa="Inválido (Padrão)"):
        if not val_nome.value or not val_inicial.value:
            mostrar_aviso("Preencha o nome e a inicial do staff antes de iniciar.", COLOR_DANGER)
            return

        resultados_globais.clear()
        txt_logs.controls.clear()
        atualizar_contadores()
        renderizar_lista()

        nonlocal total_encontrados_sessao
        total_encontrados_sessao = 0
        selecao["id"] = None
        mostrar_aviso_login(False)
        progresso.value = None
        definir_estado("Iniciando", COLOR_BRAND, "Abrindo o navegador e verificando seu login.")

        btn_init.text = "Em andamento"
        btn_init.tooltip = "A triagem está em andamento"
        btn_init.disabled = True
        btn_pause.disabled = False
        btn_stop.disabled = False
        _bloquear_setup(True)
        page.update()

        qtd = int(val_qtd.value.strip()) if val_qtd.value.strip().isdigit() else None

        nonlocal worker_ativo
        worker_ativo = BotWorker(
            config_data, val_nome.value.strip(), val_inicial.value.strip(), val_data.value.strip(),
            val_nav.value, "auto" in val_modo.value.lower(), qtd, fila_eventos,
            headless=cfg_fantasma.value, zona_teste=False, lista_massa=lista_massa, motivo_massa=motivo_massa,
        )
        worker_ativo.start()

    def toggle_pausa(e):
        if not worker_ativo: return
        if not worker_ativo._pausar.is_set():
            worker_ativo.retomar()
            btn_pause.text = "Pausar"
            btn_pause.icon = ft.Icons.PAUSE_ROUNDED
            definir_estado("Em execução", COLOR_BRAND)
        else:
            worker_ativo.pausar()
            btn_pause.text = "Retomar"
            btn_pause.icon = ft.Icons.PLAY_ARROW_ROUNDED
            definir_estado("Pausado", COLOR_WARN, "A triagem está pausada. Clique em Retomar para continuar.", ft.Icons.PAUSE_ROUNDED)
        page.update()

    def parar_triagem(e):
        if worker_ativo: worker_ativo.parar()
        btn_pause.disabled = True
        btn_stop.disabled = True
        definir_estado("Parando", COLOR_WARN, "Terminando o report atual.", ft.Icons.STOP_ROUNDED)
        page.update()

    def _poll_backend():
        nonlocal total_encontrados_sessao
        while True:
            try:
                ev = fila_eventos.get_nowait()
                tipo = ev[0]

                if tipo == "log":
                    add_log(ev[1])
                elif tipo == "total_encontrado":
                    total_encontrados_sessao = ev[1]
                    progresso.value = 0
                    definir_estado("Em execução", COLOR_BRAND, f"{total_encontrados_sessao} reports na fila")
                elif tipo == "contador":
                    if total_encontrados_sessao > 0:
                        progresso.value = ev[1] / total_encontrados_sessao
                    lbl_detalhe.value = f"{ev[1]} de {total_encontrados_sessao} processados"
                elif tipo == "resultado":
                    rid, st, prv, desc = ev[1], ev[2], ev[3], ev[4]
                    resultados_globais.append([rid, st, prv, "", desc, ev[5] if len(ev) > 5 else "", ev[6] if len(ev) > 6 else "", ev[7] if len(ev) > 7 else None])
                    atualizar_contadores()
                    renderizar_card()
                elif tipo == "fim":
                    btn_init.text = "Nova triagem"
                    btn_init.tooltip = "Inicia uma nova rodada de triagem"
                    btn_init.disabled = False
                    btn_pause.disabled = True
                    btn_stop.disabled = True
                    _bloquear_setup(False)
                    progresso.value = 1
                    mostrar_aviso_login(False)
                    definir_estado("Triagem concluída", COLOR_SUCCESS, f"{ev[1]} reports processados nesta sessão")
                    mostrar_aviso("Triagem concluída")
                    atualizar_estatisticas()
                elif tipo == "notificar":
                    disparar_notificacao(ev[1], ev[2])
                elif tipo == "login_necessario":
                    definir_estado("Aguardando seu login", COLOR_WARN, "O robô continua sozinho assim que o login for concluído.", ft.Icons.LOGIN_ROUNDED)
                    mostrar_aviso_login(True)
                elif tipo == "login_ok":
                    definir_estado("Login confirmado", COLOR_BRAND, "Voltando ao modo fantasma.")
                    mostrar_aviso_login(False)
                elif tipo == "pedir_ok_manual":
                    abrir_modal_login(f"Valide o report #{ev[1]} manualmente no navegador e confirme aqui.", ev[2], ev[3])
                page.update()
            except queue.Empty:
                pass
            except Exception:
                # Um erro em um evento não pode parar a atualização da interface.
                traceback.print_exc()
            time.sleep(0.1)

    threading.Thread(target=_poll_backend, daemon=True).start()

    # ==========================================
    # PÁGINA: TRIAGEM (barra de comando, estado, lista e detalhe)
    # ==========================================
    def _cabecalho_pagina(titulo, subtitulo, acoes=None):
        return ft.Row([
            ft.Column([
                ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                ft.Text(subtitulo, size=13, color=TEXT_MUTED),
            ], spacing=2),
            ft.Row(acoes or [], spacing=8),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.START)

    def _estilo_contorno(cor):
        return ft.ButtonStyle(color=cor, shape=ft.RoundedRectangleBorder(radius=10), side=ft.BorderSide(1, BORDER_COLOR),
                              padding=ft.padding.symmetric(horizontal=16, vertical=12))

    # Iniciar é o único botão preenchido da tela. Texto escuro sobre o azul claro da marca.
    btn_init = ft.ElevatedButton("Iniciar", icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=iniciar_triagem, tooltip="Começa a triagem dos reports do dia",
                                 height=48, width=164, bgcolor=COLOR_PRIMARY_BTN, color=BG_BASE,
                                 style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10), padding=ft.padding.symmetric(horizontal=20, vertical=12)))
    btn_pause = ft.OutlinedButton("Pausar", icon=ft.Icons.PAUSE_ROUNDED, disabled=True, on_click=toggle_pausa, tooltip="Pausa ou retoma o robô",
                                  height=48, style=_estilo_contorno(COLOR_WARN))
    btn_stop = ft.OutlinedButton("Parar", icon=ft.Icons.STOP_ROUNDED, disabled=True, on_click=parar_triagem, tooltip="Interrompe a triagem após o report atual",
                                 height=48, style=_estilo_contorno(COLOR_DANGER))

    def _campo_linha(rotulo, controle, peso):
        controle.label = rotulo
        controle.expand = peso
        return controle

    # 1) Barra de comando: os três campos da triagem e as ações, numa linha só.
    barra_comando = ft.Container(
        content=ft.Row([
            _campo_linha("Nome", val_nome, 3),
            _campo_linha("Modo", val_modo, 2),
            _campo_linha("Data para limpar", val_data, 2),
            ft.Container(width=6),
            btn_pause,
            btn_stop,
            btn_init,
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=BG_SURFACE, padding=ft.padding.symmetric(horizontal=16, vertical=14), border_radius=14, shadow=SOMBRA,
    )

    # 2) Aviso de login: só aparece quando o robô pede login.
    aviso_login = ft.Container(
        visible=False,
        content=ft.Row([
            ft.Icon(ft.Icons.LOGIN_ROUNDED, color=COLOR_WARN, size=24),
            ft.Column([
                ft.Text("Login necessário na GC", size=14, weight=ft.FontWeight.BOLD, color=COLOR_WARN),
                ft.Text("Faça o login na janela do navegador que acabou de abrir. O robô continua sozinho depois e, no modo fantasma, esconde a janela de novo.",
                        size=12, color=TEXT_MAIN),
            ], spacing=2, expand=True),
        ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=BG_CARD, border=ft.border.all(1, COLOR_WARN), border_radius=12,
        padding=ft.padding.symmetric(horizontal=18, vertical=12),
    )

    def mostrar_aviso_login(ativo):
        aviso_login.visible = ativo

    # 3) Faixa de estado: o que o robô está fazendo e o placar Válidos x Inválidos.
    lbl_passou = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color=COLOR_SUCCESS)
    lbl_nao_passou = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color=COLOR_DANGER)
    lbl_passou_pct = ft.Text("—", size=12, color=TEXT_MUTED)
    lbl_nao_passou_pct = ft.Text("—", size=12, color=TEXT_MUTED)

    def _placar(titulo, valor, pct, cor, dica):
        return ft.Container(
            content=ft.Column([
                ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cor), ft.Text(titulo, size=12, color=TEXT_MUTED)], spacing=6),
                ft.Row([valor, pct], spacing=8, vertical_alignment=ft.CrossAxisAlignment.END),
            ], spacing=2),
            width=140, tooltip=dica, bgcolor=BG_INPUT, border_radius=10,
            padding=ft.padding.symmetric(horizontal=14, vertical=8),
        )

    faixa_estado = ft.Container(
        content=ft.Column([
            ft.Row([
                ft.Container(content=icone_estado, width=40, height=40, border_radius=20, bgcolor=BG_INPUT, alignment=ft.alignment.center),
                ft.Column([lbl_estado, lbl_detalhe], spacing=2, expand=True),
                _placar("Válidos", lbl_passou, lbl_passou_pct, COLOR_SUCCESS, "Reports que passaram"),
                _placar("Inválidos", lbl_nao_passou, lbl_nao_passou_pct, COLOR_DANGER, "Reports que não passaram, por qualquer motivo"),
            ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            progresso,
        ], spacing=12),
        bgcolor=BG_SURFACE, padding=ft.padding.symmetric(horizontal=18, vertical=14), border_radius=14,
    )

    # 4) Lista (esquerda, largura fixa) e detalhe do report selecionado (direita).
    secao_resultados = ft.Container(
        content=ft.Column([
            ft.Row([
                _rotulo_secao("Reports da sessão"),
                ft.Text("Duplo clique abre na GC", size=11, color=TEXT_MUTED),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            linha_filtros,
            lista_resultados,
        ], spacing=12),
        width=400, bgcolor=BG_SURFACE, border_radius=14,
        padding=ft.padding.only(left=14, right=6, top=16, bottom=12),
    )

    detalhe_corpo = ft.ListView(expand=True, spacing=18, padding=ft.padding.only(right=8))

    def _bloco_info(rotulo, valor, cor=TEXT_MAIN):
        return ft.Column([
            _rotulo_secao(rotulo),
            ft.Text(str(valor) if valor not in (None, "") else "—", size=14, color=cor, selectable=True),
        ], spacing=6)

    def renderizar_detalhe():
        res = None
        if selecao["id"] is not None:
            res = next((r for r in resultados_globais if r[0] == selecao["id"]), None)
        acompanhando = res is None
        if res is None and resultados_globais:
            res = resultados_globais[-1]
        if res is None:
            detalhe_corpo.controls = [_estado_vazio(
                "Nenhum report selecionado",
                "Clique em um report na lista para ver resultado, motivo e provas.",
                ft.Icons.TOUCH_APP_ROUNDED,
            )]
            return
        rid, status, provas, desc = res[0], res[1], res[2], res[4]
        partida = res[5] if len(res) > 5 else ""
        nick = res[6] if len(res) > 6 else ""
        original = res[7] if len(res) > 7 else None
        passou = categoria(status) == "valido"
        cor_grupo = COLOR_SUCCESS if passou else COLOR_DANGER

        cabeca = ft.Row([
            ft.Column([
                ft.Text("Mais recente" if acompanhando else "Selecionado", size=11, color=TEXT_MUTED),
                ft.Text(f"#{rid}", size=26, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
            ], spacing=2, expand=True),
            ft.Container(
                content=ft.Text("Válido" if passou else "Inválido", size=12, weight=ft.FontWeight.BOLD, color=cor_grupo),
                bgcolor=BG_INPUT, border_radius=20, padding=ft.padding.symmetric(horizontal=14, vertical=6),
            ),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER)

        acoes = ft.Row([
            ft.OutlinedButton("Abrir na GC", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=lambda e: abrir_report(rid),
                              tooltip="Abre este report no navegador", style=_estilo_contorno(COLOR_BRAND)),
            ft.OutlinedButton("Copiar URL", icon=ft.Icons.CONTENT_COPY_ROUNDED, on_click=lambda e: copiar_url(rid),
                              tooltip="Copia o link deste report", style=_estilo_contorno(TEXT_MAIN)),
        ], spacing=8, wrap=True)

        blocos = [
            cabeca,
            ft.Divider(height=1, color=BORDER_COLOR),
            _bloco_info("Resultado do robô", status, cor_do_status(status)),
            _bloco_info("Motivo", _motivo(desc)),
            ft.Row([
                ft.Container(content=_bloco_info("Jogador reportado", nick), expand=True),
                ft.Container(content=_bloco_info("Partida", partida), expand=True),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
        ]
        if original:
            blocos.append(_bloco_info("Duplicado de", f"#{original}"))
        blocos.append(_bloco_info("Provas", provas or "Sem provas anexadas"))
        blocos.append(acoes)
        detalhe_corpo.controls = blocos

    painel_detalhe = ft.Container(
        content=ft.Column([detalhe_corpo], spacing=0),
        expand=True, bgcolor=BG_SURFACE, border_radius=14, padding=ft.padding.only(left=22, right=12, top=20, bottom=16),
    )

    # Sem rolagem na coluna da página: só a linha lista/detalhe tem expand vertical.
    corpo_triagem = ft.Row([secao_resultados, painel_detalhe], spacing=14, expand=True,
                           vertical_alignment=ft.CrossAxisAlignment.START)

    log_tile = ft.ExpansionTile(
        title=ft.Text("Atividade do robô", size=13, color=TEXT_MAIN),
        subtitle=lbl_log_ultimo,
        controls=[ft.Container(content=txt_logs, bgcolor=BG_BASE, padding=12, border_radius=8, height=150)],
        initially_expanded=False,
        bgcolor=BG_SURFACE, collapsed_bgcolor=BG_SURFACE,
        shape=ft.RoundedRectangleBorder(radius=14), collapsed_shape=ft.RoundedRectangleBorder(radius=14),
    )

    pagina_triagem = ft.Column([
        barra_comando,
        aviso_login,
        faixa_estado,
        corpo_triagem,
        log_tile,
    ], spacing=12, expand=True)

    def _pagina_em_breve(icone, titulo, descricao):
        return ft.Column([
            _cabecalho_pagina(titulo, descricao),
            ft.Container(
                content=ft.Column([
                    ft.Icon(icone, size=48, color=TEXT_MUTED),
                    ft.Text("Em desenvolvimento", size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                    ft.Text("Esta seção ainda não está disponível nesta versão.", size=13, color=TEXT_MUTED),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                alignment=ft.alignment.center, expand=True,
            ),
        ], spacing=16, expand=True)

    pagina_rp = _pagina_em_breve(ft.Icons.PAID_ROUNDED, "Devolver RP", "Devolução de RP por partida")

    # ==========================================
    # PÁGINA: HISTÓRICO GC (dashboard por período)
    # ==========================================
    CH_GRAFICO = 220
    LARG_BARRA = 14
    cores_grupo = {
        "aprovados": COLOR_SUCCESS, "smurf": "#b8a7d1", "sem_prova": "#e07070",
        "hack": "#d9b08c", "link": "#9bb8d6", "outros": "#5e5e5e",
    }
    grupos_visiveis = {g[0] for g in relatorio.GRUPOS}
    periodo_hist = {"atual": "mes"}
    chips_grupo = {}
    chips_periodo = {}
    nomes_periodo = dict(relatorio.PERIODOS)
    kpis_hist = ft.Row(spacing=14)
    grafico_hist = ft.Row(spacing=4, vertical_alignment=ft.CrossAxisAlignment.END)
    eixo_hist = ft.Row(spacing=0)
    legenda_hist = ft.Row(spacing=18, wrap=True)
    lbl_pico_hist = ft.Text("", size=12, color=TEXT_MUTED)

    def _alternar_grupo(chave):
        if chave in grupos_visiveis and len(grupos_visiveis) > 1:
            grupos_visiveis.discard(chave)
        else:
            grupos_visiveis.add(chave)
        atualizar_estatisticas()

    def _definir_periodo(chave):
        periodo_hist["atual"] = chave
        atualizar_estatisticas()

    def _chip_grupo(chave, rotulo):
        ponto = ft.Container(width=8, height=8, border_radius=4, bgcolor=cores_grupo[chave])
        texto = ft.Text(rotulo, size=13, color=TEXT_MAIN)
        cont = ft.Container(
            content=ft.Row([ponto, texto], spacing=8, tight=True),
            padding=ft.padding.symmetric(horizontal=14, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _alternar_grupo(k), ink=True,
        )
        chips_grupo[chave] = (cont, ponto, texto)
        return cont

    def _chip_periodo(chave, rotulo):
        texto = ft.Text(rotulo, size=13, color=TEXT_MUTED)
        cont = ft.Container(
            content=texto, padding=ft.padding.symmetric(horizontal=16, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _definir_periodo(k), ink=True,
        )
        chips_periodo[chave] = (cont, texto)
        return cont

    def _kpi(titulo, valor, detalhe, cor):
        return ft.Container(
            content=ft.Column([
                ft.Container(width=28, height=3, bgcolor=cor, border_radius=2),
                ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
                ft.Text(valor, size=28, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                ft.Text(detalhe, size=12, color=TEXT_MUTED),
            ], spacing=6),
            bgcolor=BG_SURFACE, padding=18, border_radius=14, shadow=SOMBRA, expand=True,
        )

    def atualizar_estatisticas(*args):
        periodo = periodo_hist["atual"]
        serie = relatorio.serie_periodo(config_data, periodo)
        totais = {g[0]: 0 for g in relatorio.GRUPOS}
        barras_dados = []
        for rotulo, grupos in serie:
            valores = {}
            for chave, _r, _m in relatorio.GRUPOS:
                totais[chave] += grupos.get(chave, 0)
                valores[chave] = grupos.get(chave, 0) if chave in grupos_visiveis else 0
            barras_dados.append((rotulo, valores, sum(valores.values())))

        total = sum(totais.values())
        n = len(barras_dados)
        media = total / n if n else 0
        pico_rotulo, pico_valor = max(((r, t) for r, _v, t in barras_dados), key=lambda x: x[1], default=("—", 0))
        pct_aprov = round(totais["aprovados"] * 100 / total) if total else 0
        nome_periodo = nomes_periodo[periodo]

        kpis_hist.controls = [
            _kpi("Total no período", str(total), nome_periodo, COLOR_BRAND),
            _kpi("Média por barra", f"{media:.1f}".replace(".", ","), "Reports tratados em cada barra", "#a3a3a3"),
            _kpi("Pico", str(pico_valor), f"Em {pico_rotulo}", "#d9b08c"),
            _kpi("Aprovados", f"{pct_aprov}%", f"{totais['aprovados']} reports válidos", COLOR_SUCCESS),
        ]

        maximo = max([t for _r, _v, t in barras_dados] + [1])
        barras, eixo = [], []
        passo = max(1, -(-n // 8))  # um rótulo a cada `passo` barras, no máximo cerca de 8 rótulos
        for i, (rotulo, valores, _soma) in enumerate(barras_dados):
            segmentos = []
            for chave, _r, _m in relatorio.GRUPOS:
                v = valores[chave]
                if v:
                    altura = max(2, round(v * CH_GRAFICO / maximo))
                    segmentos.append(ft.Container(height=altura, width=LARG_BARRA, bgcolor=cores_grupo[chave]))
            if not segmentos:
                segmentos = [ft.Container(height=3, width=LARG_BARRA, bgcolor="#1f1f1f", border_radius=2)]
            barras.append(ft.Column(list(reversed(segmentos)), spacing=0, height=CH_GRAFICO,
                                    alignment=ft.MainAxisAlignment.END, width=LARG_BARRA))
            if i % passo == 0:
                eixo.append(ft.Container(width=(LARG_BARRA + 4) * passo,
                                         content=ft.Text(rotulo, size=11, color=TEXT_MUTED, no_wrap=True)))
        grafico_hist.controls = barras
        eixo_hist.controls = eixo
        lbl_pico_hist.value = f"Máximo por barra: {maximo}"

        legenda_hist.controls = [
            ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cores_grupo[c]),
                    ft.Text(r, size=12, color=TEXT_MUTED)], spacing=6, tight=True)
            for c, r, _m in relatorio.GRUPOS
        ]

        for chave, (cont, texto) in chips_periodo.items():
            ativo = chave == periodo
            cont.bgcolor = COLOR_BRAND if ativo else BG_CARD
            texto.color = BG_BASE if ativo else TEXT_MUTED
            texto.weight = ft.FontWeight.BOLD if ativo else ft.FontWeight.NORMAL
        for chave, (cont, ponto, texto) in chips_grupo.items():
            ativo = chave in grupos_visiveis
            cont.bgcolor = ft.Colors.with_opacity(0.14, cores_grupo[chave]) if ativo else BG_CARD
            ponto.bgcolor = cores_grupo[chave] if ativo else BORDER_HOVER
            texto.color = TEXT_MAIN if ativo else TEXT_MUTED
        page.update()

    periodos_controles = ft.Row([_chip_periodo(c, r) for c, r in relatorio.PERIODOS], spacing=8, wrap=True)
    grupos_controles = ft.Row([_chip_grupo(c, r) for c, r, _m in relatorio.GRUPOS], spacing=8, wrap=True)

    pagina_estatisticas = ft.Column([
        ft.Row([
            ft.Column([
                ft.Text("HISTÓRICO GC", size=11, weight=ft.FontWeight.BOLD, color=COLOR_BRAND),
                ft.Text("Reports tratados", size=26, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ], spacing=4),
            periodos_controles,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, wrap=True),
        grupos_controles,
        kpis_hist,
        ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("Reports por período", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                    lbl_pico_hist,
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(content=grafico_hist, height=CH_GRAFICO + 4),
                eixo_hist,
                legenda_hist,
            ], spacing=14),
            bgcolor=BG_SURFACE, padding=22, border_radius=14, shadow=SOMBRA,
        ),
    ], spacing=18, scroll=ft.ScrollMode.AUTO, expand=True)

    # ==========================================
    # PÁGINA: CONFIGURAÇÕES
    # ==========================================
    def _linha_config(titulo, descricao, controle):
        return ft.Row([
            ft.Column([
                ft.Text(titulo, size=14, color=TEXT_MAIN),
                ft.Text(descricao, size=12, color=TEXT_MUTED),
            ], spacing=2, expand=True),
            controle,
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def _secao_config(titulo, filhos):
        return ft.Container(
            content=ft.Column([_rotulo_secao(titulo)] + filhos, spacing=16),
            bgcolor=BG_SURFACE, padding=22, border_radius=14,
        )

    val_nav.width = 220
    val_qtd.width = 220
    pagina_config = ft.Column([
        _cabecalho_pagina("Configurações", "Execução do robô e interface"),
        _secao_config("Execução", [
            _linha_config("Modo fantasma", "Roda sem janela. Se faltar login, a janela abre sozinha e volta ao fantasma depois.", cfg_fantasma),
            _linha_config("Navegador", "Navegador usado pelo robô.", val_nav),
            _linha_config("Quantidade máxima", "Deixe vazio para tratar todos os reports da data.", val_qtd),
        ]),
        _secao_config("Interface", [cfg_smurfs, cfg_logs]),
    ], spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)

    # ==========================================
    # NAVEGAÇÃO LATERAL E MONTAGEM
    # ==========================================
    paginas = {
        "triagem": pagina_triagem,
        "rp": pagina_rp,
        "historico": pagina_estatisticas,
        "config": pagina_config,
    }
    conteudo = ft.Container(content=pagina_triagem, expand=True, padding=ft.padding.only(left=24, right=24, top=20, bottom=16))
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
            atualizar_estatisticas()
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
            _item_rail("triagem", ft.Icons.FACT_CHECK_ROUNDED, "Triagem", "Triagem dos reports do dia"),
            _item_rail("historico", ft.Icons.BAR_CHART_ROUNDED, "Histórico", "Histórico GC: resultados e motivos de invalidação"),
            _item_rail("rp", ft.Icons.PAID_ROUNDED, "Devolver RP", "Devolução de RP por partida (em desenvolvimento)"),
            _item_rail(None, ft.Icons.BOLT_ROUNDED, "Invalidação", "Invalidação em massa: cole os IDs dos reports", acao=lambda: abrir_modal_massa(None)),
            ft.Container(expand=True),
            _item_rail("config", ft.Icons.SETTINGS_ROUNDED, "Config", "Modo fantasma, navegador, quantidade e interface"),
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        width=88, bgcolor=BG_SURFACE, padding=ft.padding.symmetric(vertical=12),
        border=ft.border.only(right=ft.border.BorderSide(1, BORDER_COLOR)),
    )

    # A inicial vem do primeiro nome; garante que exista já na abertura.
    if not (val_inicial.value or "").strip():
        val_inicial.value = (val_nome.value or "").strip().split(" ")[0]

    _marcar_rail("triagem")
    page.add(ft.Row([rail, conteudo], expand=True, spacing=0))
    atualizar_layout_colunas()

if __name__ == "__main__":
    ft.app(target=main)