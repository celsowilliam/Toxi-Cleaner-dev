import time
from toxigarga_core.seguranca import checar_elemento
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

# Serve apenas para guardar a memória do app.py (não apague)
MEMORIA_REPORTS_VISTOS = set()

def _norm(texto):
    return " ".join((texto or "").split()).lower()


def _gravado_na_pagina(driver, comentario):
    """True/False se o comentário aparece no bloco "Resultado do Report" (o que a GC guardou); None se não dá para saber
    (página sem esse bloco ou sem leitura), caso em que o robô não acusa erro."""
    try:
        corpo = _norm(driver.find_element(By.TAG_NAME, "body").text)
    except Exception:
        return None
    ini = corpo.find("resultado do report")
    if ini == -1:
        return None
    fim = corpo.find("resultado da analise", ini)
    if fim == -1:
        fim = corpo.find("resultado da análise", ini)
    bloco = corpo[ini: fim if fim != -1 else len(corpo)]
    alvo = _norm(comentario)
    return alvo in bloco or (len(alvo) > 12 and alvo[:12] in bloco)


def _esperar_gravacao(driver, comentario, limite=5.0):
    """Espera o comentário aparecer; sem aparecer, recarrega a página e espera mais um pouco antes de dizer que não gravou."""
    for recarregar in (False, True):
        if recarregar:
            try:
                driver.refresh()
            except Exception:
                return None
        fim = time.monotonic() + (limite if not recarregar else limite + 3)
        while True:
            visto = _gravado_na_pagina(driver, comentario)
            if visto is None or visto:
                return visto
            if time.monotonic() >= fim:
                break
            time.sleep(0.5)
    return False


def _escolher_resultado(select_el, config, eh_duplicado):
    dropdown = Select(select_el)
    # Decide qual opção escolher
    if eh_duplicado:
        try:
            dropdown.select_by_visible_text("Insuficiente")
        except Exception:
            for option in dropdown.options:
                if "insuficiente" in option.text.lower():
                    dropdown.select_by_visible_text(option.text)
                    break
    else:
        dropdown.select_by_visible_text(config["resultado_invalido_texto_opcao"])


def _preencher_de_novo(driver, config, comentario, eh_duplicado):
    """Reescolhe o resultado e reescreve o comentário (segunda tentativa de salvar)."""
    select_el = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, "reportResult")))
    _escolher_resultado(select_el, config, eh_duplicado)
    campo = driver.find_element(By.NAME, "staffComments")
    campo.clear()
    campo.send_keys(comentario)
    campo.send_keys(Keys.TAB)
    time.sleep(0.5)


def marcar_como_invalido(driver, config, inicial_staff, modo_automatico, callback_aguardar_manual=None, eh_duplicado=False, eh_hack=False, motivo=None):
    
    # 1. PREENCHIMENTO DO FORMULÁRIO 
    try:
        select_el = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "reportResult"))
        )
    except Exception:
        select_el = driver.find_element(
            By.XPATH,
            "//*[contains(text(),'Resultado da analise') or contains(text(),'Resultado da análise')]/following::select[1]"
        )
    
    _escolher_resultado(select_el, config, eh_duplicado)

    # 2. Campo "Comentários da Staff"
    comentario = config["comentario_staff_template"].format(inicial=inicial_staff)
    if motivo:
        comentario = f"{comentario} - {motivo}"
        
    try:
        campo_comentario = driver.find_element(By.NAME, "staffComments")
    except Exception:
        campo_comentario = driver.find_element(
            By.XPATH,
            "//*[contains(text(),'Coment') and contains(text(),'Staff')]/following::textarea[1]"
        )
    
    campo_comentario.clear()
    campo_comentario.send_keys(comentario)
    campo_comentario.send_keys(Keys.TAB)
    time.sleep(0.5)

    # 3. CLIQUES AUTOMÁTICOS
    if modo_automatico:
        
        # --- BLOCO SILENCIOSO (PULA NOTIFICAÇÃO AMARELA) ---
        if eh_duplicado or eh_hack:
            print("🤖 [Invalidação Silenciosa] Pulando notificação amarela...")
            
        # --- BLOCO NORMAL (CLICA NOTIFICAR JOGADOR) ---
        else:
            sucesso_notificar = False
            for tentativa in range(3):
                try:
                    xpath_notificar = "//button[contains(@class, 'btn-warning')]"
                    botao_notificar = WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, xpath_notificar))
                    )
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", botao_notificar)
                    checar_elemento(botao_notificar)  # trava: nunca "Remover Última Punição"
                    driver.execute_script("arguments[0].click();", botao_notificar)
                    
                    sucesso_notificar = True
                    time.sleep(1)
                    break
                except Exception:
                    time.sleep(2)
                    
            if not sucesso_notificar:
                print("❌ Erro ao clicar no botão amarelo.")

        # --- FINALIZAÇÃO: SALVAR (AZUL) ---
        try:
            botao_salvar = WebDriverWait(driver, 3).until(
                EC.presence_of_element_located((By.XPATH, "//button[contains(normalize-space(), 'Salvar')]"))
            )
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", botao_salvar)
            checar_elemento(botao_salvar)  # trava: nunca "Remover Última Punição"
            driver.execute_script("arguments[0].click();", botao_salvar)
            time.sleep(1)
        except Exception as e:
            print(f"Aviso: Falha ao tentar clicar em Salvar: {e}")
        # Só vale como feito se a GC realmente guardou o comentário (antes o robô seguia para o próximo report sem conferir
        # e um Salvar que não pegou passava batido). Uma nova tentativa; se ainda assim não gravar, acusa erro.
        if _esperar_gravacao(driver, comentario) is False:
            try:
                _preencher_de_novo(driver, config, comentario, eh_duplicado)
                botao_salvar = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, "//button[contains(normalize-space(), 'Salvar')]")))
                checar_elemento(botao_salvar)
                driver.execute_script("arguments[0].click();", botao_salvar)
            except Exception as e:
                print(f"Aviso: segunda tentativa de Salvar falhou: {e}")
            if _esperar_gravacao(driver, comentario) is False:
                raise RuntimeError("A GC não gravou o resultado do report (Salvar não confirmado)")
            
    else:
        # Se a staff cancelar no modal, a invalidação para aqui (o robô registra como cancelado).
        if callback_aguardar_manual and not callback_aguardar_manual():
            raise RuntimeError("Validação manual cancelada pela staff")
