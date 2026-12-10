"""
Módulo Scraper - GC ToxiCleaner
Responsável pela navegação na Gamers Club, raspagem de dados das telas
e execução das checagens primárias (Anti-Duplicado e Tags de Toxicidade).
"""
import re
import time
from datetime import datetime
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException

# Importação condicional da IA Fiscalizadora
try:
    from modulos.toxi.bot.ia_validator import audit_smurf_hack_report
except ImportError:
    audit_smurf_hack_report = None


# ==============================================================
# 1. MEMÓRIA ANTI-DUPLICADO DA SESSÃO
# ==============================================================
from modulos.toxi.bot.duplicados import MemoriaDuplicados, avaliar_duplicado

# Original = menor número do grupo (reportado + partida + prova); ver duplicados.py.
memoria_duplicados = MemoriaDuplicados()


def limpar_memoria_duplicados():
    """Chamar no início de cada rodada: a memória não dura entre rodadas."""
    memoria_duplicados.limpar()


# ==============================================================
# 2. PROCESSAMENTO DE TEXTO, TAGS E IA
# ==============================================================
def gerar_resumo_descricao(texto_descricao):
    """Lê a descrição da denúncia e identifica categorias de toxicidade por palavras-chave."""
    if not texto_descricao:
        return "Sem descrição"
        
    palavras_alvo = {
        "Racismo": ["racista", "racistas", "racismo", "macaco", "preto", "nigger", "nigga"],
        "Xenofobia": ["xenofobico", "xenofóbico", "xenofobicos", "xenofobia", "xenofóbica", "boludo"],
        "Homofobia": ["homofobico", "homofóbico", "homofobia", "homofóbicos", "viado", "bicha"],
        "Antijogo": ["antijogo", "anti-jogo", "anti jogo", "baitaram", "bait", "entregaram", "entregou", "base", "afk"],
        "Troll": ["troll", "trolou", "trollando", "trol", "trollaram"],
        "Tóxico": ["toxico", "tóxico", "toxicidade", "xingou", "ofendeu", "ofensa", "ofensas", "piadas de mal gosto"]
    }

    resumo = []
    texto_lower = texto_descricao.lower()

    for categoria, palavras in palavras_alvo.items():
        if any(p in texto_lower for p in palavras):
            resumo.append(categoria)

    return ", ".join(resumo) if resumo else "Outros/Sem tags"


# Termos que indicam um report "silencioso" (hack/smurf) quando aparecem no corpo da página.
PADRAO_SILENCIOSO = re.compile(
    r"\b(hack\w*|wall\w*|wh|xit\w*|chit\w*|cheat\w*|aimbot|spinbot|macro|script|smurf\w*)\b"
)


REGEX_SMURF = re.compile(r"\bsmurf\w*")
REGEX_HACK = re.compile(r"\b(hack\w*|wall\w*|wh|xit\w*|chit\w*|cheat\w*|aimbot|spinbot|macro|script)\b")


def classificar_silencioso(descricao, provas, corpo):
    """Rótulo do report silencioso: 'Hack', 'Smurf' ou 'Hack/Smurf'.
    Procura primeiro na descrição e nas provas (texto do staff); se não achar, usa o corpo da página."""
    for texto in (f"{descricao} {provas}", corpo):
        tem_smurf = bool(REGEX_SMURF.search(texto))
        tem_hack = bool(REGEX_HACK.search(texto))
        if tem_smurf and tem_hack:
            return "Hack/Smurf"
        if tem_smurf:
            return "Smurf"
        if tem_hack:
            return "Hack"
    return "Hack"


def texto_corpo(driver):
    """Texto da página em minúsculas (vazio se a leitura falhar)."""
    try:
        return driver.find_element(By.TAG_NAME, "body").text.lower()
    except Exception:
        return ""


def consultar_ia_report(descricao_completa):
    """
    Pergunta à IA se um report marcado como hack/smurf também tem toxicidade.
    Retorna o dict da IA ({"decisao": ..., "motivo": ...}) ou None se a IA não estiver disponível.
    """
    if audit_smurf_hack_report is None:
        return None
    return audit_smurf_hack_report(
        "Report silencioso (termo de hack/smurf detectado no corpo da página)",
        descricao_completa,
    )


# ==============================================================
# 3. NAVEGAÇÃO E AUTOMAÇÃO SELENIUM
# ==============================================================
def ir_para_pendentes(driver, config, timeout=30):
    """Navega para a página de reports pendentes e aguarda o carregamento."""
    driver.get(config["url_pendentes"])
    WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((By.XPATH, "//table | //*[contains(text(),'REPORTS PENDENTES')]"))
    )

def esta_logado(driver, config, timeout=6):
    """Verifica se a sessão do usuário está ativa na Gamers Club."""
    driver.get(config["url_pendentes"])
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, "//table | //*[contains(text(),'REPORTS PENDENTES')]"))
        )
        return True
    except TimeoutException:
        return False

def login_em_andamento(url_atual, url_pendentes):
    """True se a janela está numa tela de login que o robô NÃO pode recarregar: qualquer site que não seja o da GC
    (Google, Steam...) ou uma página de login da própria GC. Na verificação em duas etapas (aprovar no celular) não há
    campo de senha na tela; navegar nesse momento derruba o login e volta ao e-mail. Na dúvida, não navega."""
    from urllib.parse import urlparse
    try:
        atual, alvo = urlparse(str(url_atual or "")), urlparse(str(url_pendentes or ""))
    except ValueError:
        return True
    if not atual.hostname:
        return False   # about:blank / janela nova: pode seguir para a GC
    if atual.hostname != alvo.hostname:
        return True
    return any(p in atual.path.lower() for p in ("login", "signin", "auth", "oauth"))

def _texto_header(cell):
    return (cell.text or "").strip().upper()

def _obter_linhas_dados(tabela):
    linhas = tabela.find_elements(By.XPATH, ".//tbody//tr")
    if linhas:
        return linhas
    todas = tabela.find_elements(By.XPATH, ".//tr")
    return [tr for tr in todas if not tr.find_elements(By.XPATH, "./th")]

def _esperar_linhas_carregarem(driver, timeout=15):
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: any(_obter_linhas_dados(t) for t in d.find_elements(By.XPATH, "//table"))
        )
    except TimeoutException:
        pass 

def _ler_numero_e_data(driver, indice, idx_numero, idx_criado, linha=None, tentativas=3):
    """Lê (número, data) da linha `indice` da tabela de pendentes.
    A primeira tentativa usa o elemento `linha` (barato); em erro de elemento obsoleto (a tabela é
    redesenhada durante o scroll infinito) relê a linha do zero pelo índice. Devolve None se,
    depois das tentativas, ainda não foi possível ler. Texto vazio nas células conta como falha de
    leitura (linha ainda sendo preenchida)."""
    for tentativa in range(tentativas):
        try:
            if tentativa == 0 and linha is not None:
                alvo = linha
            else:
                tabelas = driver.find_elements(By.XPATH, "//table")
                tabela = max(tabelas, key=lambda t: len(_obter_linhas_dados(t)))
                linhas_atuais = _obter_linhas_dados(tabela)
                if indice >= len(linhas_atuais):
                    return None
                alvo = linhas_atuais[indice]
            celulas = alvo.find_elements(By.XPATH, "./td")
            if len(celulas) <= max(idx_criado, idx_numero):
                return None
            numero = celulas[idx_numero].text.strip()
            criado = celulas[idx_criado].text.strip()
            if numero and criado:
                partes = criado.split()
                return numero, (partes[0] if partes else ""), criado
        except StaleElementReferenceException:
            pass
        except Exception:
            pass
        if tentativa < tentativas - 1:
            time.sleep(0.3)
    return None


def _esperar_novas_linhas(driver, quantidade_antes, timeout=1.5):
    """Depois de rolar, espera a tabela ganhar linhas (em vez de uma pausa fixa de 1,5 s). Se ela não crescer,
    espera o tempo máximo, como antes; a conferência final de linhas da listagem continua a mesma."""
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        try:
            tabelas = driver.find_elements(By.XPATH, "//table")
            if tabelas and len(_obter_linhas_dados(max(tabelas, key=lambda t: len(_obter_linhas_dados(t))))) > quantidade_antes:
                return
        except Exception:
            pass
        time.sleep(0.1)


def listar_reports_do_dia(driver, data_str, max_scrolls=150):
    """
    Realiza o scroll infinito na tabela de pendentes e extrai todos os IDs dos reports
    que pertencem à data selecionada.

    O diagnóstico traz `ignoradas` (linhas que não puderam ser lidas, mesmo com releitura),
    `recuperadas` (linhas do dia achadas só na conferência final) e `linhas_do_dia_na_tabela`,
    para o chamador registrar qualquer divergência.
    """
    encontrados_ordem = []
    encontrados_set = set()
    diagnostico = {
        "tabelas_na_pagina": 0, "linhas_na_tabela_escolhida": 0,
        "amostra_datas": [], "scrolls_realizados": 0, "paginas_percorridas": 1,
        "ignoradas": 0, "recuperadas": 0, "linhas_do_dia_na_tabela": 0, "divergencia": "",
    }

    _esperar_linhas_carregarem(driver, timeout=15)

    tabelas = driver.find_elements(By.XPATH, "//table")
    if not tabelas:
        raise RuntimeError("Não encontrei nenhuma <table> na página de pendentes.")

    diagnostico["tabelas_na_pagina"] = len(tabelas)

    tabela = max(tabelas, key=lambda t: len(_obter_linhas_dados(t)))
    headers = tabela.find_elements(By.XPATH, ".//thead//th")
    if not headers:
        headers = tabela.find_elements(By.XPATH, ".//tr[1]/th | .//tr[1]/td")

    idx_criado, idx_numero = None, None
    for i, h in enumerate(headers):
        texto = _texto_header(h)
        if "CRIADO" in texto: idx_criado = i
        if texto == "#": idx_numero = i

    if idx_criado is None or idx_numero is None:
        raise RuntimeError("Não encontrei as colunas '#' e/ou 'CRIADO' na tabela...")

    linhas_processadas = 0
    tentativas_sem_novas_linhas = 0
    viu_data_alvo, terminou_bloco = False, False
    ignoradas = set()

    for scroll in range(max_scrolls):
        tabelas = driver.find_elements(By.XPATH, "//table")
        tabela = max(tabelas, key=lambda t: len(_obter_linhas_dados(t)))
        linhas = _obter_linhas_dados(tabela)

        if scroll == 0:
            diagnostico["linhas_na_tabela_escolhida"] = len(linhas)

        if len(linhas) == linhas_processadas:
            tentativas_sem_novas_linhas += 1
            if tentativas_sem_novas_linhas >= 3: break
        else:
            tentativas_sem_novas_linhas = 0

        for i in range(linhas_processadas, len(linhas)):
            lido = _ler_numero_e_data(driver, i, idx_numero, idx_criado, linha=linhas[i])
            if lido is None:
                ignoradas.add(i)  # será tentada de novo na conferência final
                continue
            numero, data_da_linha_str, texto_criado = lido

            if scroll == 0 and len(diagnostico["amostra_datas"]) < 5:
                diagnostico["amostra_datas"].append(texto_criado)

            if data_da_linha_str == data_str:
                viu_data_alvo = True
                if numero not in encontrados_set:
                    encontrados_set.add(numero)
                    encontrados_ordem.append(numero)
            elif viu_data_alvo:
                terminou_bloco = True
                break

        linhas_processadas = len(linhas)
        diagnostico["scrolls_realizados"] = scroll + 1
        diagnostico["paginas_percorridas"] = scroll + 1 

        if terminou_bloco: break

        try:
            driver.execute_script("arguments[0].scrollIntoView(true);", linhas[-1])
            _esperar_novas_linhas(driver, len(linhas), timeout=1.5)
        except Exception:
            time.sleep(1)

    # Conferência final: relê TODAS as linhas já carregadas (sem depender do avanço incremental do
    # laço acima), para não perder linhas que estavam obsoletas/vazias no momento da primeira leitura.
    tabelas = driver.find_elements(By.XPATH, "//table")
    tabela = max(tabelas, key=lambda t: len(_obter_linhas_dados(t)))
    linhas_finais = _obter_linhas_dados(tabela)
    total_linhas = len(linhas_finais)
    do_dia_dom = []
    ainda_ignoradas = 0
    for i in range(total_linhas):
        lido = _ler_numero_e_data(driver, i, idx_numero, idx_criado, linha=linhas_finais[i])
        if lido is None:
            ainda_ignoradas += 1
            continue
        if lido[1] == data_str:
            do_dia_dom.append(lido[0])
    recuperadas = [n for n in do_dia_dom if n not in encontrados_set]
    if recuperadas:
        # mantém a ordem da tabela: o que o DOM mostra primeiro, depois o que só o laço viu
        ordem = list(dict.fromkeys(do_dia_dom + encontrados_ordem))
        encontrados_ordem = ordem
        encontrados_set = set(ordem)
    diagnostico["ignoradas"] = ainda_ignoradas
    diagnostico["recuperadas"] = len(recuperadas)
    diagnostico["linhas_do_dia_na_tabela"] = len(do_dia_dom)
    if recuperadas:
        diagnostico["divergencia"] = (f"{len(recuperadas)} linha(s) do dia estavam fora da primeira leitura e "
                                      f"foram recuperadas: {', '.join(recuperadas[:10])}")
    if ainda_ignoradas:
        diagnostico["divergencia"] = (diagnostico["divergencia"] + " | " if diagnostico["divergencia"] else "") + \
            f"{ainda_ignoradas} linha(s) da tabela não puderam ser lidas"

    return encontrados_ordem, diagnostico


_MARCAS_REPORT = ("//*[contains(text(),'ANALISANDO REPORT') or contains(text(),'Provas') or contains(text(),'Descrição do Report') "
                  "or contains(text(),'Jogadores reportados') or contains(text(),'Link da Partida')]")


class ErroAbrirReport(TimeoutException):
    """A página do report não mostrou o conteúdo esperado (a mensagem traz o endereço e o título para o log)."""


class ReportIndisponivel(ErroAbrirReport):
    """A GC devolveu a lista de pendentes em vez do report (já tratado, apagado ou em análise por outro staff)."""


class ReportTrocado(ErroAbrirReport):
    """A página aberta não é a do report pedido. Depois de Salvar, a GC volta uma página no histórico do navegador, e essa
    volta pode cair em cima do report seguinte: ler ou gravar sem conferir atinge outro report."""


_RE_CABECALHO = re.compile(r"analisando\s+report(?:\s+id)?\s*:?\s*#?\s*(\d+)", re.IGNORECASE)
ESPERA_CABECALHO_SEG = 5
TENTATIVAS_ABRIR = 3


def numero_na_pagina(texto):
    """Número do cabeçalho 'ANALISANDO REPORT ID: N' no texto da página, ou None."""
    achado = _RE_CABECALHO.search(texto or "")
    return achado.group(1) if achado else None


def numero_do_report_aberto(driver):
    try:
        return numero_na_pagina(driver.find_element(By.TAG_NAME, "body").text)
    except Exception:
        return None


def _erro_trocado(numero, aberto):
    onde = f"era a do report #{aberto}" if aberto else "sem número na página"
    return ReportTrocado(f"a página aberta não é a do report #{numero} ({onde})")


def exigir_report(driver, numero):
    """Levanta ReportTrocado se a página aberta não provar que é a do report `numero`."""
    aberto = numero_do_report_aberto(driver)
    if aberto != str(numero):
        raise _erro_trocado(numero, aberto)


def _esperar_cabecalho(driver, limite=ESPERA_CABECALHO_SEG, passo=0.2):
    """Número do report aberto assim que o cabeçalho aparecer; None se não aparecer no prazo."""
    fim = time.monotonic() + limite
    while True:
        aberto = numero_do_report_aberto(driver)
        if aberto is not None or time.monotonic() >= fim:
            return aberto
        time.sleep(passo)


def _esperar_report(driver, numero, timeout, passo=0.5):
    """'ok' quando o report abriu; 'redirecionou' se a GC levou para outra página de toxicidade (a lista de pendentes);
    'tempo' se esgotou sem nenhum dos dois. Falha rápido no redirecionamento em vez de esperar o prazo inteiro."""
    limite = time.monotonic() + timeout
    fora = 0
    while time.monotonic() < limite:
        try:
            if driver.find_elements(By.XPATH, _MARCAS_REPORT):
                return "ok"
            url = (driver.current_url or "").lower()
        except Exception:
            url = ""
        if url and f"/analisar/{numero}" not in url and "login" not in url and "/admin/toxicidade" in url:
            fora += 1
            if fora >= 3:
                return "redirecionou"
        else:
            fora = 0
        time.sleep(passo)
    return "tempo"


def abrir_report_por_id(driver, config, numero, timeout=30):
    """Abre o report e só devolve quando o cabeçalho da página provar que é ele; senão levanta ReportTrocado."""
    aberto = None
    for _ in range(TENTATIVAS_ABRIR):
        _abrir_pagina_do_report(driver, config, numero, timeout)
        aberto = _esperar_cabecalho(driver)
        if aberto == str(numero):
            return
    raise _erro_trocado(numero, aberto)


def _abrir_pagina_do_report(driver, config, numero, timeout=30):
    """Abre a página individual de análise do report pelo ID. Se a GC mandar de volta à lista de pendentes, tenta mais
    uma vez e, se repetir, levanta ReportIndisponivel (em segundos, sem esperar o prazo). Se a página só não mostrar o
    conteúdo, recarrega UMA vez (lentidão/sessão) antes de desistir; ao desistir diz onde parou, sem o texto da página."""
    url = config["url_analisar_template"].format(id=numero)
    driver.get(url)
    estado = _esperar_report(driver, numero, timeout)
    if estado == "redirecionou":
        driver.get(url)
        estado = _esperar_report(driver, numero, 10)
        if estado == "redirecionou":
            raise ReportIndisponivel(f"a GC não abriu o report #{numero} e voltou para a lista de pendentes "
                                     f"(já tratado, apagado ou em análise por outro staff)")
    if estado == "ok":
        return
    try:
        driver.refresh()
        WebDriverWait(driver, max(10, timeout // 2)).until(EC.presence_of_element_located((By.XPATH, _MARCAS_REPORT)))
    except TimeoutException:
        try:
            onde = f"{driver.current_url.split('?')[0]} | título: {driver.title[:80]}"
        except Exception:
            onde = "página indisponível"
        raise ErroAbrirReport(f"o report #{numero} não carregou em {timeout + max(10, timeout // 2)}s ({onde})") from None

def _extrair_bloco_apos_rotulo(texto_completo, rotulo, proximos_rotulos):
    idx_inicio = texto_completo.find(rotulo)
    if idx_inicio == -1: return ""
    idx_inicio += len(rotulo)
    resto = texto_completo[idx_inicio:]

    idx_fim = len(resto)
    for prox in proximos_rotulos:
        pos = resto.find(prox)
        if pos != -1 and pos < idx_fim:
            idx_fim = pos

    return resto[:idx_fim].strip()

def _ler_texto_estavel(elemento, tentativas=8, intervalo=0.3):
    anterior = None
    for _ in range(tentativas):
        atual = elemento.text.strip()
        if atual == anterior and atual != "":
            return atual
        anterior = atual
        time.sleep(intervalo)
    return anterior or ""

def ler_report_atual(driver, report_id=None):
    """
    Raspagem completa da tela do report aberto:
    1. Extrai Provas e Descrição
    2. Extrai IDs do Reportante, Reportado e Partida via Regex
    3. Roda a checagem Anti-Duplicado (Memória + HTML/Texto)
    4. Mapeia as Tags de Toxicidade
    """
    if report_id is None:
        titulo = driver.find_element(By.XPATH, "//*[contains(text(),'ANALISANDO REPORT ID')]").text
        m = re.search(r"(\d+)", titulo)
        report_id = m.group(1) if m else None

    texto_provas = ""
    debug_contexto = ""

    try:
        label = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, "//label[normalize-space(text())='Provas']"))
        )
        valor_el = label.find_element(By.XPATH, "following-sibling::p[1]")
        texto_provas = _ler_texto_estavel(valor_el)
        debug_contexto = f"(via label>p) {texto_provas!r}"
    except Exception as e:
        debug_contexto = f"(método principal falhou: {e})"

    corpo_pagina = driver.find_element(By.TAG_NAME, "body").text
    # Antes da checagem de duplicado: a página de outro report casaria com ele mesmo na memória e viraria "duplicado".
    aberto = numero_na_pagina(corpo_pagina)
    if aberto != str(report_id):
        raise _erro_trocado(report_id, aberto)
    
    if not texto_provas:
        idx = corpo_pagina.find("Provas")
        if idx != -1:
            debug_contexto += f" | contexto bruto: {corpo_pagina[idx:idx + 300]!r}"
        texto_provas = _extrair_bloco_apos_rotulo(
            corpo_pagina, "Provas",
            ["Descrição do Report", "Descricao do Report", "Jogadores reportados", "Resultado da analise", "Resultado da análise"],
        )

    texto_descricao = _extrair_bloco_apos_rotulo(
        corpo_pagina, "Descrição do Report",
        ["Jogadores reportados", "Resultado da analise", "Resultado da análise"]
    )
    
    # --- 1. EXTRAÇÃO DE IDs PARA CHECAGEM ANTI-DUPLICADO E VARREDURA ---
    match_reportante = re.search(r"Perfil do Reportante:\s*(\d+)", corpo_pagina)
    id_reportante = match_reportante.group(1) if match_reportante else ""
    
    match_partida = re.search(r"Link da Partida\s*(\d+)", corpo_pagina)
    id_partida = match_partida.group(1) if match_partida else ""
    
    match_reportado = re.search(r"Jogador:\s*(\d+)", corpo_pagina)
    id_reportado = match_reportado.group(1) if match_reportado else ""
    
    match_nick = re.search(r"Jogador:\s*\d+\s*-\s*([^\n]+)", corpo_pagina)
    nick_reportado = match_nick.group(1).strip() if match_nick else ""

    # --- 2. RODA CHECAGEM ANTI-DUPLICADO ---
    # Memória da rodada (reportado + partida + prova) e citação '#NNNN' no texto; o original é sempre
    # o menor número, então só o de número maior vira duplicado (sem ciclo A->B->A).
    try:
        eh_duplicado, motivo_duplicado, id_original = avaliar_duplicado(
            memoria_duplicados, report_id=report_id, id_reportado=id_reportado, id_partida=id_partida,
            texto_provas=texto_provas, corpo_pagina=corpo_pagina, texto_descricao=texto_descricao,
        )
    except Exception:
        eh_duplicado, motivo_duplicado, id_original = False, "", None

    # --- 3. GERA AS TAGS DE RESUMO ---
    resumo_tags = gerar_resumo_descricao(texto_descricao)

    return {
        "report_id": report_id, 
        "texto_provas": texto_provas, 
        "resumo_desc": resumo_tags,
        "debug_contexto": debug_contexto,
        "eh_duplicado": eh_duplicado,       
        "motivo_duplicado": motivo_duplicado,
        "id_original": id_original,
        "descricao_completa": texto_descricao,
        "id_partida": id_partida,
        "nick_reportado": nick_reportado,
        "id_reportado": id_reportado,
    }