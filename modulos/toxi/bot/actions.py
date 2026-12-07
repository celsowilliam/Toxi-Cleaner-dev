import time
from toxigarga_core.acoes import classico, resolvido
from toxigarga_core.seguranca import checar_elemento
from modulos.toxi.bot.scraper import ReportTrocado, exigir_report, numero_do_report_aberto, _esperar_cabecalho
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

# Serve apenas para guardar a memória do app.py (não apague)
MEMORIA_REPORTS_VISTOS = set()

SELECT_DO_RESULTADO = ("//select[@id='reportResult'] | //*[contains(text(),'Resultado da analise') or "
                       "contains(text(),'Resultado da análise')]/following::select[1]")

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


def _conferir_alvo(driver, report_id):
    if report_id is not None:
        exigir_report(driver, report_id)


def _esperar_gravacao(driver, comentario, limite=5.0, report_id=None, config=None):
    """Espera o comentário aparecer; sem aparecer, recarrega a página e espera mais um pouco antes de dizer que não gravou.
    Com `report_id`, só vale o que estiver na página desse report: se a GC sair dela depois de Salvar, reabre pela URL."""
    alvo = None if report_id is None else str(report_id)
    for recarregar in (False, True):
        if recarregar:
            try:
                if alvo and config:
                    driver.get(config["url_analisar_template"].format(id=alvo))
                else:
                    driver.refresh()
            except Exception:
                return False if alvo else None
        fim = time.monotonic() + (limite if not recarregar else limite + 3)
        while True:
            if alvo:
                aberto = numero_do_report_aberto(driver)
                if aberto is not None and aberto != alvo:
                    break
                if aberto is None:      # saiu para a lista ou página em branco: nada aqui prova a gravação
                    if recarregar and time.monotonic() < fim:
                        time.sleep(0.5)     # a página reaberta ainda não mostrou o cabeçalho
                        continue
                    break
            visto = _gravado_na_pagina(driver, comentario)
            if visto or (visto is None and not alvo):
                return visto
            if time.monotonic() >= fim:
                break
            time.sleep(0.5)
    return False


def _escolher_resultado(select_el, config):
    Select(select_el).select_by_visible_text(config["resultado_invalido_texto_opcao"])


def motivo_do_comentario(categoria, config, id_original=None, link_print=None):
    """Parte final do comentário do robô. Duplicado aponta o report válido; sem acesso leva o link do print que prova."""
    if id_original:
        return f"Duplicado - {config['url_analisar_template'].format(id=id_original)}"
    if link_print:
        return f"Inválido - Sem acesso - {link_print}"
    return categoria


def _preencher_de_novo(driver, config, comentario):
    """Reescolhe o resultado e reescreve o comentário (segunda tentativa de salvar)."""
    select_el = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, "reportResult")))
    _escolher_resultado(select_el, config)
    campo = driver.find_element(By.NAME, "staffComments")
    campo.clear()
    campo.send_keys(comentario)
    campo.send_keys(Keys.TAB)
    time.sleep(0.5)


class SemNumeroDoReport(RuntimeError):
    """Ação de report sem o número do report: nada é lido, preenchido nem clicado."""


def _conferir_pendente(driver, report_id):
    """Trava entre PCs: só segue se o report estiver PENDENTE no site (duas leituras seguidas). Roda antes de cada clique
    que grava. Resolvido ou dúvida levanta resolvido.NaoPendente, sem clicar em nada."""
    def ler():
        if not driver.find_elements(By.XPATH, SELECT_DO_RESULTADO):
            raise RuntimeError("página sem o select do resultado")
        return driver.find_element(By.TAG_NAME, "body").text

    resolvido.exigir_pendente(ler, report_id, esperar=lambda s: time.sleep(s))


def _conferir_em_aba_nova(driver, config, report_id):
    """Relê o report numa aba separada e volta à aba original, com o formulário intacto. Antes de cada Salvar. Se não
    der para conferir (aba, página ou pendência), levanta erro e o Salvar não acontece. A aba nova sempre é fechada."""
    original = driver.current_window_handle
    driver.switch_to.new_window("tab")
    try:
        driver.get(config["url_analisar_template"].format(id=str(report_id)))
        _esperar_cabecalho(driver)
        _conferir_alvo(driver, report_id)
        _conferir_pendente(driver, report_id)
    finally:
        try:
            driver.close()
        finally:
            driver.switch_to.window(original)


def _recarregar_report(driver, config, report_id):
    """Recarrega o report pelo número antes de preencher: a leitura da trava vem da página de agora."""
    driver.get(config["url_analisar_template"].format(id=str(report_id)))
    _esperar_cabecalho(driver)      # a GC desenha a página depois do get: sem esperar, a conferência recusa tudo


class NotificarFalhou(RuntimeError):
    """O botão Notificar não foi clicado (app novo): nada é salvo e o report fica pendente."""


class NotificacaoIncerta(RuntimeError):
    """O clique no Notificar falhou no meio (app novo): não se sabe se saiu. Não repete o clique nem salva."""


def marcar_como_invalido(driver, config, inicial_staff, modo_automatico, callback_aguardar_manual=None, eh_duplicado=False, eh_hack=False, motivo=None, report_id=None, exigir_notificacao=False, notificar=False):
    """Trava do Clássico (G3): o resultado do report (conta '0') entra no registro antes do 1º clique que grava. Sem
    `report_id` para antes de tudo (SemNumeroDoReport). Report resolvido ou em dúvida no site para sem gravar
    (resolvido.NaoPendente). Recusado sobe sem clicar em nada. Erro depois do 1º clique deixa a ação "incerta"; antes,
    "não aplicada"."""
    if not report_id:
        raise SemNumeroDoReport("Sem o número do report: nada foi gravado.")
    trava =classico.Trava(report_id, [classico.CONTA_REPORT], tipo=classico.TIPO_RESULTADO).reservar()
    clicou = []
    try:
        resultado = _marcar_como_invalido(driver, config, inicial_staff, modo_automatico, callback_aguardar_manual,
                                          eh_duplicado, eh_hack, motivo, report_id,
                                          _ao_clicar=lambda: clicou.append(True), exigir_notificacao=exigir_notificacao,
                                          notificar=notificar)
    except BaseException as erro:
        (trava.incerta if clicou else trava.nao_aplicada)(classico.CONTA_REPORT)
        erro.houve_clique = bool(clicou)        # quem chama só repete se for False
        raise
    trava.feita(classico.CONTA_REPORT)
    return resultado


def _marcar_como_invalido(driver, config, inicial_staff, modo_automatico, callback_aguardar_manual=None, eh_duplicado=False, eh_hack=False, motivo=None, report_id=None, _ao_clicar=lambda: None, exigir_notificacao=False, notificar=False):
    """Com `report_id`, confere a página antes de preencher, de notificar e de cada Salvar (ReportTrocado se for outra)."""
    _recarregar_report(driver, config, report_id)
    _conferir_alvo(driver, report_id)
    _conferir_pendente(driver, report_id)           # antes de preencher: resolvido ou dúvida = para sem gravar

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
    
    _escolher_resultado(select_el, config)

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
        _conferir_alvo(driver, report_id)

        # --- BLOCO SILENCIOSO (PULA NOTIFICAÇÃO AMARELA) ---
        if (eh_duplicado or eh_hack) and not notificar:
            print("🤖 [Invalidação Silenciosa] Pulando notificação amarela...")

        # --- BLOCO NORMAL (CLICA NOTIFICAR JOGADOR) ---
        else:
            _conferir_pendente(driver, report_id)   # antes do 1º clique que grava (Notificar)
            sucesso_notificar = False
            for tentativa in range(3):
                tentou_clicar = False
                try:
                    xpath_notificar = "//button[contains(@class, 'btn-warning')]"
                    botao_notificar = WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, xpath_notificar))
                    )
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", botao_notificar)
                    checar_elemento(botao_notificar)  # trava: nunca "Remover Última Punição"
                    _ao_clicar()
                    tentou_clicar = True
                    driver.execute_script("arguments[0].click();", botao_notificar)
                    
                    sucesso_notificar = True
                    time.sleep(1)
                    break
                except Exception as e:
                    if tentou_clicar and exigir_notificacao:
                        raise NotificacaoIncerta("O clique em Notificar não confirmou") from e
                    time.sleep(2)
                    
            if not sucesso_notificar:
                if exigir_notificacao:
                    raise NotificarFalhou("Não consegui clicar em Notificar")
                print("❌ Erro ao clicar no botão amarelo.")

        # --- FINALIZAÇÃO: SALVAR (AZUL) ---
        # Antes de cada Salvar, relê o report numa aba separada: o formulário desta aba não muda (vale também depois do
        # Notificar, que a GC pode ter resolvido nesse meio-tempo). Sem conferir, não salva.
        _conferir_em_aba_nova(driver, config, report_id)
        try:
            botao_salvar = WebDriverWait(driver, 3).until(
                EC.presence_of_element_located((By.XPATH, "//button[contains(normalize-space(), 'Salvar')]"))
            )
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", botao_salvar)
            checar_elemento(botao_salvar)  # trava: nunca "Remover Última Punição"
            _conferir_alvo(driver, report_id)
            _ao_clicar()
            driver.execute_script("arguments[0].click();", botao_salvar)
            time.sleep(1)
        except ReportTrocado:
            raise
        except Exception as e:
            print(f"Aviso: Falha ao tentar clicar em Salvar: {e}")
        # Só vale como feito se a GC realmente guardou o comentário (antes o robô seguia para o próximo report sem conferir
        # e um Salvar que não pegou passava batido). Uma nova tentativa; se ainda assim não gravar, acusa erro.
        if _esperar_gravacao(driver, comentario, report_id=report_id, config=config) is False:
            _conferir_em_aba_nova(driver, config, report_id)   # antes de repetir o Salvar: se já resolvido, não grava de novo
            try:
                _conferir_alvo(driver, report_id)
                _preencher_de_novo(driver, config, comentario)
                botao_salvar = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, "//button[contains(normalize-space(), 'Salvar')]")))
                checar_elemento(botao_salvar)
                _conferir_alvo(driver, report_id)
                _ao_clicar()
                driver.execute_script("arguments[0].click();", botao_salvar)
            except ReportTrocado:
                raise
            except Exception as e:
                print(f"Aviso: segunda tentativa de Salvar falhou: {e}")
            if _esperar_gravacao(driver, comentario, report_id=report_id, config=config) is False:
                raise RuntimeError("A GC não gravou o resultado do report (Salvar não confirmado)")
            
    else:
        # Se a staff cancelar no modal, a invalidação para aqui (o robô registra como cancelado).
        _conferir_pendente(driver, report_id)   # antes do modal: a staff grava depois, por isso confere agora
        _ao_clicar()   # no manual a staff é quem grava: a partir daqui, se der erro, a ação fica incerta
        if callback_aguardar_manual and not callback_aguardar_manual():
            raise RuntimeError("Validação manual cancelada pela staff")
