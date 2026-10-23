"""Motor do Garga Intel: varredura OSINT, punições automáticas e sincronização.

A interface conversa com este módulo apenas pela fila de eventos. Eventos emitidos:
    ("resultado", jogador)              ("progresso", atual, total, msg)
    ("progresso_extra", msg)            ("progresso_ban", msg, atual, total)
    ("fim",)                            ("fim_ban", smurfs, principais, main_id, executadas)
    ("alvo", id, estado, detalhe)       ("placar", smurfs, principais)
    ("toast", msg, tipo)                ("registro_salvo", id, tipo, status)
    ("pedir_login",)                    ("login_resolvido",)
    ("popup_aviso", msg)                ("erro", msg)
    ("notificacao_planilha", msg)       ("fim_planilha", msg)
    ("reset_planilha",)

Estados de alvo: pendente, executando, concluido, ignorado, falhou, interrompido.
"""
import asyncio
import json
import logging
import os
import re
import sys
import threading
from datetime import datetime

from .nucleo import criar_config
from .security import carregar_criptografado, salvar_criptografado
from toxigarga_core.seguranca.trava_acoes import checar_partes

log = logging.getLogger("garga.core")


# ==========================================
# CONSTANTES E CAMINHOS
# ==========================================

def _diretorio_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _primeiro_existente(candidatos, padrao):
    return next((c for c in candidatos if os.path.exists(c)), padrao)


BASE_DIR = _diretorio_base()
APP_DIR = os.path.join(os.path.expanduser("~"), "GargaIntelData")
os.makedirs(APP_DIR, exist_ok=True)

# .env: raiz do app (standalone: raiz do projeto; unificado: raiz do app, dois níveis acima do pacote),
# com fallback em ~/GargaIntelData. TOXIGARGA_ENV_PATH sobrescreve. Só o caminho; valores nunca são lidos aqui.
ENV_PATH = _primeiro_existente(
    [p for p in (
        os.environ.get("TOXIGARGA_ENV_PATH"),
        os.path.join(BASE_DIR, ".env"),
        os.path.join(BASE_DIR, "..", ".env"),
        os.path.join(BASE_DIR, "..", "..", ".env"),
        os.path.join(APP_DIR, ".env"),
    ) if p],
    os.path.join(APP_DIR, ".env"),
)

LOCAL_DATA_FILE = os.path.join(APP_DIR, "garga_data.json")
LOCAL_PREFS_FILE = os.path.join(APP_DIR, "garga_prefs.json")
LOCAL_HISTORY_FILE = os.path.join(APP_DIR, "garga_history.json")
LOG_PATH = os.path.join(APP_DIR, "garga_system.log")
SESSAO_PATH = os.path.join(APP_DIR, "PerfilGarga")

# Credenciais ficam em ~/GargaIntelData (fora do repositório e da OneDrive); os locais antigos
# (ao lado do executável e ../data) seguem como fallback de leitura.
CRED_PATH = _primeiro_existente(
    (
        os.path.join(APP_DIR, "credentials.json"),
        os.path.join(BASE_DIR, "credentials.json"),
        os.path.join(BASE_DIR, "..", "data", "credentials.json"),
    ),
    os.path.join(APP_DIR, "credentials.json"),
)

# Valores (inalterados) agora vêm da configuração; padrões em nucleo.PADROES_GARGA
CONFIG = criar_config(APP_DIR)
SHEET_ID = CONFIG.get("garga", "sheet_id")
ABA_CONTAGEM = CONFIG.get("garga", "aba_contagem")
TABELA_STATS = CONFIG.get("garga", "tabela_stats")

GC_BASE = "https://beta.gamersclub.com.br"
# Links escritos em notas/observações usam o endereço público (nem todo staff tem acesso ao beta)
GC_LINK_PUBLICO = "https://gamersclub.com.br"
EMAC_BASE = "https://ac.gcsys.ws/panel"

MODO_SMURF = "Ban por Smurf"
# Mesmo ban da secundária, mas a principal NÃO é punida: só recebe uma observação no perfil
MODO_SMURF_SEM_PUNICAO = "Ban por Smurf (sem punição)"
MODO_INVERSAO = "Inversão de Punição"
MODO_COMPARTILHAMENTO = "Compartilhamento"
MODO_TOXICIDADE = "Toxicidade"
MODO_ALERTA = "Alerta"

# Valores de punição, conforme o site (select#reasonId, select#punishmentLevel, select#pMotivoBan)
MOTIVOS_PUNICAO = [
    ("2", "Discurso de ódio"),
    ("3", "Conduta de má fé"),
    ("4", "Antijogo"),
    ("5", "Mau uso do chat"),
    ("7", "Apelido inapropriado"),
    ("8", "Texto ou imagens ofensivas no perfil Gamers Club"),
    ("9", "Ofensa suporte"),
    ("10", "Entrar em contato com a administração"),
    ("11", "Mau uso do chat site (lobby/vetos)"),
    ("12", "Mau uso do chat (4fun)"),
    ("22", "Antijogo(4fun)"),
    ("23", "Mau uso do chat (voice)"),
    ("24", "Tag Ofensiva"),
    ("25", "Mau uso de chat (campeonato)"),
    ("26", "Permaneceu como espectador sendo coach"),
    ("27", "Avatar Inapropriado"),
    ("28", "Antijogo + Mau uso de chat"),
    ("29", "Compartilhamento de conta"),
    ("30", "Denúncia falsa"),
    ("32", "Uso de contas secundárias (smurf)"),
]
NIVEIS_PUNICAO = [
    ("1", "1 (3 dias)"),
    ("2", "2 (10 dias)"),
    ("3", "3 (30 dias)"),
    ("4", "4 (90 dias)"),
    ("5", "5 (180 dias)"),
]
NIVEL_BAN = "ban"
NIVEL_PADRAO = "2"

MOTIVO_SMURF_ID = "32"
MOTIVO_COMPARTILHAMENTO_ID = "29"
MOTIVO_SMURF = "Usuário suspenso por uso de conta secundária ou smurf na Gamers Club"
MOTIVO_TOXICIDADE_BAN = "Comportamento Tóxico"
TEMPO_PERMABAN = "99999"

# O perfil do navegador é único: só uma automação pode usá-lo por vez
_lock_navegador = threading.Lock()


def _tentar_reservar_navegador(fila):
    if _lock_navegador.acquire(blocking=False):
        return True
    fila.put(("erro", "Já existe uma automação com o navegador em andamento."))
    return False


def _liberar_navegador():
    _lock_navegador.release()


# ==========================================
# LOGS
# ==========================================

_logs_configurados = False


def configurar_logs():
    """Configura o log em arquivo. Chamada uma única vez, pela interface."""
    global _logs_configurados
    if _logs_configurados:
        return
    _logs_configurados = True
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    arquivo = logging.FileHandler(LOG_PATH, encoding="utf-8")
    arquivo.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s"))
    raiz.addHandler(arquivo)


# ==========================================
# SUPABASE
# ==========================================

_supabase = None
_supabase_tentado = False


def get_supabase():
    global _supabase, _supabase_tentado
    if _supabase is None and not _supabase_tentado:
        _supabase_tentado = True
        try:
            from dotenv import load_dotenv
            from supabase import create_client

            load_dotenv(dotenv_path=ENV_PATH)
            url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
            if url and key:
                _supabase = create_client(url, key)
            else:
                log.warning("SUPABASE_URL/SUPABASE_KEY ausentes no .env; sincronização desativada.")
        except Exception:
            log.exception("Falha ao iniciar o cliente Supabase")
    return _supabase


# ==========================================
# VALIDAÇÃO E DATAS
# ==========================================

_RE_STEAM = re.compile(r"\b(7656119\d{10})\b")
_RE_GC_URL = re.compile(r"(?:player|view|membros)/(\d{4,8})")
_RE_GC_NUM = re.compile(r"\b(\d{4,8})\b")
_FORMATOS_HW = ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S")


def extrair_id_limpo(texto):
    """Devolve o ID (Steam64 ou GC) presente no texto, ou None."""
    texto = str(texto).strip()
    for regex in (_RE_STEAM, _RE_GC_URL, _RE_GC_NUM):
        m = regex.search(texto)
        if m:
            return m.group(1)
    return None


def parse_data_hw(texto):
    """Converte a data de hardware (dois formatos aceitos) em datetime, ou None."""
    if not texto:
        return None
    for fmt in _FORMATOS_HW:
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            pass
    return None


# ==========================================
# PREFERÊNCIAS, HISTÓRICO E PLACAR LOCAL
# ==========================================

def load_local_prefs():
    return carregar_criptografado(LOCAL_PREFS_FILE, APP_DIR, {"admin_id": "", "planilha": "Celso"})


def save_local_prefs(dados):
    salvar_criptografado(LOCAL_PREFS_FILE, dados, APP_DIR)


def load_history():
    return carregar_criptografado(LOCAL_HISTORY_FILE, APP_DIR, [])


def save_history(dados):
    salvar_criptografado(LOCAL_HISTORY_FILE, dados, APP_DIR)


_lock_placar = threading.Lock()
TABELA_VAZIA = {"scores": {}}


def _hoje():
    return datetime.now().strftime("%Y-%m-%d")


def _carregar_dados():
    return carregar_criptografado(LOCAL_DATA_FILE, APP_DIR, TABELA_VAZIA)


def _entrada_placar(dados, hoje, admin_id):
    dia = dados.setdefault("scores", {}).setdefault(hoje, {})
    return dia.setdefault(admin_id, {"smurfs": 0, "principais": 0})


def get_local_score(admin_id):
    with _lock_placar:
        entrada = _carregar_dados().get("scores", {}).get(_hoje(), {}).get(str(admin_id), {})
    return entrada.get("smurfs", 0), entrada.get("principais", 0)


def _sincronizar_nuvem(client, hoje, admin_id, local_s, local_p):
    """Une o maior valor entre local e nuvem, grava o resultado e o devolve."""
    resp = client.table(TABELA_STATS).select("*").eq("data", hoje).eq("admin_id", admin_id).execute()
    if not resp.data:
        client.table(TABELA_STATS).insert({
            "data": hoje, "admin_id": admin_id,
            "smurfs_banidas": local_s, "principais_punidas": local_p,
        }).execute()
        return local_s, local_p

    cloud_s = int(resp.data[0].get("smurfs_banidas", 0))
    cloud_p = int(resp.data[0].get("principais_punidas", 0))
    final_s, final_p = max(local_s, cloud_s), max(local_p, cloud_p)
    if (final_s, final_p) != (cloud_s, cloud_p):
        client.table(TABELA_STATS).update({
            "smurfs_banidas": final_s, "principais_punidas": final_p,
        }).eq("data", hoje).eq("admin_id", admin_id).execute()
    return final_s, final_p


def get_planilha_enviado(admin_id, nome, dia=None):
    """Quantos bans deste dia já foram somados na planilha para esta pessoa. None = não há registro (nunca enviou com
    esta lógica; o worker descobre pela planilha o que o envio antigo já tinha posto)."""
    with _lock_placar:
        entrada = _carregar_dados().get("scores", {}).get(dia or _hoje(), {}).get(str(admin_id).strip(), {})
    valor = entrada.get("planilha", {}).get(str(nome).strip().lower())
    return None if valor is None else int(valor)


def set_planilha_enviado(admin_id, nome, total, dia=None):
    """Marca que a planilha já recebeu `total` bans deste dia para esta pessoa (só depois de gravar com sucesso)."""
    with _lock_placar:
        dados = _carregar_dados()
        entrada = _entrada_placar(dados, dia or _hoje(), str(admin_id).strip())
        entrada.setdefault("planilha", {})[str(nome).strip().lower()] = int(total)
        salvar_criptografado(LOCAL_DATA_FILE, dados, APP_DIR)


def _cliente_equipe():
    """Cliente da equipe (RPC) se este PC estiver conectado; senão None e o placar usa o caminho antigo (ban_stats)."""
    try:
        from toxigarga_core.history import conexao

        return conexao.cliente_equipe()
    except Exception:
        return None


def _sincronizar_equipe(cliente, hoje, local_s, local_p):
    """Placar pelo servidor da equipe: manda os totais do dia deste admin e recebe o maior (nunca diminui)."""
    r = cliente.placar_registrar(hoje, local_s, local_p)
    return max(local_s, r["smurfs"]), max(local_p, r["principais"])


def sincronizar_dados_nuvem_para_local(admin_id):
    """Puxa o placar da nuvem para o local. Devolve (smurfs, principais)."""
    admin_id = str(admin_id).strip()
    hoje = _hoje()
    with _lock_placar:
        entrada = _entrada_placar(_carregar_dados(), hoje, admin_id)
        local_s, local_p = entrada["smurfs"], entrada["principais"]

    equipe = _cliente_equipe()
    client = None if equipe else get_supabase()
    if not equipe and not client:
        return local_s, local_p
    try:
        final_s, final_p = (_sincronizar_equipe(equipe, hoje, local_s, local_p) if equipe
                            else _sincronizar_nuvem(client, hoje, admin_id, local_s, local_p))
    except Exception:
        log.exception("Falha ao sincronizar o placar com a nuvem")
        return local_s, local_p

    with _lock_placar:
        dados = _carregar_dados()
        entrada = _entrada_placar(dados, hoje, admin_id)
        entrada["smurfs"] = max(entrada["smurfs"], final_s)
        entrada["principais"] = max(entrada["principais"], final_p)
        salvar_criptografado(LOCAL_DATA_FILE, dados, APP_DIR)
        return entrada["smurfs"], entrada["principais"]


def _enviar_para_nuvem(hoje, admin_id, local_s, local_p):
    equipe = _cliente_equipe()
    client = None if equipe else get_supabase()
    if not equipe and not client:
        return
    try:
        if equipe:
            _sincronizar_equipe(equipe, hoje, local_s, local_p)
        else:
            _sincronizar_nuvem(client, hoje, admin_id, local_s, local_p)
    except Exception:
        log.exception("Falha ao enviar o placar para a nuvem")


def update_local_score(admin_id, smurfs_add, principais_add):
    """Soma ao placar do dia, salva localmente e envia para a nuvem em segundo plano."""
    admin_id = str(admin_id).strip()
    hoje = _hoje()
    with _lock_placar:
        dados = _carregar_dados()
        entrada = _entrada_placar(dados, hoje, admin_id)
        entrada["smurfs"] += smurfs_add
        entrada["principais"] += principais_add
        salvar_criptografado(LOCAL_DATA_FILE, dados, APP_DIR)
        local_s, local_p = entrada["smurfs"], entrada["principais"]

    threading.Thread(target=_enviar_para_nuvem, args=(hoje, admin_id, local_s, local_p), daemon=True).start()
    return local_s, local_p


# ==========================================
# JAVASCRIPT USADO NAS PÁGINAS
# ==========================================

JS_EMACLAB = r"""() => {
    let r = { nome: "-", nick: "-", gc_id: "Não encontrado" };
    let nameDiv = document.querySelector('.d-flex.flex-wrap.flex-column.align-items-center');
    if (nameDiv) {
        let h5 = nameDiv.querySelector('h5');
        if (h5) r.nick = h5.innerText.trim();
        let span = nameDiv.querySelector('span.text-muted');
        if (span) r.nome = span.innerText.trim();
    }
    let txt = document.body.innerText;
    let mGC = txt.match(/Conta GC:\s*(\d+)/i);
    if (mGC) r.gc_id = mGC[1].trim();
    return r;
}"""

JS_LINKS_CONTAS = r"""() => Array.from(document.querySelectorAll('table tbody tr td a'))
    .map(a => a.href + ' ' + a.innerText.trim())"""

JS_ADMIN = r"""() => {
    let r = { email: "-", criado_em: "-", horas_cs: "-", steam_id: "Não encontrado", verificado: false,
              assinante_tipo: "Não", banido: false, motivo_ban: "", partidas_lista: [], titular_pagamento: "-" };
    let txt = document.body.innerText;

    if (document.querySelector('button#unlinkMeuID') || txt.includes('Conta Verificada')) r.verificado = true;

    let alertBox = document.querySelector('.alert-danger') || document.querySelector('.alert-warning');
    if (txt.includes('perfil banido') || alertBox) {
        r.banido = true;
        let banText = alertBox ? alertBox.innerText.toLowerCase() : txt.toLowerCase();
        if (banText.includes('vac')) r.motivo_ban = 'VAC';
        else if (banText.includes('smurf') || banText.includes('secundária')) r.motivo_ban = 'Smurf';
        else if (banText.includes('anti-cheat') || banText.includes('ac ') || banText.includes('trapaça')) r.motivo_ban = 'AC';
        else if (banText.includes('comportamento') || banText.includes('toxicidade') || banText.includes('tóxico') || banText.includes('ofensivo')) r.motivo_ban = 'Toxicidade';
        else r.motivo_ban = 'Regras GC';
    }

    if (txt.includes('Premium')) r.assinante_tipo = "Premium";
    else if (txt.includes('Plus')) r.assinante_tipo = "Plus";
    else if (txt.includes('É assinante: Sim')) r.assinante_tipo = "Assinante";

    let mEmail = txt.match(/Email\s*\n\s*([a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+\.[a-zA-Z0-9_-]+)/i);
    if (mEmail) r.email = mEmail[1].trim();

    let mCriado = txt.match(/(?:Conta criada em:|Membro desde:?)\s*([^\n]+)/i);
    if (mCriado) {
        let cln = mCriado[1].replace('Ainda não coletado', '').replace('N/A', '').trim();
        if (cln.length > 4) r.criado_em = cln;
    }

    let mHoras = txt.match(/Horas jogadas na Steam[^\d]*([\d.,]+\s*horas?|[\d.,]+\s*hrs?|Ainda não coletado)/i);
    if (mHoras) r.horas_cs = mHoras[1].trim();

    let mTitular = txt.match(/(?:Titular do Cartão|Nome no Cartão|Titular Pagamento|Nome Impresso)\s*:\s*([^\n]+)/i);
    if (mTitular) r.titular_pagamento = mTitular[1].trim();

    let selectPeriod = document.getElementById('period');
    if (selectPeriod && selectPeriod.options.length > 0) {
        r.partidas_lista = Array.from(selectPeriod.options)
            .map(opt => opt.innerText.trim())
            .filter(t => t !== '' && !t.includes('Selecione'));
    } else {
        let rcs = [];
        for (let tr of document.querySelectorAll('table tbody tr')) {
            if (tr.innerText.includes('Vitória') || tr.innerText.includes('Derrota')) {
                rcs.push(tr.innerText.replace(/\s+/g, ' ').trim());
            }
        }
        if (rcs.length > 0) r.partidas_lista = rcs.slice(0, 4);
    }

    let sL = document.querySelector('a[href*="steamcommunity.com/profiles/"]');
    if (sL) r.steam_id = sL.href.split('/').pop();

    return r;
}"""

JS_CLICAR_TEXTO = r"""(t) => {
    const el = Array.from(document.querySelectorAll('*')).find(e => e.innerText && e.innerText.trim() === t);
    if (el) el.click();
}"""

JS_ABRIR_PUNICOES = r"""() => {
    const a = document.querySelector('a[href="#historicoPunicoes"]');
    if (a) a.click();
}"""

JS_PREENCHER = """([sel, val]) => {
    const el = document.querySelector(sel);
    if (!el) return false;
    const anterior = el.value;
    el.value = val;
    if (el._valueTracker) el._valueTracker.setValue(anterior);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
}"""

JS_REMOVER_MODAIS = "() => document.querySelectorAll('.modal, .modal-backdrop, .sweet-alert').forEach(el => el.remove())"
# Só as camadas que cobrem os botões (sem o .modal, que pode ser o próprio formulário): usado antes de clicar
JS_REMOVER_SOBREPOSICOES = ("() => document.querySelectorAll('.modal-backdrop, .sweet-alert, .sweet-overlay')"
                            ".forEach(el => el.remove())")

PADROES_HW = {
    "WINDOWS": re.compile(r"WINDOWS.*?([A-Z0-9\-]{5,})"),
    "SYSTEM UUID": re.compile(r"SYSTEM UUID.*?([A-Z0-9\-]{5,})"),
    "RAM": re.compile(r"RAM.*?([A-Z0-9\-]{5,})"),
    "HOSTNAME": re.compile(r"(?:HOSTNAME|COMPUTER NAME|NOME DO COMPUTADOR).*?([A-Z0-9\-_]{3,})"),
}
REGEX_DATA_HW = re.compile(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}|\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2})")

ARGS_BASE_NAVEGADOR = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-background-mode",
]
TERMOS_LOGIN_URL = ("login", "auth", "2fa", "steamcommunity.com")
ESPERA_ESTABILIZAR_INICIAL = 800   # ms depois de abrir a página do alvo (antes: 2500) antes de conferir login/alvo


def _args_navegador(invisivel):
    return ARGS_BASE_NAVEGADOR + (["--window-position=-32000,-32000"] if invisivel else [])


# ==========================================
# EXCEÇÕES E DETECÇÃO DE ESTADO
# ==========================================

class NavegadorFechado(Exception):
    """O usuário fechou o navegador durante a automação."""


class SessaoExpirada(Exception):
    """A conta caiu na tela de login e precisa ser autenticada de novo."""


class PaginaInexistente(Exception):
    """A página do ID não existe (404)."""


def _parece_fechamento(erro):
    msg = str(erro).lower()
    return "closed" in msg or "target" in msg


def _pagina_inexistente(texto, titulo):
    return "rushando sem direção" in texto or "404" in titulo or "não encontrada" in titulo


def _precisa_login(titulo, url, texto):
    if "um momento" in titulo or "entrar" in titulo:
        return True
    if any(termo in url for termo in TERMOS_LOGIN_URL):
        return True
    return "verificando se você é humano" in texto or "sign in" in texto


def _novo_jogador(lid):
    steam = len(lid) > 15
    return {
        "steam_id": lid if steam else "Não encontrado",
        "gc_id": "Não encontrado" if steam else lid,
        "nick": "-", "nome": "-", "email": "-", "criado_em": "-", "horas_cs": "-",
        "verificado": False, "assinante_tipo": "Não",
        "partidas_formatadas": "Nenhuma partida recente", "partidas_lista": [],
        "titular_pagamento": "-", "score_details": {},
        "hw": {}, "hw_dates": {}, "banido": False, "motivo_ban": "",
    }


def _fechar(contexto):
    try:
        contexto.close()
    except Exception:
        pass


# ==========================================
# HELPERS DO PLAYWRIGHT (SÍNCRONO)
# ==========================================

def _estado_sync(pagina, timeout=1500):
    try:
        texto = pagina.inner_text("body", timeout=timeout).lower()
    except Exception:
        texto = ""
    try:
        titulo = pagina.title().lower()
    except Exception:
        titulo = ""
    return texto, titulo, pagina.url.lower()


def _pagina_em_login(pagina):
    try:
        texto, titulo, url = _estado_sync(pagina, 500)
        return _precisa_login(titulo, url, texto)
    except Exception:
        return False


JS_PARTES_CONTROLE = (
    "e => [e.innerText, e.textContent].concat(['value', 'title', 'id', 'class', 'href', 'onclick', "
    "'data-action', 'aria-label', 'name'].map(a => e.getAttribute(a)))")


def _checar_controle(locator):
    """Trava: nunca clicar em controle que remova/desfaça punição. AcaoProibida sobe; se o elemento não existe,
    o próprio clique falha em seguida."""
    try:
        partes = locator.evaluate(JS_PARTES_CONTROLE)
    except Exception:
        return
    checar_partes(partes)


def _clicar(locator):
    _checar_controle(locator)
    try:
        locator.click(timeout=1200)
    except Exception:
        locator.evaluate("node => node.click()")


def _parar(pagina):
    try:
        pagina.evaluate("window.stop();")
    except Exception:
        pass


def _preencher(pagina, seletor, valor):
    """Preenche um campo disparando os eventos que o React espera. Falha se o campo não existir."""
    if not pagina.evaluate(JS_PREENCHER, [seletor, valor]):
        raise RuntimeError(f"Campo não encontrado: {seletor}")


# Aba de observações da página do membro (admins/membros/view). Os dois seletores do formulário
# precisam ser preenchidos com o HTML real da aba "Observações" antes de usar o alerta.
SELETOR_OBS_TAB = 'a[href="#historicoOBS"]'
SELETOR_OBS_TEXTO = "#obs"              # textarea "Observações" (name="obs")
SELETOR_OBS_ENVIAR = "button.addOBS"    # botão "Adicionar observação"
SELETOR_OBS_LISTA = "#listaHistoricoOBS"  # onde as observações já salvas aparecem


PRINTS_DIR = os.path.join(APP_DIR, "prints")
os.makedirs(PRINTS_DIR, exist_ok=True)


# Envio dos prints ao Google Drive com o login da própria conta (igual ao Assistente de Denúncias).
# Na primeira vez abre o navegador para entrar na conta Google; depois o login fica salvo, criptografado.
OAUTH_CLIENT_PATH = _primeiro_existente(
    (
        os.path.join(APP_DIR, "google-oauth-client.json"),
        os.path.join(BASE_DIR, "..", "data", "google-oauth-client.json"),
    ),
    os.path.join(APP_DIR, "google-oauth-client.json"),
)
DRIVE_TOKEN_PATH = os.path.join(APP_DIR, "garga_drive.json")
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_PASTA_NOME = "Provas Garga Intel"


def _credenciais_drive():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    salvo = carregar_criptografado(DRIVE_TOKEN_PATH, APP_DIR, {})
    creds = Credentials.from_authorized_user_info(salvo, [DRIVE_SCOPE]) if salvo else None
    if creds and creds.valid:
        return creds
    if creds and creds.refresh_token:
        creds.refresh(Request())
    else:
        flow = InstalledAppFlow.from_client_secrets_file(OAUTH_CLIENT_PATH, [DRIVE_SCOPE])
        creds = flow.run_local_server(port=0)
    salvar_criptografado(DRIVE_TOKEN_PATH, json.loads(creds.to_json()), APP_DIR)
    return creds


def _pasta_drive(headers):
    """ID da pasta de provas no Drive; cria a pasta na primeira vez."""
    import requests

    q = f"name = '{DRIVE_PASTA_NOME}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    resp = requests.get("https://www.googleapis.com/drive/v3/files", headers=headers,
                        params={"q": q, "fields": "files(id)"}, timeout=30)
    resp.raise_for_status()
    existentes = resp.json().get("files", [])
    if existentes:
        return existentes[0]["id"]
    resp = requests.post("https://www.googleapis.com/drive/v3/files", headers=headers,
                         json={"name": DRIVE_PASTA_NOME, "mimeType": "application/vnd.google-apps.folder"},
                         timeout=30)
    resp.raise_for_status()
    return resp.json()["id"]


def _enviar_drive(caminho):
    """Envia o print à pasta do Drive e devolve o link público (qualquer pessoa com o link vê)."""
    import requests

    creds = _credenciais_drive()
    headers = {"Authorization": f"Bearer {creds.token}"}
    pasta_id = _pasta_drive(headers)
    nome = os.path.basename(caminho)
    metadados = {"name": nome, "parents": [pasta_id]}
    with open(caminho, "rb") as f:
        resp = requests.post(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,webViewLink",
            headers=headers,
            files={
                "metadata": (None, json.dumps(metadados), "application/json; charset=UTF-8"),
                "file": (nome, f, "image/png"),
            },
            timeout=60,
        )
    resp.raise_for_status()
    arquivo = resp.json()
    perm = requests.post(
        f"https://www.googleapis.com/drive/v3/files/{arquivo['id']}/permissions",
        headers=headers,
        json={"type": "anyone", "role": "reader"},
        timeout=30,
    )
    perm.raise_for_status()
    return arquivo["webViewLink"]


# Esconde (só visualmente, para o print) os elementos fixos que cobrem o pop-up: avisos de cookies,
# anúncios etc. Não clica em nada de consentimento: a regra é recusar o que não for essencial.
JS_ESCONDER_SOBREPOSICOES = r"""() => {
    const modal = document.querySelector('.panel-info-modal-account');
    if (!modal) return 0;
    const r = modal.getBoundingClientRect();
    let escondidos = 0;
    // Avisos de cookies conhecidos do site (não tem botão de fechar: é só escondido na foto)
    document.querySelectorAll('[class*="CookieBanner"], [id*="cookie" i], [class*="cookie" i]').forEach(el => {
        if (!el.contains(modal) && !modal.contains(el)) {
            el.style.setProperty('visibility', 'hidden', 'important');
            escondidos++;
        }
    });
    for (const el of document.querySelectorAll('body *')) {
        if (el === modal || el.contains(modal) || modal.contains(el)) continue;
        // A camada de fundo do pop-up fica por baixo dele: não pode sumir, senão o fundo aparece na foto
        const id = (String(el.id) + ' ' + String(el.className)).toLowerCase();
        if (id.includes('backdrop')) continue;
        const s = getComputedStyle(el);
        if (!['fixed', 'absolute', 'sticky'].includes(s.position)) continue;
        const b = el.getBoundingClientRect();
        const cobre = b.width > 0 && b.height > 0 && b.left < r.right && b.right > r.left
            && b.top < r.bottom && b.bottom > r.top;
        if (cobre) {
            el.style.setProperty('visibility', 'hidden', 'important');
            escondidos++;
        }
    }
    return escondidos;
}"""


def _capturar_modal(pagina, caminho, folga=40):
    """Print da janela do pop-up de mensagem, com folga em volta para não cortar nada."""
    pagina.evaluate(JS_ESCONDER_SOBREPOSICOES)
    caixa = pagina.locator(".panel-info-modal-account").first.bounding_box()
    # bounding_box é relativo à tela; o clip do print é relativo à página (inclui a rolagem)
    sx, sy = pagina.evaluate("() => [window.scrollX, window.scrollY]")
    x0 = max(caixa["x"] + sx - folga, 0)
    y0 = max(caixa["y"] + sy - folga, 0)
    pagina.screenshot(path=caminho, full_page=True, clip={
        "x": x0, "y": y0,
        "width": caixa["width"] + 2 * folga,
        "height": caixa["height"] + 2 * folga,
    })


def _mostrar_janela_sync(pagina):
    """Traz a janela do navegador para a tela, para o print (funciona também no modo fantasma)."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        info = sessao.send("Browser.getWindowForTarget")
        sessao.send("Browser.setWindowBounds", {
            "windowId": info["windowId"],
            "bounds": {"left": 100, "top": 100, "width": 1280, "height": 850, "windowState": "normal"},
        })
    except Exception:
        log.exception("Não consegui mostrar a janela do navegador")
    try:
        pagina.bring_to_front()
    except Exception:
        pass


def _ocultar_janela_sync(pagina):
    """Devolve a janela para fora da tela (modo fantasma)."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        info = sessao.send("Browser.getWindowForTarget")
        sessao.send("Browser.setWindowBounds", {
            "windowId": info["windowId"],
            "bounds": {"left": -32000, "top": -32000, "width": 1280, "height": 850, "windowState": "normal"},
        })
    except Exception:
        log.exception("Não consegui esconder a janela do navegador")


def _esperar_campo(pagina, seletor, timeout=3000):
    """Espera o campo existir (em vez de uma pausa fixa). Se não aparecer, segue: o preenchimento falha com mensagem."""
    try:
        pagina.wait_for_selector(seletor, state="attached", timeout=timeout)
    except Exception:
        pagina.wait_for_timeout(300)


def _abrir_punicoes(pagina):
    pagina.evaluate(JS_ABRIR_PUNICOES)
    pagina.wait_for_selector("table.footable tbody", state="attached", timeout=8000)
    _esperar_campo(pagina, "select#reasonId")


def _submeter_punicao(pagina):
    btn = pagina.locator("button.addPunishment").first
    try:
        pagina.evaluate(JS_REMOVER_SOBREPOSICOES)
        btn.scroll_into_view_if_needed()
        pagina.wait_for_timeout(150)
    except Exception:
        pass
    _clicar(btn)
    pagina.wait_for_timeout(2000)
    _parar(pagina)


# ==========================================
# HELPERS DO PLAYWRIGHT (ASSÍNCRONO)
# ==========================================

async def _estado_pagina(pagina, timeout=1500):
    try:
        texto = (await pagina.inner_text("body", timeout=timeout)).lower()
    except Exception:
        texto = ""
    try:
        titulo = (await pagina.title()).lower()
    except Exception:
        titulo = ""
    return texto, titulo, pagina.url.lower()


async def _bloquear_pesados(route):
    if route.request.resource_type in ("image", "media", "font"):
        await route.abort()
    else:
        await route.continue_()


async def _clicar_texto(pagina, texto):
    checar_partes([texto])   # trava: nunca clicar em texto de remover/desfazer punição
    try:
        await pagina.locator(f"text='{texto}'").first.click(timeout=3000)
    except Exception:
        await pagina.evaluate(JS_CLICAR_TEXTO, texto)
    await pagina.wait_for_timeout(3000)


# ==========================================
# MOTOR 1: VARREDURA OSINT
# ==========================================

class GargaWorker(threading.Thread):
    def __init__(self, ids, fila_eventos, evento_login, busca_profunda, limite, invisivel):
        super().__init__(daemon=True)
        limpos = (extrair_id_limpo(x) for x in ids)
        self.ids = list(dict.fromkeys(i for i in limpos if i))
        self.fila = fila_eventos
        self.evento_login = evento_login
        self.busca_profunda = busca_profunda
        self.limite = int(limite or 0)
        self.invisivel = invisivel
        self.timeout_base = 4000 if (os.cpu_count() or 2) >= 8 else 8000
        self._liberado = None  # asyncio.Event: fica limpo enquanto há um login pendente

    def run(self):
        if not _tentar_reservar_navegador(self.fila):
            return
        try:
            asyncio.run(self._run_async())
        finally:
            _liberar_navegador()

    # --- janela ---

    async def _definir_janela(self, pagina, left, top, width, height):
        """Posiciona a janela via CDP. Devolve False se o navegador não aceitou."""
        try:
            sessao = await pagina.context.new_cdp_session(pagina)
            info = await sessao.send("Browser.getWindowForTarget")
            await sessao.send("Browser.setWindowBounds", {
                "windowId": info["windowId"],
                "bounds": {"left": left, "top": top, "width": width, "height": height, "windowState": "normal"},
            })
            return True
        except Exception:
            log.exception("Não consegui posicionar a janela do navegador")
            return False

    async def _trazer_janela(self, pagina):
        if not await self._definir_janela(pagina, 100, 100, 1280, 850):
            self.fila.put(("toast", "Não consegui mostrar a janela do navegador. Procure o Edge aberto e faça o login.", "warning"))
        try:
            await pagina.bring_to_front()
            await pagina.evaluate("window.focus()")
        except Exception:
            pass

    async def _ocultar_janela(self, pagina):
        if self.invisivel:
            await self._definir_janela(pagina, -32000, -32000, 1280, 850)

    # --- navegação e login ---

    async def _aguardar_login(self, pagina, url_destino):
        """Pausa toda a varredura até a conta estar logada. Nenhuma aba segue enquanto isso."""
        self._liberado.clear()
        try:
            await self._trazer_janela(pagina)
            self.fila.put(("progresso_extra", "⚠️ Aguardando o seu login..."))
            self.fila.put(("toast", "Ação necessária: finalize o login na janela do navegador.", "warning"))
            self.fila.put(("pedir_login",))

            self.evento_login.clear()
            while True:
                await pagina.wait_for_timeout(2000)
                if pagina.is_closed():
                    raise NavegadorFechado()
                if self.evento_login.is_set():
                    self.evento_login.clear()
                    await self._trazer_janela(pagina)
                texto, titulo, url = await _estado_pagina(pagina)
                if not _precisa_login(titulo, url, texto):
                    break

            self.fila.put(("login_resolvido",))
            self.fila.put(("toast", "✅ Login finalizado com sucesso!", "success"))
            await pagina.wait_for_timeout(2000)
            # Volta para o modo fantasma, se estiver ativo
            await self._ocultar_janela(pagina)
            if url_destino.split("?")[0].lower() not in pagina.url.lower():
                await pagina.goto(url_destino, timeout=15000)
        finally:
            self._liberado.set()

    async def _navegar_seguro(self, pagina, url, lock_login):
        """Abre a URL e espera a página estabilizar. Devolve False se a página não existir."""
        try:
            await pagina.goto(url, timeout=15000)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.warning("Falha ao abrir %s: %s", url, e)

        erros = 0
        while True:
            await self._liberado.wait()
            await pagina.wait_for_timeout(3000)
            try:
                texto, titulo, url_atual = await _estado_pagina(pagina)
                if _pagina_inexistente(texto, titulo):
                    log.warning("Página inexistente: %s", url)
                    return False
                if not _precisa_login(titulo, url_atual, texto):
                    return True
                async with lock_login:
                    # Outra aba pode ter logado enquanto esta esperava: confere de novo antes de pedir
                    texto, titulo, url_atual = await _estado_pagina(pagina)
                    if _precisa_login(titulo, url_atual, texto):
                        await self._aguardar_login(pagina, url)
            except NavegadorFechado:
                raise
            except Exception as e:
                if _parece_fechamento(e):
                    raise NavegadorFechado() from e
                # Nunca pula a conta por erro de leitura: repete e só desiste depois de muitas tentativas
                erros += 1
                log.warning("Erro ao ler %s (tentativa %d): %s", url, erros, e)
                if erros > 20:
                    raise RuntimeError(f"Não consegui ler a página {url}") from e
                await pagina.wait_for_timeout(1000)

    # --- coleta ---

    async def _extrair_hardware(self, pagina):
        try:
            texto = (await pagina.inner_text("body", timeout=self.timeout_base)).upper()
        except Exception:
            return {}, {}

        hw, datas = {}, {}
        for linha in texto.split("\n"):
            m_data = REGEX_DATA_HW.search(linha)
            data = parse_data_hw(m_data.group(1)) if m_data else None
            for tipo, regex in PADROES_HW.items():
                for val in regex.findall(linha):
                    val = val.strip()
                    if len(val) <= 3:
                        continue
                    lista = hw.setdefault(tipo, [])
                    if val not in lista:
                        lista.append(val)
                    if data and (val not in datas or data < datas[val]):
                        datas[val] = data
        return hw, {k: v.strftime("%Y-%m-%d %H:%M:%S") for k, v in datas.items()}

    async def _consultar_emaclab(self, pagina, jogador, worker_id, lock_login, enfileirar):
        steam = jogador["steam_id"]
        self.fila.put(("progresso_extra", f"[Aba {worker_id}] EMACLAB: Steam {steam}..."))
        if not await self._navegar_seguro(pagina, f"{EMAC_BASE}/user/{steam}", lock_login):
            return
        try:
            await pagina.wait_for_timeout(3000)
            dados = await pagina.evaluate(JS_EMACLAB)
            for campo in ("nick", "nome"):
                if dados[campo] != "-":
                    jogador[campo] = dados[campo]
            if jogador["gc_id"] == "Não encontrado" and dados["gc_id"] != "Não encontrado":
                jogador["gc_id"] = dados["gc_id"]

            await _clicar_texto(pagina, "HWID")
            jogador["hw"], jogador["hw_dates"] = await self._extrair_hardware(pagina)

            if self.busca_profunda:
                self.fila.put(("progresso_extra", f"[Aba {worker_id}] Procurando vínculos de {steam}..."))
                await _clicar_texto(pagina, "Contas")
                for link in await pagina.evaluate(JS_LINKS_CONTAS):
                    lid = extrair_id_limpo(link)
                    if lid:
                        enfileirar(lid)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.exception("Erro no EMACLAB (steam %s)", steam)

    async def _consultar_admin_gc(self, pagina, jogador, worker_id, lock_login):
        gc = jogador["gc_id"]
        self.fila.put(("progresso_extra", f"[Aba {worker_id}] ADMIN GC: ID {gc}..."))
        if not await self._navegar_seguro(pagina, f"{GC_BASE}/admins/membros/view/{gc}", lock_login):
            return
        try:
            await pagina.wait_for_timeout(3000)
            d = await pagina.evaluate(JS_ADMIN)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.exception("Erro no painel admin (GC %s)", gc)
            return

        for campo in ("email", "criado_em", "horas_cs", "titular_pagamento"):
            if d[campo] != "-":
                jogador[campo] = d[campo]
        if jogador["steam_id"] == "Não encontrado" and d["steam_id"] != "Não encontrado":
            jogador["steam_id"] = d["steam_id"]
        for campo in ("banido", "motivo_ban", "verificado", "assinante_tipo"):
            jogador[campo] = d[campo]

        partidas = d["partidas_lista"]
        jogador["partidas_lista"] = partidas
        jogador["partidas_formatadas"] = "\n".join(partidas[:4]) if partidas else "Nenhuma partida recente"

    def _enfileirar(self, fila, processados, lid):
        if lid in processados:
            return
        if self.limite and len(processados) + fila.qsize() >= self.limite:
            return
        fila.put_nowait(lid)

    async def _processar_id(self, pagina, worker_id, lid, processados, fila, lock_login):
        jogador = _novo_jogador(lid)
        total = self.limite or max(len(processados) + fila.qsize(), len(self.ids))
        self.fila.put(("progresso", len(processados), total, f"[Aba {worker_id}] Extraindo dados de {lid}..."))

        def enfileirar(novo):
            self._enfileirar(fila, processados, novo)

        if jogador["steam_id"] != "Não encontrado":
            await self._consultar_emaclab(pagina, jogador, worker_id, lock_login, enfileirar)
        if jogador["gc_id"] != "Não encontrado":
            await self._consultar_admin_gc(pagina, jogador, worker_id, lock_login)

        # Descarta resultados vazios (sem nick, sem GC e sem hardware)
        if jogador["nick"] != "-" or jogador["gc_id"] != "Não encontrado" or jogador["hw"]:
            self.fila.put(("resultado", jogador))

    async def _varrer(self, contexto):
        lock_login = asyncio.Lock()
        fila = asyncio.Queue()
        processados = set()
        em_andamento = {"n": 0}
        self._liberado = asyncio.Event()
        self._liberado.set()

        for lid in (self.ids[: self.limite] if self.limite else self.ids):
            fila.put_nowait(lid)

        async def trabalhador(worker_id):
            pagina = await contexto.new_page()
            try:
                while True:
                    await self._liberado.wait()
                    if self.limite and len(processados) >= self.limite:
                        break
                    try:
                        lid = fila.get_nowait()
                    except asyncio.QueueEmpty:
                        # Outra aba ainda pode enfileirar vínculos: só para quando nada estiver em andamento
                        if em_andamento["n"] == 0:
                            break
                        await asyncio.sleep(0.5)
                        continue
                    if lid in processados:
                        continue

                    processados.add(lid)
                    em_andamento["n"] += 1
                    try:
                        await self._processar_id(pagina, worker_id, lid, processados, fila, lock_login)
                    except NavegadorFechado:
                        raise
                    except Exception as e:
                        if _parece_fechamento(e):
                            raise
                        log.exception("Erro ao processar o ID %s", lid)
                    finally:
                        em_andamento["n"] -= 1
            finally:
                try:
                    await pagina.close()
                except Exception:
                    pass

        await asyncio.gather(*(trabalhador(i) for i in range(1, 4)))

    async def _run_async(self):
        from playwright.async_api import async_playwright

        try:
            async with async_playwright() as p:
                contexto = await p.chromium.launch_persistent_context(
                    user_data_dir=SESSAO_PATH,
                    channel="msedge",
                    headless=False,
                    no_viewport=True,
                    args=_args_navegador(self.invisivel),
                )
                await contexto.route("**/*", _bloquear_pesados)
                await self._varrer(contexto)
            self.fila.put(("fim",))
        except Exception as e:
            if isinstance(e, NavegadorFechado) or _parece_fechamento(e):
                self.fila.put(("erro", "Operação cancelada: navegador fechado."))
            else:
                log.exception("Falha na varredura")
                self.fila.put(("erro", f"Erro na varredura: {e}"))


# ==========================================
# MOTOR 2: ENFORCEMENT (PUNIÇÕES)
# ==========================================

# Metadados de cada alvo do plano: como registrar e contar o resultado
INFO_SMURF = {"registro": "Smurf", "status": "Banida", "conta": "smurf", "historico": True, "acao": "ban"}
INFO_PRINCIPAL = {"registro": "Principal", "status": "Punida", "conta": "principal", "historico": False, "acao": "cartao"}
# Ban por Smurf sem punir a principal: ela só recebe uma observação no perfil (nenhum ponto no placar)
INFO_SMURF_SEM_PUNICAO = {"registro": "Smurf (sem punição)", "status": "Banida", "conta": "smurf", "historico": True,
                          "acao": "ban"}
INFO_PRINCIPAL_OBS = {"registro": "Principal (observação)", "status": "Observada", "conta": None, "historico": False,
                      "acao": "observacao"}
INFO_INVERSAO_PRINCIPAL = {"registro": "Principal (Inversão)", "status": "Punida", "conta": None, "historico": False,
                           "acao": "desbanir_e_cartao"}
INFO_INVERSAO_SMURF = {"registro": "Smurf (Inversão)", "status": "Banida", "conta": None, "historico": True, "acao": "ban"}
INFO_COMPARTILHAMENTO = {"registro": "Compartilhamento", "status": "Punida", "conta": "principal", "historico": True,
                         "acao": "cartao"}
INFO_TOX_BAN = {"registro": "Toxicidade", "status": "Banida", "conta": None, "historico": True, "acao": "ban"}
# conta=None: a punição por toxicidade NÃO entra mais em "principais punidas" (placar de smurf);
# ela tem registros próprios (nível e prova) na tela Registros > Toxicidade.
INFO_TOX_PUNICAO = {"registro": "Toxicidade", "status": "Punida", "conta": None, "historico": True, "acao": "cartao"}
INFO_ALERTA = {"registro": "Alerta", "status": "Enviado", "conta": None, "historico": True, "acao": "alerta"}


class GargaEnforcer(threading.Thread):
    def __init__(self, modo, main_id, smurfs_ids, obs_principal, obs_smurfs, admin_id,
                 nivel_punicao, main_inativa, fila_eventos, evento_login, invisivel,
                 nivel_por_alvo=None, toxicidade=None, prova="", punir_principal=True, contexto=None):
        super().__init__(daemon=True)
        self.modo = modo
        self.main_id = main_id
        self.smurfs_ids = list(smurfs_ids)
        self.obs_principal = (obs_principal or "").strip()
        self.obs_smurfs = (obs_smurfs or "").strip()
        self.admin_id = admin_id
        self.nivel_punicao = nivel_punicao
        self.main_inativa = main_inativa
        self.fila = fila_eventos
        self.evento_login = evento_login
        self.invisivel = invisivel
        self.nivel_por_alvo = nivel_por_alvo or {}
        self.toxicidade = toxicidade or {}
        self.prova = (prova or "").strip()
        # Ban por Smurf pune as duas contas (a principal, se informada, é punida sempre); o tipo "sem punição" só
        # lança observação na principal. O tipo decide, não o parâmetro `punir_principal` (mantido por compatibilidade).
        self.punir_principal = modo != MODO_SMURF_SEM_PUNICAO
        # dados extras que vão junto de cada registro do histórico na nuvem (ex.: origem "analise", report, quem operou)
        self.contexto = dict(contexto or {})

        self.stats = {"smurfs": 0, "principais": 0}
        self.smurfs_executadas = []
        self._ctx = None
        self._pagina_atual = None

    # --- ciclo principal ---

    def run(self):
        from playwright.sync_api import sync_playwright

        if not _tentar_reservar_navegador(self.fila):
            return
        try:
            plano = self._montar_plano()
            with sync_playwright() as p:
                self._ctx = self._abrir(p, headless=False, args=_args_navegador(self.invisivel))
                try:
                    self._executar_plano(p, plano)
                finally:
                    _fechar(self._ctx)

            principal = self.main_id if self.modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_INVERSAO) else "Vários"
            self.fila.put(("fim_ban", self.stats["smurfs"], self.stats["principais"], principal, self.smurfs_executadas))
        except NavegadorFechado:
            self.fila.put(("erro", "Operação abortada: navegador fechado."))
        except Exception as e:
            if _parece_fechamento(e):
                self.fila.put(("erro", "Operação abortada: navegador fechado."))
            else:
                log.exception("Falha no enforcement")
                self.fila.put(("erro", str(e)))
        finally:
            _liberar_navegador()

    def _alvo(self, id_, estado, detalhe=""):
        self.fila.put(("alvo", id_, estado, detalhe))

    def _executar_plano(self, p, plano):
        total = len(plano)
        for atual, (alvo, acoes, info) in enumerate(plano, start=1):
            self._com_sessao(
                p,
                lambda a=alvo, c=acoes, i=info, n=atual, t=total: self._executar_alvo(a, c, i, n, t),
                alvo,
            )

    def _com_sessao(self, p, passo, alvo):
        """Executa o passo para um alvo; se a sessão expirar, faz novo login e tenta de novo.

        O passo devolve None em caso de sucesso ou uma tupla (estado, detalhe) quando não
        executou de fato (ignorado ou falhou).
        """
        self._alvo(alvo, "executando")
        while True:
            try:
                resultado = passo()
                estado, detalhe = resultado or ("concluido", "Feito")
                self._alvo(alvo, estado, detalhe)
                return
            except SessaoExpirada as e:
                self._ctx = self._relogin(p, self._ctx, e.args[0] if e.args else GC_BASE)

    # --- planejamento: transforma a escolha da tela em ações ---

    def _nivel(self, alvo):
        return self.nivel_por_alvo.get(alvo) or self.nivel_punicao.split(" ")[0]

    def _com_prova(self, nota):
        return f"{self.prova} - {nota}" if self.prova else nota

    def _ban(self, motivo, nota):
        return {"tipo": "ban", "motivo": motivo, "nota": self._com_prova(nota)}

    def _punicao(self, alvo, motivo_id, nota, reporters, partida="", principal=False):
        nivel, reputacao = self._nivel(alvo), "-15"
        if principal and self.main_inativa:
            nivel, reputacao = "1", "0"
        return {
            "tipo": "punicao", "reason": motivo_id, "nivel": nivel, "reputacao": reputacao,
            "nota": self._com_prova(nota), "reporters": reporters, "partida": partida,
        }

    def _punicao_principal(self, nota):
        return self._punicao(self.main_id, MOTIVO_SMURF_ID, nota, self.admin_id, principal=True)

    def _nota_smurf(self):
        # Sem principal informada, o ban da secundária não cita nenhuma conta principal
        nota = f"Conta principal: {GC_LINK_PUBLICO}/player/{self.main_id}" if self.main_id else ""
        if self.obs_smurfs:
            nota = f"{nota} - {self.obs_smurfs}" if nota else self.obs_smurfs
        return nota

    def _nota_observacao_principal(self):
        urls = " | ".join(f"{GC_LINK_PUBLICO}/player/{s}" for s in self.smurfs_ids)
        rotulo = "Conta secundária" if len(self.smurfs_ids) == 1 else "Contas secundárias"
        nota = f"{rotulo}: {urls} (sem punição na principal por conta do tempo)"
        return nota + (f" - {self.obs_principal}" if self.obs_principal else "")

    def _nota_principal(self):
        urls = " | ".join(f"{GC_LINK_PUBLICO}/player/{s}" for s in self.smurfs_ids)
        prefixo = "[ALERTA - INATIVIDADE] " if self.main_inativa else ""
        nota = f"{prefixo}Contas secundárias: {urls}"
        return nota + (f" - {self.obs_principal}" if self.obs_principal else "")

    def _nota_inversao_principal(self):
        return f"[INVERSÃO DE PUNIÇÃO] {self.obs_principal}".strip()

    def _nota_inversao_smurf(self):
        nota = f"Inversão de punição - Conta principal: {GC_LINK_PUBLICO}/player/{self.main_id}"
        return nota + (f" - {self.obs_principal}" if self.obs_principal else "")

    def _nota_comp(self):
        nota = "Punição por compartilhamento de conta."
        return nota + (f" - {self.obs_smurfs}" if self.obs_smurfs else "")

    def _nota_toxicidade(self):
        t = self.toxicidade
        return f"{t['descricao']} - {t['partida_txt']} _ {t['reportante_txt']}"

    def _montar_plano(self):
        """Lista de (alvo, [ações], info). Cada ação é executada na ordem."""
        if self.modo == MODO_COMPARTILHAMENTO:
            return [
                (c, [self._punicao(c, MOTIVO_COMPARTILHAMENTO_ID, self._nota_comp(), self.admin_id)], INFO_COMPARTILHAMENTO)
                for c in self.smurfs_ids
            ]

        if self.modo == MODO_TOXICIDADE:
            return self._plano_toxicidade()

        if self.modo == MODO_ALERTA:
            return self._plano_alerta()

        if self.modo == MODO_INVERSAO:
            # A conta que estava punida vira principal; a outra vira smurf
            plano = [(self.main_id, [{"tipo": "desbanir"}, self._punicao_principal(self._nota_inversao_principal())],
                      INFO_INVERSAO_PRINCIPAL)]
            plano += [(s, [self._ban(MOTIVO_SMURF, self._nota_inversao_smurf())], INFO_INVERSAO_SMURF)
                      for s in self.smurfs_ids]
            return plano

        # Ban por Smurf: smurfs recebem permaban; a principal (opcional) recebe a punição escolhida
        # ou, sem punir, só uma observação no perfil
        info_smurf = INFO_SMURF_SEM_PUNICAO if self.modo == MODO_SMURF_SEM_PUNICAO else INFO_SMURF
        plano = [(s, [self._ban(MOTIVO_SMURF, self._nota_smurf())], info_smurf) for s in self.smurfs_ids]
        if self.main_id and self.punir_principal:
            plano.append((self.main_id, [self._punicao_principal(self._nota_principal())], INFO_PRINCIPAL))
        elif self.main_id:
            plano.append((self.main_id, [{"tipo": "observacao", "texto": self._nota_observacao_principal()}],
                          INFO_PRINCIPAL_OBS))
        return plano

    def _plano_toxicidade(self):
        t = self.toxicidade
        plano = []
        for alvo in self.smurfs_ids:
            nivel = self.nivel_por_alvo.get(alvo)
            if nivel is None:
                raise ValueError(f"Nível de punição não definido para {alvo}")
            if nivel == NIVEL_BAN:
                plano.append((alvo, [self._ban(MOTIVO_TOXICIDADE_BAN, self._nota_toxicidade())], INFO_TOX_BAN))
            else:
                acao = self._punicao(alvo, t["motivo_id"], self._nota_toxicidade(), t["reportante_id"],
                                     partida=t["partida_id"])
                plano.append((alvo, [acao], INFO_TOX_PUNICAO))
        return plano

    def _plano_alerta(self):
        """Alerta: só envia a mensagem padrão ao jogador. Não aplica cartão nem ban."""
        a = self.toxicidade
        acao = {"tipo": "mensagem", "nome": a["nome"], "obs": a.get("obs", a["nome"]),
                "assunto": a["assunto"], "texto": a["texto"]}
        return [(alvo, [acao], INFO_ALERTA) for alvo in self.smurfs_ids]

    # --- execução ---

    def _executar_alvo(self, alvo, acoes, info, atual, total):
        self.fila.put(("progresso_ban", f"Aplicando em {alvo}...", atual, total))
        pagina = self._pagina()
        try:
            for acao in acoes:
                if acao["tipo"] == "desbanir":
                    resultado = self._desbanir(pagina, alvo)
                elif acao["tipo"] == "ban":
                    resultado = self._aplicar_ban(pagina, alvo, acao)
                elif acao["tipo"] == "mensagem":
                    resultado = self._enviar_mensagem(pagina, alvo, acao)
                elif acao["tipo"] == "observacao":
                    resultado = self._lancar_observacao(pagina, alvo, acao)
                else:
                    resultado = self._aplicar_punicao(pagina, alvo, acao)
                if resultado:
                    return resultado
        except (SessaoExpirada, NavegadorFechado):
            raise
        except Exception as e:
            if _parece_fechamento(e):
                raise NavegadorFechado() from e
            log.exception("Falha ao aplicar em %s", alvo)
            self.fila.put(("toast", f"{alvo}: falhou. Ver logs.", "error"))
            return ("falhou", "Erro, ver logs")

        self._registrar(alvo, info)
        return None

    def _registrar(self, alvo, info):
        if info["conta"] == "smurf":
            self.stats["smurfs"] += 1
            s, p_ = update_local_score(self.admin_id, 1, 0)
            self.fila.put(("placar", s, p_))
        elif info["conta"] == "principal":
            self.stats["principais"] += 1
            s, p_ = update_local_score(self.admin_id, 0, 1)
            self.fila.put(("placar", s, p_))
        if info["historico"]:
            self.smurfs_executadas.append(alvo)
        self.fila.put(("toast", f"{info['registro']} {alvo}: {info['status'].lower()}.", "success"))
        self._historico_nuvem(alvo, info)
        if info["registro"] == "Toxicidade":
            # nível aplicado (1 a 5 ou ban) e link de prova: dados para a tela Registros > Toxicidade
            extra = {"nivel": "ban" if info["status"] == "Banida" else str(self._nivel(alvo)), "prova": self.prova}
            self.fila.put(("registro_salvo", alvo, info["registro"], info["status"], extra))
        else:
            self.fila.put(("registro_salvo", alvo, info["registro"], info["status"]))

    def _payload_historico(self, alvo, info):
        """O que ficou registrado na nuvem: quem fez (admin_id vai no registro), o quê, em quem, e com quem se liga
        (principal <-> secundárias), nível do cartão, motivo e, na toxicidade, report/partida/reportante/prova."""
        acao = info.get("acao") or ""
        payload = {"acao": acao, "modo": self.modo}
        if acao in ("cartao", "desbanir_e_cartao") or (acao == "ban" and self.modo == MODO_TOXICIDADE):
            payload["nivel"] = "ban" if acao == "ban" else str(self._nivel(alvo))
        if self.modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_INVERSAO) and self.main_id:
            if alvo == self.main_id:
                payload["principal"] = self.main_id
                payload["secundarias"] = list(self.smurfs_ids)
                payload["punida"] = acao in ("cartao", "desbanir_e_cartao")
                if payload["punida"] and self.main_inativa:
                    payload["principal_inativa"] = True
            else:
                payload["principal"] = self.main_id
                payload["principal_punida"] = self.punir_principal if self.modo != MODO_INVERSAO else True
        if self.modo == MODO_TOXICIDADE and self.toxicidade:
            for chave_origem, chave in (("partida_id", "partida"), ("reportante_id", "reportante"), ("motivo_id", "motivo_id")):
                if self.toxicidade.get(chave_origem):
                    payload[chave] = str(self.toxicidade[chave_origem])
            if self.prova:
                payload["prova"] = self.prova
        payload.update({k: v for k, v in self.contexto.items() if v not in (None, "")})
        return payload

    def _historico_nuvem(self, alvo, info):
        """Grava este passo no histórico compartilhado (fila local cifrada + envio em segundo plano). Nunca levanta."""
        try:
            from .nucleo import registrar_historico
            registrar_historico(info["registro"], alvo, info["status"], self.admin_id,
                                payload_extra=self._payload_historico(alvo, info))
        except Exception:
            log.exception("Falha ao registrar %s no histórico da nuvem", alvo)

    def _desbanir(self, pagina, alvo):
        self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
        btn = pagina.locator("#unBan").first
        btn.wait_for(state="attached", timeout=4000)
        _clicar(btn)
        pagina.wait_for_timeout(2000)
        _parar(pagina)
        return None

    def _aplicar_ban(self, pagina, alvo, acao):
        self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
        texto = pagina.inner_text("body").lower()
        ja_banida = any(t in texto for t in ("perfil banido", "este usuário está banido", "banned", "membro banido"))
        if ja_banida or pagina.locator("a:has-text('Desbanir'), button:has-text('Desbanir')").count() > 0:
            return ("ignorado", "Já banida")

        btn = pagina.locator("a[data-form-id='formBanir'], button:has-text('Banir'), a:has-text('Banir')").first
        btn.wait_for(state="attached", timeout=4000)
        pagina.evaluate(JS_REMOVER_MODAIS)
        _clicar(btn)
        _esperar_campo(pagina, "select#pMotivoBan", 4000)

        _preencher(pagina, "select#pMotivoBan", acao["motivo"])
        _preencher(pagina, "input#pTempoBan", TEMPO_PERMABAN)
        _preencher(pagina, "input#pOBSBan", acao["nota"])
        pagina.evaluate(JS_REMOVER_SOBREPOSICOES)
        _clicar(pagina.locator("form#formBanir button[type='submit']").first)
        pagina.wait_for_timeout(2000)
        _parar(pagina)
        return None

    def _enviar_mensagem(self, pagina, alvo, acao):
        """Abre a mensagem pelo botão de envelope da página do jogador e envia o alerta."""
        self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
        envelope = pagina.locator("a:has(i.fa-envelope)").first
        envelope.wait_for(state="attached", timeout=4000)
        _clicar(envelope)
        pagina.locator("#enviarMensagem").wait_for(state="visible", timeout=8000)
        _preencher(pagina, "#enviarMensagem input[name='subject']", acao["assunto"])
        _preencher(pagina, "#enviarMensagem textarea[name='message']", acao["texto"])
        # Print da janela do pop-up já preenchida, antes de enviar: é a prova do que foi mandado
        caminho = os.path.join(PRINTS_DIR, f"{alvo}_{datetime.now():%Y%m%d_%H%M%S}.png")
        _capturar_modal(pagina, caminho)
        _clicar(pagina.locator("#enviarMensagem .enviar-mensagem-btn").first)
        # Só conta como enviado quando o site confirmar
        pagina.locator(".enviar-success-content").wait_for(state="visible", timeout=10000)
        _parar(pagina)
        self._registrar_print(pagina, alvo, acao, caminho)
        return None

    def _registrar_print(self, pagina, alvo, acao, caminho):
        """Envia o print do formulário ao Drive e registra o link na observação do jogador."""
        if not (SELETOR_OBS_TEXTO and SELETOR_OBS_ENVIAR):
            raise RuntimeError("Formulário de observações não configurado (SELETOR_OBS_TEXTO/ENVIAR no core.py)")

        link = _enviar_drive(caminho)

        self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}")
        _clicar(pagina.locator(SELETOR_OBS_TAB).first)
        pagina.wait_for_timeout(1500)
        _preencher(pagina, SELETOR_OBS_TEXTO, f"{link} - {acao['obs']}")
        _clicar(pagina.locator(SELETOR_OBS_ENVIAR).first)
        pagina.wait_for_timeout(2000)
        # Só registra como feito se a observação com o link aparecer na lista
        if link not in pagina.locator(SELETOR_OBS_LISTA).inner_text():
            raise RuntimeError("A observação com o print não apareceu na lista de observações")
        _parar(pagina)
        if self.invisivel:
            _ocultar_janela_sync(pagina)
        self.fila.put(("alerta_feito", alvo, acao["obs"], link))

    def _lancar_observacao(self, pagina, alvo, acao):
        """Adiciona uma observação no perfil do membro (admin > membros > view > Observações), sem punir."""
        if not (SELETOR_OBS_TEXTO and SELETOR_OBS_ENVIAR):
            raise RuntimeError("Formulário de observações não configurado (SELETOR_OBS_TEXTO/ENVIAR no core.py)")
        self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}")
        _clicar(pagina.locator(SELETOR_OBS_TAB).first)
        pagina.wait_for_timeout(1500)
        _preencher(pagina, SELETOR_OBS_TEXTO, acao["texto"])
        _clicar(pagina.locator(SELETOR_OBS_ENVIAR).first)
        pagina.wait_for_timeout(2000)
        # Só conta como feita se a observação aparecer na lista
        if acao["texto"][:40] not in pagina.locator(SELETOR_OBS_LISTA).inner_text():
            raise RuntimeError("A observação não apareceu na lista de observações")
        _parar(pagina)
        return None

    def _aplicar_punicao(self, pagina, alvo, acao):
        self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}")
        _abrir_punicoes(pagina)
        _preencher(pagina, "select#reasonId", acao["reason"])
        _preencher(pagina, "input#reputationDrop", acao["reputacao"])
        _preencher(pagina, "select#punishmentLevel", acao["nivel"])
        if acao["partida"]:
            _preencher(pagina, "input#matchId", acao["partida"])
        _preencher(pagina, "input#note", acao["nota"])
        _preencher(pagina, "input#reporters", acao["reporters"])
        _submeter_punicao(pagina)
        return None

    # --- navegador ---

    def _abrir(self, p, headless, args=None):
        return p.chromium.launch_persistent_context(
            user_data_dir=SESSAO_PATH,
            channel="msedge",
            headless=headless,
            no_viewport=True,
            args=args or [],
        )

    def _pagina(self):
        if self._pagina_atual is None or self._pagina_atual.is_closed():
            pagina = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
            pagina.on("dialog", lambda d: d.accept())
            self._pagina_atual = pagina
        return self._pagina_atual

    def _ir_para(self, pagina, url):
        """Abre a URL e espera estabilizar. Levanta SessaoExpirada se a conta pedir login."""
        try:
            # só até o HTML estar pronto: esperar o "load" inteiro (imagens, rastreadores) levava ~3 s a mais por página
            pagina.goto(url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            if _parece_fechamento(e):
                raise NavegadorFechado() from e
            log.warning("Falha ao abrir %s: %s", url, e)

        alvo = url.rstrip("/").split("/")[-1].lower()
        erros = 0
        espera = ESPERA_ESTABILIZAR_INICIAL
        while True:
            pagina.wait_for_timeout(espera)
            espera = 2500   # se precisou repetir (redirecionamento/erro), volta à pausa longa de antes
            try:
                url_atual = pagina.url.lower()
                if alvo not in url_atual and not any(t in url_atual for t in ("login", "auth")):
                    # Redirecionamento inesperado: nunca age numa página que não é a do alvo
                    erros += 1
                    if erros > 5:
                        raise RuntimeError(f"A página não corresponde ao alvo {alvo} (parou em {url_atual})")
                    pagina.goto(url, wait_until="domcontentloaded", timeout=10000)
                    continue

                texto, titulo, _ = _estado_sync(pagina)
                if _pagina_inexistente(texto, titulo):
                    raise PaginaInexistente(url)
                if _precisa_login(titulo, url_atual, texto):
                    raise SessaoExpirada(url)
                return
            except (SessaoExpirada, PaginaInexistente, RuntimeError):
                raise
            except Exception as e:
                if _parece_fechamento(e):
                    raise NavegadorFechado() from e
                erros += 1
                log.warning("Erro ao ler %s (tentativa %d): %s", url, erros, e)
                if erros > 20:
                    raise RuntimeError(f"Não consegui ler a página {url}") from e
                pagina.wait_for_timeout(1000)

    def _relogin(self, p, contexto_antigo, url):
        """Mostra o navegador normal na página que pediu login e só volta quando a conta estiver logada."""
        _fechar(contexto_antigo)
        self.fila.put(("toast", "⚠️ Sessão expirada! Resolva o login no navegador.", "warning"))
        self.fila.put(("progresso_extra", "Aguardando conclusão do login..."))
        self.fila.put(("pedir_login",))

        contexto = self._abrir(p, headless=False)
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        pagina.goto(url, timeout=15000)

        # Só conta como login resolvido depois de ver a tela de login e ela sair
        viu_login = False
        self.evento_login.clear()
        while contexto.pages:
            pagina.wait_for_timeout(2000)
            if self.evento_login.is_set():
                self.evento_login.clear()
                try:
                    pagina.bring_to_front()
                except Exception:
                    pass
            em_login = any(_pagina_em_login(pg) for pg in contexto.pages)
            if em_login:
                viu_login = True
            elif viu_login:
                self.fila.put(("login_resolvido",))
                self.fila.put(("toast", "✅ Login detectado! Retomando automação...", "success"))
                break

        _fechar(contexto)
        self._pagina_atual = None
        return self._abrir(p, headless=self.invisivel, args=_args_navegador(self.invisivel))


# ==========================================
# MOTOR 3: GOOGLE SHEETS
# ==========================================

class GargaSheetAPIWorker(threading.Thread):
    SCOPES = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]

    def __init__(self, nome, quantidade_total, fila, admin_id="", ja_enviado=None):
        """`quantidade_total` = bans do dia no software; `ja_enviado` = quanto disso a planilha já recebeu antes.
        Só a diferença é somada à célula do dia (o que foi ajustado à mão na planilha nunca é sobrescrito)."""
        super().__init__(daemon=True)
        self.nome = nome
        self.quantidade = quantidade_total
        self.fila = fila
        self.admin_id = admin_id
        self.ja_enviado = ja_enviado

    def run(self):
        try:
            self.fila.put(("notificacao_planilha", "Sincronizando placar com os servidores Google..."))
            hoje_txt, hoje_iso = datetime.now().strftime("%d/%m/%Y"), _hoje()
            acao, novo_valor, delta = self._sincronizar(hoje_txt, hoje_iso)
            if acao == "nada":
                self.fila.put(("fim_planilha", f"Nada novo para enviar: a planilha já recebeu os {self.ja_enviado} bans de hoje."))
                return
            if acao == "criada":
                self.fila.put(("fim_planilha", f"Planilha: linha do dia criada com {novo_valor} (+{delta})."))
            else:
                self.fila.put(("fim_planilha", f"Planilha atualizada: +{delta} (agora {novo_valor})."))
        except Exception as e:
            log.exception("Falha na API do Google Sheets")
            self.fila.put(("erro", f"Falha na API Sheets: {e}"))
        finally:
            self.fila.put(("reset_planilha",))

    def _sincronizar(self, hoje, hoje_iso):
        """Soma a diferença na planilha e só DEPOIS guarda o total enviado (se algo falhar, a próxima tentativa envia a
        mesma diferença). Devolve (acao, valor_na_celula, delta); acao 'nada' = nada novo."""
        import gspread
        from google.oauth2.service_account import Credentials

        if not os.path.exists(CRED_PATH):
            raise FileNotFoundError("Arquivo credentials.json ausente.")
        credenciais = Credentials.from_service_account_file(CRED_PATH, scopes=self.SCOPES)
        planilha = gspread.authorize(credenciais).open_by_key(SHEET_ID)

        aba = next((ws for ws in planilha.worksheets() if ws.title.strip().lower() == ABA_CONTAGEM), None)
        if aba is None:
            raise RuntimeError("Aba 'Contagem de Banidos' não encontrada na planilha.")

        linhas = aba.get_all_values()
        if self.ja_enviado is None:
            # Primeiro envio com a lógica nova neste dia: o envio antigo gravava o TOTAL numa linha "BOT AUTO". Isso já
            # está na planilha, então conta como enviado (senão seria somado de novo).
            self.ja_enviado = min(int(self.quantidade), soma_bot_do_dia(linhas, self.nome, hoje))
        delta = calcular_delta_planilha(self.quantidade, self.ja_enviado)
        if delta == 0:
            set_planilha_enviado(self.admin_id, self.nome, self.quantidade, hoje_iso)
            return "nada", None, 0
        acao, novo = somar_na_aba(aba, self.nome, hoje, delta, linhas)
        set_planilha_enviado(self.admin_id, self.nome, self.quantidade, hoje_iso)
        return acao, novo, delta


def soma_bot_do_dia(linhas, nome, hoje):
    """Soma das linhas "BOT AUTO" do dia desta pessoa: o que o envio antigo (que gravava o total) já tinha posto."""
    total = 0
    for row in linhas:
        if (len(row) >= 5 and row[0].strip().lower() == nome.strip().lower() and row[1].strip() == hoje
                and row[4].strip().upper() == "BOT AUTO"):
            try:
                total += _inteiro_da_celula(row[2])
            except ValueError:
                pass
    return total


def calcular_delta_planilha(total_hoje, ja_enviado):
    """Quanto falta somar na planilha: o total do dia menos o que ela já recebeu. Nunca negativo (se o contador local
    ficou menor que o já enviado, não se subtrai nada da planilha)."""
    return max(0, int(total_hoje) - int(ja_enviado))


def _linha_do_dia(linhas, nome, hoje):
    """Número (1-based) da linha do dia desta pessoa (nome + data), ou None. Vale a linha criada à mão ou pelo bot:
    a assinatura da linha não importa, só o dia e o nome."""
    for i, row in enumerate(linhas, start=1):
        if len(row) >= 2 and row[0].strip().lower() == nome.strip().lower() and row[1].strip() == hoje:
            return i
    return None


def _inteiro_da_celula(texto):
    t = str(texto or "").strip()
    if t == "":
        return 0
    try:
        return int(float(t.replace(",", ".")))
    except ValueError:
        raise ValueError(f"A célula do dia na planilha tem '{t}', que não é um número. Corrija na planilha e envie de novo.") from None


def somar_na_aba(aba, nome, hoje, delta, linhas=None):
    """SOMA `delta` ao valor que está na planilha (lido agora, com os ajustes manuais) na linha do dia desta pessoa;
    cria a linha do dia se não existir. Devolve ("atualizada"|"criada", novo valor)."""
    linhas = aba.get_all_values() if linhas is None else linhas
    alvo = _linha_do_dia(linhas, nome, hoje)
    if alvo:
        atual = _inteiro_da_celula(linhas[alvo - 1][2] if len(linhas[alvo - 1]) > 2 else "")
        novo = atual + delta
        aba.update_cell(alvo, 3, str(novo))
        return "atualizada", novo
    aba.append_row([nome, hoje, str(delta), "Não", "BOT AUTO"])
    return "criada", delta