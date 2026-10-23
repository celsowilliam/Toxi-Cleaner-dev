import time
from toxigarga_core.seguranca import checar_elemento
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

# Serve apenas para guardar a memória do app.py (não apague)
MEMORIA_REPORTS_VISTOS = set()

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
    
    dropdown = Select(select_el)
    
    # Decide qual opção escolher
    if eh_duplicado:
        try:
            dropdown.select_by_visible_text("Insuficiente")
        except:
            for option in dropdown.options:
                if "insuficiente" in option.text.lower():
                    dropdown.select_by_visible_text(option.text)
                    break
    else:
        dropdown.select_by_visible_text(config["resultado_invalido_texto_opcao"])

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
                    time.sleep(0.5)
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
            time.sleep(0.5)
            checar_elemento(botao_salvar)  # trava: nunca "Remover Última Punição"
            driver.execute_script("arguments[0].click();", botao_salvar)
            time.sleep(1)
        except Exception as e:
            print(f"Aviso: Falha ao tentar clicar em Salvar: {e}")
            
    else:
        # Se a staff cancelar no modal, a invalidação para aqui (o robô registra como cancelado).
        if callback_aguardar_manual and not callback_aguardar_manual():
            raise RuntimeError("Validação manual cancelada pela staff")
