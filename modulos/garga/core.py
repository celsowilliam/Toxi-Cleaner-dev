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
import time
from urllib.parse import urlsplit
from datetime import datetime

from .nucleo import criar_config
from .security import carregar_criptografado, salvar_criptografado
from toxigarga_core.seguranca.trava_acoes import checar_partes
from toxigarga_core.acoes import resolvido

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
# Grava o Resultado da análise e o Comentário da Staff na página do report (cx.gamersclub.com.br), depois das punições
MODO_RESULTADO = "Resultado do report"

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
# Lista fechada do select#pMotivoBan da página do jogador (captura de 10/11/2026). O valor é o próprio texto.
MOTIVOS_BAN = [(m, m) for m in (
    MOTIVO_TOXICIDADE_BAN,
    "Entrar em contato com a administração",
    "Entrar em contato com a administração - Chargeback",
    "Infração das Regras de Campeonato",
    "Conta banida por violação dos Termos de Uso",
    MOTIVO_SMURF,
)]
TEMPO_PERMABAN = "99999"

# O perfil do navegador é único: só uma automação pode usá-lo por vez
_lock_navegador = threading.Lock()


# Serviços de segundo plano (ex.: leitor de nick da Análise) que só seguram o perfil por conveniência: quando uma
# automação do Garga precisa dele, eles o devolvem na hora em vez de a automação falhar
LIBERADORES_NAVEGADOR = []
ESPERA_LIBERAR_NAVEGADOR = 25.0   # s


def _reservar_lock_local(fila):
    if _lock_navegador.acquire(blocking=False):
        return True
    for liberar in list(LIBERADORES_NAVEGADOR):
        try:
            liberar()
        except Exception:
            log.debug("Liberador do navegador falhou", exc_info=True)
    fim = time.monotonic() + ESPERA_LIBERAR_NAVEGADOR
    while time.monotonic() < fim:
        if _lock_navegador.acquire(blocking=False):
            return True
        time.sleep(0.3)
    fila.put(("erro", "Já existe uma automação com o navegador em andamento."))
    return False


# F4: o `_lock_navegador` só vale dentro de UM processo. A reserva entre processos (mutex nomeado do Windows, por perfil) impede
# que o app novo e o Painel Clássico abram o mesmo PerfilGarga juntos. O mutex é do thread que o pegou: quem reserva é quem libera.
_reservas_perfil = {}
MSG_PERFIL_EM_USO = ("O navegador do Garga já está em uso por outro programa (o Painel Clássico ou o app novo). "
                     "Feche um deles ou espere terminar e tente de novo. Nada foi aberto.")


def _reservar_perfil_entre_processos():
    from toxigarga_core.seguranca.perfil_lock import ReservaPerfil      # vai sempre no exe: sem fallback silencioso
    reserva = ReservaPerfil(SESSAO_PATH)
    if not reserva.adquirir(ESPERA_LIBERAR_NAVEGADOR):
        return False
    antiga = _reservas_perfil.pop(threading.get_ident(), None)
    if antiga is not None:
        antiga.liberar()
    _reservas_perfil[threading.get_ident()] = reserva
    return True


def _tentar_reservar_navegador(fila):
    if not _reservar_lock_local(fila):
        return False
    try:
        tem = _reservar_perfil_entre_processos()
    except Exception:
        log.exception("Reserva do perfil entre processos falhou")
        tem = False
    if not tem:                     # falha fechada: sem o perfil só seu, nada é aberto
        _lock_navegador.release()
        fila.put(("erro", MSG_PERFIL_EM_USO))
        return False
    return True


def _liberar_navegador():
    reserva = _reservas_perfil.pop(threading.get_ident(), None)
    try:
        _lock_navegador.release()
    finally:
        if reserva is not None:
            reserva.liberar()


# ==========================================
# LOGS
# ==========================================

_logs_configurados = False


def configurar_logs():
    """Liga o log em arquivo (garga_system.log, rotativo, com segredos mascarados). Idempotente: o motor e as telas
    chamam, porque no app unificado nenhuma janela do Garga o fazia e os erros das automações sumiam sem rastro."""
    global _logs_configurados
    if _logs_configurados:
        return
    _logs_configurados = True
    from logging.handlers import RotatingFileHandler
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    try:
        arquivo = RotatingFileHandler(LOG_PATH, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    except OSError:
        return   # sem permissão na pasta de dados: o app segue sem log em arquivo
    arquivo.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s"))
    raiz.addHandler(arquivo)
    try:
        from toxigarga_core.seguranca import instalar_mascara
        instalar_mascara(raiz)
    except Exception:
        pass


def ultimas_linhas_do_log(linhas=200, caminho=None):
    """Últimas linhas do log (com os segredos mascarados), para mostrar na tela. Texto vazio se ainda não há log."""
    caminho = caminho or LOG_PATH
    try:
        with open(caminho, "rb") as f:
            f.seek(0, os.SEEK_END)
            tamanho = f.tell()
            f.seek(max(0, tamanho - 400_000))
            bruto = f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    ultimas = "\n".join(bruto.splitlines()[-linhas:])
    try:
        from toxigarga_core.seguranca import mascarar
        return mascarar(ultimas)
    except Exception:
        return ultimas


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
_FORMATOS_HW = ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M")


def extrair_id_limpo(texto):
    """Devolve o ID (Steam64 ou GC) presente no texto, ou None."""
    texto = str(texto).strip()
    for regex in (_RE_STEAM, _RE_GC_URL, _RE_GC_NUM):
        m = regex.search(texto)
        if m:
            return m.group(1)
    return None


def eh_id_steam(valor):
    """True se o ID é um Steam64 (a URL do painel EMAC traz esse, não o ID da GC)."""
    return bool(_RE_STEAM.fullmatch(str(valor or "").strip()))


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


def sincronizar_dados_nuvem_para_local(admin_id, exigir_nuvem=False):
    """Puxa o placar da nuvem para o local. Devolve (smurfs, principais).

    `exigir_nuvem`: em vez de devolver o número local calado quando a nuvem não foi consultada (dia corrigido, sem
    conexão ou falha), levanta erro. É o que o app novo usa para nunca dizer "atualizado" sem ter atualizado."""
    admin_id = str(admin_id).strip()
    hoje = _hoje()
    with _lock_placar:
        entrada = _entrada_placar(_carregar_dados(), hoje, admin_id)
        local_s, local_p = entrada["smurfs"], entrada["principais"]
        corrigido = bool(entrada.get("corrigido"))

    if corrigido:       # o staff acertou o número à mão hoje: a nuvem (que só sobe) não pode devolver o antigo
        if exigir_nuvem:
            raise RuntimeError("placar corrigido hoje")
        return local_s, local_p
    equipe = _cliente_equipe()
    client = None if equipe else get_supabase()
    if not equipe and not client:
        if exigir_nuvem:
            raise RuntimeError("sem conexão com a nuvem")
        return local_s, local_p
    try:
        final_s, final_p = (_sincronizar_equipe(equipe, hoje, local_s, local_p) if equipe
                            else _sincronizar_nuvem(client, hoje, admin_id, local_s, local_p))
    except Exception:
        log.exception("Falha ao sincronizar o placar com a nuvem")
        if exigir_nuvem:
            raise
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


def _corrigir_na_nuvem(hoje, admin_id, smurfs, principais):
    """Define (não soma, não usa o maior) o total do dia na nuvem. Falha em silêncio: o local já está certo."""
    equipe = _cliente_equipe()
    try:
        if equipe:
            equipe.placar_corrigir(hoje, smurfs, principais)      # precisa da migration 0005; sem ela só o PC é corrigido
            return
        client = get_supabase()
        if client:
            client.table(TABELA_STATS).update({"smurfs_banidas": smurfs, "principais_punidas": principais}
                                              ).eq("data", hoje).eq("admin_id", admin_id).execute()
    except Exception:
        log.exception("Falha ao corrigir o placar na nuvem")


def corrigir_placar(admin_id, smurfs, principais=None):
    """Correção manual do placar do dia (o staff vê um número errado e quer o certo). Define o valor, em vez de somar,
    e marca o dia como corrigido para a nuvem não devolver o número antigo (ela só sobe). Também baixa a memória do
    "já enviado à planilha" para não passar do novo total. Devolve (smurfs, principais)."""
    admin_id = str(admin_id).strip()
    smurfs = int(smurfs)
    if smurfs < 0 or (principais is not None and int(principais) < 0):
        raise ValueError("O placar não pode ser negativo.")
    hoje = _hoje()
    with _lock_placar:
        dados = _carregar_dados()
        entrada = _entrada_placar(dados, hoje, admin_id)
        entrada["smurfs"] = smurfs
        if principais is not None:
            entrada["principais"] = int(principais)
        entrada["corrigido"] = True
        planilha = entrada.get("planilha", {})
        for nome, enviado in list(planilha.items()):
            planilha[nome] = min(int(enviado), smurfs)
        salvar_criptografado(LOCAL_DATA_FILE, dados, APP_DIR)
        local_s, local_p = entrada["smurfs"], entrada["principais"]
    threading.Thread(target=_corrigir_na_nuvem, args=(hoje, admin_id, local_s, local_p), daemon=True).start()
    return local_s, local_p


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

# Página do usuário no painel EMAC: todas as abas (Contas, Hardware, HWID, IPs, Notas) já vêm no HTML, então tudo é
# lido de uma vez, SEM clicar em nada (a aba HWID tem botões "Banir" em cada linha).
JS_EMAC_COMPLETO = r"""() => {
    const limpa = s => (s || '').replace(/\s+/g, ' ').trim();
    const r = { nome: '-', nick: '-', gc_id: 'Não encontrado', steam: '', level: '', tipo_conta: '', ip_atual: '',
                ultimo_login: '', contas: [], pcs: [], hwids: [], ips: [], notas: [] };
    const nameDiv = document.querySelector('.d-flex.flex-wrap.flex-column.align-items-center');
    if (nameDiv) {
        const h5 = nameDiv.querySelector('h5');
        if (h5) r.nick = limpa(h5.textContent) || '-';
        const span = nameDiv.querySelector('span.text-muted');
        if (span) r.nome = limpa(span.textContent) || '-';
    }
    const campos = {};
    for (const div of document.querySelectorAll('.card-body .mb-2')) {
        const rot = div.querySelector('span.text-muted');
        if (!rot) continue;
        const chave = limpa(rot.textContent).replace(/:$/, '').toLowerCase();
        campos[chave] = limpa(div.textContent.replace(rot.textContent, ''));
    }
    if (/^\d+$/.test(campos['conta gc'] || '')) r.gc_id = campos['conta gc'];
    r.steam = campos['steam'] || '';
    r.level = campos['level gc'] || '';
    r.tipo_conta = campos['tipo de conta'] || '';
    r.ip_atual = campos['endereço ip'] || '';
    r.ultimo_login = campos['último login'] || '';
    r.campos = campos;   // rótulo -> valor (o Painel de Smurf usa só uma lista branca; nunca e-mail/IP)
    for (const t of document.querySelectorAll('table')) {
        const cab = Array.from(t.querySelectorAll('thead th, thead td')).map(c => limpa(c.textContent).toLowerCase());
        const linhas = Array.from(t.querySelectorAll('tbody tr'))
            .map(tr => Array.from(tr.querySelectorAll('td')).map(td => limpa(td.textContent)))
            .filter(l => l.length >= 2);
        const i = n => cab.indexOf(n);
        if (cab[0] === 'steam' && i('conta') >= 0) {
            r.contas = linhas.map(l => ({ steam: l[0], conta: l[i('conta')] || '', ultimo: l[i('último acesso')] || '' }));
        } else if (i('cpu') >= 0 && i('nome') >= 0) {
            r.pcs = linhas.map(l => ({ cpu: l[i('cpu')] || '', gpu: l[i('gpu')] || '', ram: l[i('ram')] || '',
                                       windows: l[i('windows')] || '', nome: l[i('nome')] || '', data: l[i('data')] || '' }));
        } else if (i('tipo') >= 0 && i('hwid') >= 0) {
            r.hwids = linhas.map(l => ({ tipo: (l[i('tipo')] || '').toUpperCase(), valor: l[i('hwid')] || '',
                                         primeiro: l[i('data')] || '', ultimo: l[i('última utilização')] || '' }));
        } else if (i('endereço ip') >= 0) {
            r.ips = linhas.map(l => ({ ip: l[0], primeiro: l[i('primeiro acesso')] || '', ultimo: l[i('último acesso')] || '' }));
        } else if (i('nota') >= 0) {
            r.notas = linhas.map(l => ({ nota: l[0], admin: l[i('administrador')] || '', data: l[i('data')] || '' }));
        }
    }
    return r;
}"""

# Linhas da tabela de partidas do período escolhido: só o início (data e hora) e o número do lobby. Só leitura.
JS_PARTIDAS_LINHAS = r"""() => {
    const vistos = new Set(), saida = [];
    for (const tr of document.querySelectorAll('tr')) {
        const td = Array.from(tr.querySelectorAll('td')).map(c => (c.textContent || '').replace(/\s+/g, ' ').trim());
        const m = td.join(' ').match(/\d\d\/\d\d\/\d{4}\s+\d\d:\d\d/);
        const lobby = td.find(t => /^\d{7,12}$/.test(t));
        if (m && lobby && !vistos.has(lobby)) { vistos.add(lobby); saida.push({ data: m[0], lobby: lobby }); }
    }
    return saida;
}"""
JS_VALORES_PERIODO = r"""() => { const s = document.getElementById('period');
    return s ? Array.from(s.options).filter(o => /\d{2}\/\d{4}/.test(o.textContent || '')).map(o => o.value) : []; }"""

# Aba "Partidas (lobby)" do perfil admin: o seletor de período traz "MM/AAAA - N partidas jogadas" de cada mês
JS_PARTIDAS_MES = r"""() => {
    const s = document.getElementById('period');
    return s ? Array.from(s.options).map(o => (o.textContent || '').replace(/\s+/g, ' ').trim())
                   .filter(t => /\d{2}\/\d{4}/.test(t)) : [];
}"""
ABA_PARTIDAS_LOBBY = 'a[href="#historicoPartidasLobby"]'

JS_ADMIN = r"""() => {
    let r = { email: "-", criado_em: "-", horas_cs: "-", steam_id: "Não encontrado", verificado: false,
              assinante_tipo: "Não", banido: false, motivo_ban: "", ban_texto: "", partidas_lista: [], titular_pagamento: "-" };
    let txt = document.body.innerText;

    if (document.querySelector('button#unlinkMeuID') || txt.includes('Conta Verificada')) r.verificado = true;

    // aviso vermelho do topo do perfil: "Player está BANIDO: <motivo> por <admin> em <data> até <data>"
    for (const el of document.querySelectorAll('.alert')) {
        const t = (el.innerText || '').replace(/\s+/g, ' ').trim();
        if (/BANIDO/.test(t)) { r.banido = true; r.ban_texto = t; break; }
    }
    if (!r.banido && /perfil banido/i.test(txt)) r.banido = true;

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

    let mHoras = txt.match(/Horas jogadas na Steam\s*([\d.,]+|Ainda não coletado)/i);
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

JS_VALOR_ESCOLHIDO = "([sel, val]) => { const el = document.querySelector(sel); return !!el && el.value === val; }"

JS_REMOVER_MODAIS = "() => document.querySelectorAll('.modal, .modal-backdrop, .sweet-alert').forEach(el => el.remove())"
# Só as camadas que cobrem os botões (sem o .modal, que pode ser o próprio formulário): usado antes de clicar
JS_REMOVER_SOBREPOSICOES = ("() => document.querySelectorAll('.modal-backdrop, .sweet-alert, .sweet-overlay')"
                            ".forEach(el => el.remove())")

ARGS_BASE_NAVEGADOR = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-background-mode",
    # a janela do modo fantasma fica escondida (janela_fantasma.py): sem isto o Chromium pausa a página escondida
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-features=CalculateNativeWinOcclusion",
]
TERMOS_LOGIN_URL = ("login", "auth", "2fa", "steamcommunity.com")
ESPERA_ESTABILIZAR_INICIAL = 800   # ms depois de abrir a página do alvo (antes: 2500) antes de conferir login/alvo
ESPERA_TITULO_REPORT_MS = 8000     # o formulário do report aparece antes do título com o número
PASSO_TITULO_REPORT_MS = 250
ABERTURAS_DO_REPORT = 2            # sem título depois da espera, reabre a página uma vez antes de desistir
HOST_DO_REPORT = "cx.gamersclub.com.br"     # único lugar de onde a trava "report já resolvido" aceita ler


def _registrar_abas(ctx):
    """Diagnóstico: cada aba nova do navegador do robô vai para o log (só o endereço-base, sem caminho nem parâmetros) e, com
    mais de 4 abas abertas, um aviso. Só observa; não fecha nem muda nada."""
    def nova(pagina):
        try:
            host = urlsplit(str(pagina.url)).hostname or "(em branco)"
            log.info("Aba nova no navegador do robô (%s); abertas agora: %d", host, len(ctx.pages))
            if len(ctx.pages) > 4:
                log.warning("O navegador do robô tem %d abas abertas", len(ctx.pages))
        except Exception:
            pass
    try:
        ctx.on("page", nova)
    except Exception:
        pass


def _args_navegador(invisivel):
    if invisivel:
        from . import janela_fantasma
        janela_fantasma.iniciar(SESSAO_PATH)       # a janela do robô não pode aparecer (nem piscar) fora do login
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


class ReportNaoPendente(Exception):
    """Report já resolvido no site, ou sem como confirmar que está pendente: o motor para tudo, sem mais cliques."""


def _parece_fechamento(erro):
    msg = str(erro).lower()
    return "closed" in msg or "target" in msg


def _pagina_inexistente(texto, titulo):
    return "rushando sem direção" in texto or "404" in titulo or "não encontrada" in titulo


def _url_e_do_alvo(url_atual, alvo):
    """True se a URL tem o ID do alvo inteiro. Um pedaço não vale: o ID 186184 está "dentro" de 1861849 (outro jogador
    ou outro report), e agir nessa página seria agir no alvo errado."""
    caminho = urlsplit(str(url_atual)).path.lower()     # só o caminho: ?ref=186184 e #186184 não provam nada
    return bool(re.search(rf"(?<![0-9a-z]){re.escape(str(alvo).lower())}(?![0-9a-z])", caminho))


def numero_do_report(texto):
    """Número do report que a página de análise mostra no título ("ANALISANDO REPORT ID 186184"), ou None."""
    m = re.search(r"analisando report id\D{0,4}(\d+)", " ".join(str(texto or "").lower().split()))
    return m.group(1) if m else None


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
        "hw": {}, "hw_dates": {}, "voz": None, "banido": False, "motivo_ban": "", "ban_detalhe": "", "ban_data": "", "ban_ate": "", "ban_por": "",
    }


_RE_BAN = re.compile(r"BANIDO:\s*(?P<motivo>.*?)(?:\s+por\s+(?P<por>\S+))?\s+em\s+(?P<data>\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}:\d{2})?)"
                     r"(?:\s+até\s+(?P<ate>\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}:\d{2})?))?", re.I)


def classificar_ban(motivo):
    """Rótulo curto do motivo do banimento: Smurf, Cheat, Toxicidade ou Outro."""
    t = (motivo or "").lower()
    if "smurf" in t or "secundária" in t or "secundaria" in t:
        return "Smurf"
    if any(k in t for k in ("anti-cheat", "anticheat", "cheat", "trapaça", "trapaca", "vac", "hack")):
        return "Cheat"
    if any(k in t for k in ("tóxic", "toxic", "ofensiv", "comportamento")):
        return "Toxicidade"
    return "Outro" if t else ""


def interpretar_ban(texto):
    """Do aviso do perfil admin tira o motivo (rótulo e texto completo), quem baniu e as datas. Sem aviso legível: só 'Banido'."""
    m = _RE_BAN.search(texto or "")
    if not m:
        return {"motivo_ban": "", "ban_detalhe": (texto or "").strip(), "ban_data": "", "ban_ate": "", "ban_por": ""}
    motivo = m.group("motivo").strip()
    return {"motivo_ban": classificar_ban(motivo), "ban_detalhe": motivo, "ban_data": m.group("data") or "",
            "ban_ate": m.group("ate") or "", "ban_por": m.group("por") or ""}


def pares_de_voz(steam, resposta):
    """Pares da API de Smurfs do EMAC (voz parecida) que envolvem `steam`, só com o essencial. NUNCA guarda os links de
    áudio (são URLs assinadas e temporárias). Ordem: do mais parecido (menor score) para o menos."""
    pares = []
    for z in (resposta or {}).get("suspects") or []:
        a, b = str(z.get("steam_1") or ""), str(z.get("steam_2") or "")
        if steam not in (a, b):
            continue
        try:
            score = float(z.get("score"))
        except (TypeError, ValueError):
            score = None
        pares.append({"parceiro": b if a == steam else a, "score": score, "smurf": bool(z.get("is_smurf")),
                      "categorizado": bool(z.get("categorized_at")), "hwid": bool(z.get("hwid_link")),
                      "ip": bool(z.get("ip_link")), "data": str(z.get("created_at") or "")[:10]})
    return sorted(pares, key=lambda p: (p["score"] is None, p["score"] or 0))


def aplicar_emac(jogador, dados):
    """Copia o que foi lido do EMAC para o jogador: nick/nome/GC, `emac` (contas, PCs, HWIDs com datas, IPs, notas) e o
    `hw`/`hw_dates` de sempre (tipo -> valores; valor -> primeira data). Devolve os Steam das outras contas ligadas."""
    vista = _RE_STEAM.search(str(dados.get("steam") or ""))
    if vista and _RE_STEAM.fullmatch(str(jogador.get("steam_id") or "")) and vista.group(1) != jogador["steam_id"]:
        log.warning("EMAC abriu o Steam %s em vez de %s: dados descartados", vista.group(1), jogador["steam_id"])
        return []
    for campo in ("nick", "nome"):
        if dados.get(campo) and dados[campo] != "-":
            jogador[campo] = dados[campo]
    if jogador["gc_id"] == "Não encontrado" and dados.get("gc_id") not in (None, "", "Não encontrado"):
        jogador["gc_id"] = dados["gc_id"]
    hwids = [h for h in dados.get("hwids") or [] if h.get("tipo") and h.get("valor")]
    jogador["emac"] = {
        "level": dados.get("level", ""), "tipo_conta": dados.get("tipo_conta", ""), "ip_atual": dados.get("ip_atual", ""),
        "ultimo_login": dados.get("ultimo_login", ""), "contas": list(dados.get("contas") or []),
        "pcs": list(dados.get("pcs") or []), "hwids": hwids, "ips": list(dados.get("ips") or []),
        "notas": list(dados.get("notas") or []),
    }
    hw, datas = {}, {}
    for h in hwids:
        val = h["valor"].strip().upper()
        lista = hw.setdefault(h["tipo"], [])
        if val not in lista:
            lista.append(val)
        dt = parse_data_hw(h.get("primeiro"))
        if dt and (val not in datas or dt < datas[val]):
            datas[val] = dt
    jogador["hw"] = hw
    jogador["hw_dates"] = {k: v.strftime("%Y-%m-%d %H:%M:%S") for k, v in datas.items()}
    proprio = jogador.get("steam_id")
    return [c["steam"] for c in jogador["emac"]["contas"]
            if _RE_STEAM.fullmatch(c.get("steam") or "") and c["steam"] != proprio]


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


def _clicar_gravando(locator):
    """Clique que grava com a porta ligada: dispara UMA vez só. `_clicar` repete pelo JS quando o clique falha, e um clique
    que falhou depois de disparar gravaria duas vezes. Aqui o ensaio (`trial`, não clica) escolhe o caminho antes."""
    _checar_controle(locator)
    try:
        locator.click(trial=True, timeout=1200)
    except Exception:
        locator.evaluate("node => node.click()")     # coberto/escondido: o clique de verdade nem foi tentado
        return
    # O ensaio já provou que o botão está livre. 1200 ms e a espera por navegação davam TimeoutError DEPOIS de o clique sair
    # (alerta que foi e a tela dizia "não sei"): tempo maior e sem esperar a página; quem confirma é o site, em quem chama.
    locator.click(timeout=5000, no_wait_after=True)


def _site_confirmou(pagina, espera_ms=10000):
    """True se o aviso de envio (`.enviar-success-content`) aparece na página no prazo. Nunca levanta."""
    try:
        pagina.locator(".enviar-success-content").wait_for(state="visible", timeout=espera_ms)
        return True
    except Exception:
        return False


def _id_do_perfil_aberto(pagina):
    """ID do jogador que a URL ABERTA AGORA mostra (perfil público ou admin da GC), ou None."""
    try:
        url = urlsplit(str(pagina.url))
    except Exception:
        return None
    if url.hostname not in (urlsplit(GC_BASE).hostname, urlsplit(GC_LINK_PUBLICO).hostname):
        return None
    m = re.fullmatch(r"/(?:player|admins/membros/view)/([0-9]+)/?", url.path)
    if m:
        return m.group(1)
    return _id_do_perfil_personalizado(pagina, url.path)


def _id_do_perfil_personalizado(pagina, caminho):
    """Perfil com endereço personalizado (/player/apelido): o ID é o "CS GCID" que a própria página mostra. Só vale com
    exatamente um na página; qualquer dúvida é None (e aí nada é enviado)."""
    if not re.fullmatch(r"/player/[^/]+/?", caminho):
        return None
    try:
        textos = pagina.locator(".gc-profile-user-id").all_inner_texts()
    except Exception:
        return None
    if len(textos) != 1:
        return None
    m = re.fullmatch(r"\s*(?:CS\s+)?GCID:\s*([0-9]+)\s*", str(textos[0]), re.IGNORECASE)
    return m.group(1) if m else None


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


def _credenciais_drive(interativo=True):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    salvo = carregar_criptografado(DRIVE_TOKEN_PATH, APP_DIR, {})
    creds = Credentials.from_authorized_user_info(salvo, [DRIVE_SCOPE]) if salvo else None
    if creds and creds.valid:
        return creds
    if creds and creds.refresh_token:
        creds.refresh(Request())
    elif not interativo:
        raise RuntimeError("Drive das provas não conectado neste computador")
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


def _enviar_drive(caminho, interativo=True):
    """Envia o print à pasta do Drive e devolve o link público (qualquer pessoa com o link vê). Sem `interativo`, nunca
    abre a tela de login do Google: um robô rodando sozinho ficaria preso nela."""
    import requests

    creds = _credenciais_drive(interativo)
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


class ErroCaptura(RuntimeError):
    """O print da prova não saiu completo e legível. A mensagem NÃO é enviada quando isto acontece."""


# Mostra a mensagem inteira no print: o campo de texto do pop-up tem altura fixa (~200 px) e rola por dentro,
# então a foto só pegava o começo do texto.
JS_EXPANDIR_MENSAGEM = r"""() => {
    const t = document.querySelector('#enviarMensagem textarea[name=message]');
    if (!t) return 0;
    for (const [k, v] of [['overflow', 'hidden'], ['resize', 'none'], ['max-height', 'none'], ['height', 'auto']])
        t.style.setProperty(k, v, 'important');
    t.style.setProperty('height', (t.scrollHeight + 4) + 'px', 'important');
    t.scrollTop = 0;
    return t.scrollHeight;
}"""

PRINT_TAMANHO_MIN_BYTES = 15_000
PRINT_JANELA = (1280, 1000)     # viewport maior que o pop-up (~650 px) para ele caber inteiro, mesmo no modo fantasma


def nome_arquivo_print(alvo, agora=None):
    """Nome do arquivo do print (também é o nome no Drive): <GCID>_<AAAAMMDD>_<HHMMSS>.png"""
    return f"{alvo}_{(agora or datetime.now()):%Y%m%d_%H%M%S}.png"


def _normalizar_quebras(texto):
    return (texto or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _dimensoes_png(caminho):
    with open(caminho, "rb") as f:
        cab = f.read(24)
    if cab[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(cab[16:20], "big"), int.from_bytes(cab[20:24], "big")


def _caixa_estavel(pagina, seletor, tentativas=30, intervalo=100):
    """Espera o pop-up parar de se mover (a animação de entrada) e devolve a caixa final."""
    anterior, estavel = None, 0
    for _ in range(tentativas):
        caixa = pagina.locator(seletor).first.bounding_box()
        atual = None if not caixa else tuple(round(caixa[k]) for k in ("x", "y", "width", "height"))
        estavel = estavel + 1 if (atual and atual == anterior) else 0
        if estavel >= 3:
            return caixa
        anterior = atual
        pagina.wait_for_timeout(intervalo)
    raise ErroCaptura("o pop-up de mensagem não estabilizou na tela")


def _dimensionar_janela(pagina, fora_da_tela):
    """Garante uma janela grande o bastante para o pop-up caber (no modo fantasma continua fora da tela)."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        info = sessao.send("Browser.getWindowForTarget")
        esquerda = -32000 if fora_da_tela else 100
        sessao.send("Browser.setWindowBounds", {"windowId": info["windowId"], "bounds": {
            "left": esquerda, "top": esquerda if fora_da_tela else 100,
            "width": PRINT_JANELA[0], "height": PRINT_JANELA[1], "windowState": "normal"}})
    except Exception:
        log.exception("Não consegui dimensionar a janela do navegador para o print")


def preparar_e_capturar_modal(pagina, caminho, texto_esperado, assunto_esperado=None, fora_da_tela=False):
    """Print do pop-up de mensagem, completo e legível. Levanta ErroCaptura se algo não estiver certo.

    Confere que o pop-up está visível e com o assunto/texto certos, espera a animação terminar, mostra o texto inteiro,
    esconde o que vaza por cima e valida o arquivo (existe, não é minúsculo, tem o tamanho do pop-up).
    """
    seletor = ".panel-info-modal-account"
    _dimensionar_janela(pagina, fora_da_tela)
    try:
        pagina.evaluate("window.scrollTo(0, 0)")
        pagina.locator(seletor).first.wait_for(state="visible", timeout=5000)
    except Exception as e:
        raise ErroCaptura("o pop-up de mensagem não está visível") from e
    _caixa_estavel(pagina, seletor)
    valor = pagina.evaluate("() => { const t = document.querySelector('#enviarMensagem textarea[name=message]');"
                            " const a = document.querySelector('#enviarMensagem input[name=subject]');"
                            " return [t ? t.value : null, a ? a.value : null]; }")
    if valor[0] is None or _normalizar_quebras(valor[0]) != _normalizar_quebras(texto_esperado):
        raise ErroCaptura("o texto do alerta no pop-up não é o esperado")
    if assunto_esperado is not None and (valor[1] or "").strip() != assunto_esperado.strip():
        raise ErroCaptura("o assunto do alerta no pop-up não é o esperado")
    if caminho is None:      # alerta sem observação: confere o que vai ser enviado, sem tirar print
        return
    pagina.evaluate(JS_EXPANDIR_MENSAGEM)
    pagina.evaluate(JS_ESCONDER_SOBREPOSICOES)
    caixa = _caixa_estavel(pagina, seletor)
    if caixa["width"] < 200 or caixa["height"] < 200:
        raise ErroCaptura("o pop-up de mensagem ficou pequeno demais para o print")
    try:
        pagina.locator(seletor).first.screenshot(path=caminho, animations="disabled", timeout=15000)
    except Exception as e:
        raise ErroCaptura(f"a captura falhou ({type(e).__name__})") from e
    if not os.path.exists(caminho) or os.path.getsize(caminho) < PRINT_TAMANHO_MIN_BYTES:
        raise ErroCaptura("o print saiu vazio ou pequeno demais")
    dim = _dimensoes_png(caminho)
    if not dim or dim[0] < caixa["width"] * 0.9 or dim[1] < caixa["height"] * 0.9:
        raise ErroCaptura("o print saiu cortado")


def _mostrar_janela_sync(pagina):
    """Traz a janela do navegador para a tela, para o print (funciona também no modo fantasma)."""
    from . import janela_fantasma
    janela_fantasma.liberar()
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
    from . import janela_fantasma
    janela_fantasma.prender()
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        info = sessao.send("Browser.getWindowForTarget")
        sessao.send("Browser.setWindowBounds", {
            "windowId": info["windowId"],
            "bounds": {"left": -32000, "top": -32000, "width": 1280, "height": 850, "windowState": "normal"},
        })
    except Exception:
        log.exception("Não consegui esconder a janela do navegador")


def _fora_do_login(pagina):
    """True só numa página da Gamers Club que não pede login. Steam, Google e a verificação em duas etapas contam como
    "ainda entrando". Erro de leitura sobe."""
    texto, titulo, url = _estado_sync(pagina)
    host = (urlsplit(str(url)).hostname or "").lower()
    da_gc = host == "gamersclub.com.br" or host.endswith(".gamersclub.com.br")
    return da_gc and not _precisa_login(titulo, url, texto)


def esperar_login_na_janela(pagina, url, dormir=None, **espera):
    """Com a página já em `url` pedindo login: traz a janela para a frente, espera o staff entrar (o robô só observa),
    esconde a janela e volta a `url`. `LoginNaoFeito` no prazo; janela fechada = `NavegadorFechado`."""
    from toxigarga_core.seguranca.login import LoginNaoFeito, esperar_login
    falhas = []

    def logado():
        try:
            return _fora_do_login(pagina)
        except Exception as e:
            if _parece_fechamento(e):
                falhas.append(e)
                return True
            raise

    _mostrar_janela_sync(pagina)
    try:
        esperar_login(logado, dormir=dormir or (lambda s: pagina.wait_for_timeout(int(s * 1000))), **espera)
    finally:
        _ocultar_janela_sync(pagina)
    if falhas:
        raise NavegadorFechado() from falhas[0]
    pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
    if _pagina_em_login(pagina):
        raise LoginNaoFeito("A página ainda pede login.")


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


JS_LISTAR_PUNICOES = """() => {
  const tabela = [...document.querySelectorAll('table')].find(t => t.offsetParent !== null &&
      /POR/i.test((t.querySelector('thead')||{}).innerText||'') && /MOTIVO/i.test((t.querySelector('thead')||{}).innerText||''));
  if (!tabela) return null;
  return [...tabela.querySelectorAll('tbody > tr')].map(tr => [...tr.children].map(td => (td.innerText||'').trim()))
      .filter(c => /^\\d+$/.test(c[0]||'')).map(c => [c[0], c[5]||'']);
}"""

# os campos que o site exige: com um deles vazio, o botão "Enviar" não faz NADA e não avisa (membros.js do admin)
JS_CAMPOS_VAZIOS = """() => [...document.querySelectorAll('#historicoPunicoes .required')]
    .filter(e => !e.value || e.value.length < 1).map(e => e.id || e.name)"""


def _listar_punicoes(pagina):
    """{ID da punição: nível} da lista do membro; None se a lista não está legível."""
    try:
        linhas = pagina.evaluate(JS_LISTAR_PUNICOES)
        return {str(i): str(n) for i, n in linhas} if isinstance(linhas, list) else None
    except Exception:
        return None


def _enviar_cartao(pagina, botao):
    """Clica UMA vez em Enviar e espera o site responder: o envio é em segundo plano (ajax), e parar a página antes
    da resposta cancela a gravação."""
    esperar = getattr(pagina, "expect_response", None)
    if esperar is None:
        _clicar_gravando(botao)
        pagina.wait_for_timeout(2000)
        return
    clicou = False
    try:
        with esperar(lambda r: "/admin/punishment/store" in r.url, timeout=20000) as resposta:
            _clicar_gravando(botao)
            clicou = True
        log.info("Resposta do site ao cartão: %s", resposta.value.status)
    except Exception:
        if not clicou:
            raise
        log.warning("O site não respondeu ao envio do cartão")
    pagina.wait_for_timeout(1000)


JS_AVISOS_DA_PAGINA = """() => {
  const vis = e => e.offsetParent !== null || getComputedStyle(e).position === 'fixed';
  const avisos = [...document.querySelectorAll('.alert, .toast, .swal2-popup, .noty_body, .invalid-feedback, .text-danger, .error, [role=alert]')]
      .filter(vis).map(e => (e.innerText || '').trim()).filter(Boolean);
  const invalidos = [...document.querySelectorAll('form :invalid')].map(e => e.id || e.name || e.tagName);
  return {avisos: avisos.slice(0, 3), invalidos: invalidos.slice(0, 5), url: location.pathname};
}"""


def _diagnosticar_envio(pagina):
    """Só para o log: o que a página mostra logo depois do clique em Salvar (aviso do site, campo inválido). Sem IDs."""
    try:
        d = pagina.evaluate(JS_AVISOS_DA_PAGINA) or {}
        texto = re.sub(r"\d{5,}", "#", json.dumps({"avisos": d.get("avisos"), "invalidos": d.get("invalidos")}, ensure_ascii=False))
        log.info("Depois do Salvar do cartão: %s", texto[:400])
    except Exception:
        pass


def _preparar_submit(pagina):
    btn = pagina.locator("button.addPunishment").first
    try:
        pagina.evaluate(JS_REMOVER_SOBREPOSICOES)
        btn.scroll_into_view_if_needed()
        pagina.wait_for_timeout(150)
    except Exception:
        pass
    return btn


def _submeter_punicao(pagina):
    btn = _preparar_submit(pagina)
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


async def _esperar_conteudo(pagina, minimo=300, limite_ms=3000, passo_ms=250):
    """Espera a página ter texto de verdade (até `limite_ms`) em vez de uma pausa fixa: páginas rápidas liberam em
    ~0,3 s. Tela de login/404 tem pouco texto: espera o limite inteiro, como antes."""
    gasto = 0
    while gasto < limite_ms:
        try:
            if len(await pagina.inner_text("body", timeout=800)) >= minimo:
                return
        except Exception:
            pass
        await pagina.wait_for_timeout(passo_ms)
        gasto += passo_ms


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
        # Regra: com 2 ou mais IDs informados, só eles são lidos (o limite de contas e as contas ligadas não entram);
        # o limite só vale quando há um único ID, para achar as contas ligadas a ele.
        self.so_informados = len(self.ids) >= 2
        if self.so_informados:
            self.limite = 0
        self.invisivel = invisivel
        self.timeout_base = 4000 if (os.cpu_count() or 2) >= 8 else 8000
        self._liberado = None  # asyncio.Event: fica limpo enquanto há um login pendente
        self._vistos, self._emitidos = set(), set()   # IDs de contas já lidas / contas já mostradas (sem repetir)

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
        from . import janela_fantasma
        janela_fantasma.liberar()
        if not await self._definir_janela(pagina, 100, 100, 1280, 850):
            self.fila.put(("toast", "Não consegui mostrar a janela do navegador. Procure o Edge aberto e faça o login.", "warning"))
        try:
            await pagina.bring_to_front()
            await pagina.evaluate("window.focus()")
        except Exception:
            pass

    async def _ocultar_janela(self, pagina):
        if self.invisivel:
            from . import janela_fantasma
            janela_fantasma.prender()
            await self._definir_janela(pagina, -32000, -32000, 1280, 850)

    # --- navegação e login ---

    async def _aguardar_login(self, pagina, url_destino):
        """Pausa toda a varredura até a conta estar logada. Nenhuma aba segue enquanto isso."""
        self._liberado.clear()
        from toxigarga_core.seguranca.login import em_espera
        aviso_na_tela = em_espera()
        aviso_na_tela.__enter__()
        try:
            await self._trazer_janela(pagina)
            self.fila.put(("progresso_extra", "⚠️ Aguardando o seu login..."))
            self.fila.put(("toast", "Ação necessária: finalize o login na janela do navegador.", "warning"))
            self.fila.put(("pedir_login",))

            self.evento_login.clear()
            from toxigarga_core.seguranca.login import ESPERA_LOGIN_S      # F3: o login é do staff, e a espera tem limite
            fim_espera = time.monotonic() + ESPERA_LOGIN_S
            while True:
                await pagina.wait_for_timeout(2000)
                if pagina.is_closed():
                    raise NavegadorFechado()
                if time.monotonic() >= fim_espera:
                    raise RuntimeError("O login não foi feito em 10 minutos. A leitura foi cancelada.")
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
            aviso_na_tela.__exit__(None, None, None)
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
            await _esperar_conteudo(pagina)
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

    async def _consultar_emaclab(self, pagina, jogador, worker_id, lock_login, enfileirar):
        steam = jogador["steam_id"]
        self.fila.put(("progresso_extra", f"[Aba {worker_id}] EMACLAB: Steam {steam}..."))
        if not await self._navegar_seguro(pagina, f"{EMAC_BASE}/user/{steam}", lock_login):
            return
        try:
            try:   # as tabelas das abas chegam junto com a página; espera elas existirem (sem clicar em nada)
                await pagina.wait_for_function("document.querySelectorAll('table thead').length >= 3",
                                               timeout=self.timeout_base * 2)
            except Exception:
                pass
            ligadas = aplicar_emac(jogador, await pagina.evaluate(JS_EMAC_COMPLETO))
            if self.busca_profunda:
                for lid in ligadas:
                    enfileirar(lid)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.exception("Erro no EMACLAB (steam %s)", steam)

    async def _consultar_voz(self, pagina, jogador, worker_id, lock_login):
        """Página "Smurfs" do EMAC: usa a própria busca por Steam (só consulta) e guarda os pares de voz parecida em
        `jogador["voz"]` ([] = nada detectado; None = não deu para ler). Não toca em áudio nem em categorização."""
        steam = jogador["steam_id"]
        self.fila.put(("progresso_extra", f"[Aba {worker_id}] EMACLAB: voz de {steam}..."))
        try:
            if "/panel/smurfs" not in pagina.url:
                if not await self._navegar_seguro(pagina, f"{EMAC_BASE}/smurfs", lock_login):
                    jogador["voz"] = None
                    return
            await pagina.wait_for_selector("select.custom-select", timeout=self.timeout_base * 2)
            selects = pagina.locator("select.custom-select")
            for i in range(await selects.count()):
                await selects.nth(i).select_option(label="Todos")
            await pagina.locator("input.form-control:not(.navbar-text)").first.fill(steam)
            async with pagina.expect_response(lambda r: "api/smurfs" in r.url and f"steam64={steam}" in r.url,
                                              timeout=20000) as info:
                await pagina.get_by_role("button", name="Pesquisar").click()
            resposta = await (await info.value).json()
            jogador["voz"] = pares_de_voz(steam, resposta)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.warning("Voz do EMAC indisponível (steam %s): %s", steam, e)
            jogador["voz"] = None

    async def _consultar_admin_gc(self, pagina, jogador, worker_id, lock_login):
        gc = jogador["gc_id"]
        self.fila.put(("progresso_extra", f"[Aba {worker_id}] ADMIN GC: ID {gc}..."))
        if not await self._navegar_seguro(pagina, f"{GC_BASE}/admins/membros/view/{gc}", lock_login):
            return
        try:
            await pagina.wait_for_function("document.body && /Horas jogadas na Steam|Membro desde|Conta criada/i.test(document.body.innerText)",
                                           timeout=6000)
            d = await pagina.evaluate(JS_ADMIN)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.exception("Erro no painel admin (GC %s)", gc)
            return

        if (_RE_STEAM.fullmatch(str(d.get("steam_id") or "")) and _RE_STEAM.fullmatch(jogador["steam_id"])
                and d["steam_id"] != jogador["steam_id"]):
            log.warning("Painel admin da GC %s mostra o Steam %s, não %s: dados descartados", gc, d["steam_id"], jogador["steam_id"])
            return

        for campo in ("email", "criado_em", "horas_cs", "titular_pagamento"):
            if d[campo] != "-":
                jogador[campo] = d[campo]
        if jogador["steam_id"] == "Não encontrado" and d["steam_id"] != "Não encontrado":
            jogador["steam_id"] = d["steam_id"]
        for campo in ("banido", "verificado", "assinante_tipo"):
            jogador[campo] = d[campo]
        jogador.update(interpretar_ban(d.get("ban_texto", "")) if d["banido"] else {"motivo_ban": "", "ban_detalhe": ""})

        partidas = await self._partidas_por_mes(pagina) or d["partidas_lista"]
        jogador["partidas_lista"] = partidas
        jogador["partidas_horarios"] = await self._horarios_das_partidas(pagina) if partidas else []
        jogador["partidas_formatadas"] = "\n".join(partidas[:4]) if partidas else "Nenhuma partida recente"

    async def _partidas_por_mes(self, pagina):
        """Abre só a aba "Partidas (lobby)" (link-âncora da própria página, sem ação nenhuma) e lê as partidas de cada mês."""
        try:
            aba = pagina.locator(ABA_PARTIDAS_LOBBY).first
            checar_partes([await aba.inner_text(timeout=2000)])
            await aba.click(timeout=3000)
            await pagina.wait_for_function("document.querySelectorAll('#period option').length > 0", timeout=self.timeout_base * 2)
            return await pagina.evaluate(JS_PARTIDAS_MES)
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.info("Partidas por mês indisponíveis: %s", e)
            return []

    async def _horarios_das_partidas(self, pagina, meses=3):
        """Início de cada partida dos últimos `meses` meses (aba já aberta por `_partidas_por_mes`): escolhe o período no seletor
        e lê a tabela. SÓ LEITURA e à prova de falha: qualquer problema devolve o que já leu (ou vazio), sem derrubar a varredura."""
        achadas = []
        try:
            for valor in (await pagina.evaluate(JS_VALORES_PERIODO))[:meses]:
                await pagina.select_option("#period", value=valor, timeout=3000)
                linhas = []
                for _ in range(6):                      # a tabela recarrega: espera até 6 x 0,7 s por linhas novas
                    await pagina.wait_for_timeout(700)
                    linhas = await pagina.evaluate(JS_PARTIDAS_LINHAS)
                    if linhas:
                        break
                achadas += [x for x in linhas if isinstance(x, dict)]
        except Exception as e:
            if _parece_fechamento(e):
                raise
            log.info("Horários das partidas indisponíveis: %s", type(e).__name__)
        vistos, saida = set(), []
        for x in achadas:
            if x.get("lobby") not in vistos:
                vistos.add(x.get("lobby"))
                saida.append({"data": str(x.get("data", "")), "lobby": str(x.get("lobby", ""))})
        return saida

    def _enfileirar(self, fila, processados, lid):
        if self.so_informados or lid in processados or lid in self._vistos:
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

        def marcar():
            # a mesma conta chega pelo ID da GC e pelo Steam (vínculos): os dois IDs dela já contam como vistos
            self._vistos.update(i for i in (jogador["steam_id"], jogador["gc_id"]) if i != "Não encontrado")

        marcar()
        emaclab_feito = False
        if jogador["steam_id"] != "Não encontrado":
            await self._consultar_emaclab(pagina, jogador, worker_id, lock_login, enfileirar)
            emaclab_feito = True
            marcar()
        if jogador["gc_id"] != "Não encontrado":
            await self._consultar_admin_gc(pagina, jogador, worker_id, lock_login)
            marcar()
        # ID da GC: o painel admin é quem revela a Steam; só então dá para ler o EMACLAB (hardware e vínculos)
        if not emaclab_feito and jogador["steam_id"] != "Não encontrado":
            await self._consultar_emaclab(pagina, jogador, worker_id, lock_login, enfileirar)
            marcar()

        if jogador["steam_id"] != "Não encontrado":
            await self._consultar_voz(pagina, jogador, worker_id, lock_login)

        # Descarta resultados vazios (sem nick, sem GC e sem hardware) e a mesma conta já mostrada por outra aba
        chave = jogador["steam_id"] if jogador["steam_id"] != "Não encontrado" else jogador["gc_id"]
        if jogador["nick"] != "-" or jogador["gc_id"] != "Não encontrado" or jogador["hw"]:
            if chave not in self._emitidos:
                self._emitidos.add(chave)
                self.fila.put(("resultado", jogador))

    async def _varrer(self, contexto):
        lock_login = asyncio.Lock()
        fila = asyncio.Queue()
        processados = set()
        em_andamento = {"n": 0}
        self._liberado = asyncio.Event()
        self._liberado.set()
        self._vistos, self._emitidos = set(), set()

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
                    if lid in processados or lid in self._vistos:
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
# silencioso: só avisa na tela; não entra em placar nem no histórico da equipe (o histórico é das punições)
INFO_RESULTADO = {"registro": "Resultado do report", "status": "Salvo", "conta": None, "historico": False,
                  "acao": "resultado", "silencioso": True}


def _sem_acento(texto):
    import unicodedata
    base = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in base if not unicodedata.combining(c)).strip().lower()


def escolher_opcao_resultado(opcoes, desejada):
    """Opção do dropdown "Resultado da análise" que corresponde ao resultado desejado (sem acento nem caixa).
    Exata primeiro; senão a única opção que começa com o texto. None se não houver (nunca chuta outra)."""
    alvo = _sem_acento(desejada)
    if not alvo:
        return None
    normais = [(o, _sem_acento(o)) for o in opcoes]
    exatas = [o for o, n in normais if n == alvo]
    if exatas:
        return exatas[0]
    prefixo = [o for o, n in normais if n.startswith(alvo)]
    return prefixo[0] if len(prefixo) == 1 else None


class PortaParou(Exception):
    """A porta de gravação recusou ou falhou: o motor para, sem mais cliques e sem repetir."""


# as contas de um Smurf (ou de uma inversão) são uma ação só: pela porta, o primeiro passo que não conclui encerra o plano
MODOS_LIGADOS = (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_INVERSAO)
MODOS_COM_PORTA = (MODO_TOXICIDADE, MODO_ALERTA, MODO_RESULTADO, MODO_COMPARTILHAMENTO, *MODOS_LIGADOS)   # PORTA_8C.md


class GargaEnforcer(threading.Thread):
    def __init__(self, modo, main_id, smurfs_ids, obs_principal, obs_smurfs, admin_id,
                 nivel_punicao, main_inativa, fila_eventos, evento_login, invisivel,
                 nivel_por_alvo=None, toxicidade=None, prova="", punir_principal=True, contexto=None,
                 resultado_final=None, porta=None, report_url="", sem_report=False, ao_terminar=None, motivo_ban=""):
        if motivo_ban and motivo_ban not in dict(MOTIVOS_BAN):     # valor fora da lista: nada começa
            raise ValueError("Motivo de banimento desconhecido")
        if porta is not None and modo not in MODOS_COM_PORTA:     # modo desconhecido: nenhum clique sem a porta
            raise ValueError(f"O modo «{modo}» não grava pela porta")
        super().__init__(daemon=True)
        self.porta = porta
        self.motivo_ban = motivo_ban         # escolhido pelo staff; vazio = o padrão de cada modo (Garga antigo)
        self.ao_terminar = ao_terminar       # chamado uma vez quando `run` acaba, de qualquer jeito (trava do registro)
        self._concluidos = set()
        self.sem_report = sem_report is True      # punição manual do app: pela porta, mas sem report para conferir
        configurar_logs()
        # Passo extra no fim do plano, na mesma abertura do navegador: {report_id, url, resultado, comentario}
        self.resultado_final = dict(resultado_final) if resultado_final else None
        self._falhas = 0
        self.modo = modo
        self.main_id = main_id
        self.smurfs_ids = list(dict.fromkeys(smurfs_ids))   # o mesmo ID duas vezes não pune duas vezes
        self._feitas = {}             # (alvo, registro) -> índices das ações já feitas (um passo refeito após o relogin não repete)
        self._mensagens_enviadas = {}   # alvo -> caminho do print do alerta que JÁ foi enviado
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

        self._exibir = {}   # ID da GC -> ID como o staff digitou (Steam64 da URL do painel), para a tela reconhecer o alvo
        self.stats = {"smurfs": 0, "principais": 0}
        self.smurfs_executadas = []
        self._ctx = None
        self._pagina_atual = None
        self.report_url = str(report_url or "").strip()     # URL do report, para as etapas que não gravam o Resultado
        self._tocados = set()      # alvos em que um clique que grava já foi tentado

    # --- ciclo principal ---

    def _avisar_fim(self):
        if self.ao_terminar is not None:
            try:
                self.ao_terminar(self)
            except Exception:
                log.exception("Falha ao fechar o registro desta punição")

    def run(self):
        from playwright.sync_api import sync_playwright

        if not _tentar_reservar_navegador(self.fila):
            self._avisar_fim()
            return
        try:
            tem_steam = bool(self._ids_steam())
            plano = None if tem_steam else self._montar_plano() + self._passo_resultado_final()
            with sync_playwright() as p:
                self._ctx = self._abrir(p, headless=False, args=_args_navegador(self.invisivel))
                try:
                    if tem_steam:   # URL do painel (Steam64): descobre a conta da GC antes de montar o plano
                        self._resolver_ids_steam(p)
                        plano = self._montar_plano() + self._passo_resultado_final()
                    self._executar_plano(p, plano)
                finally:
                    _fechar(self._ctx)

            principal = self._exibir.get(self.main_id, self.main_id) if self.modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_INVERSAO) else "Vários"
            self.fila.put(("fim_ban", self.stats["smurfs"], self.stats["principais"], principal, self.smurfs_executadas))
        except NavegadorFechado:
            self.fila.put(("erro", "Operação abortada: navegador fechado."))
        except PortaParou as e:     # antes do genérico: nunca vira só "navegador fechado", pode ter gravado
            log.error("%s", e)
            self.fila.put(("erro", str(e)))
        except ReportNaoPendente as e:     # antes do genérico: a mensagem é a que o staff lê
            log.warning("Gravação parada: %s", e)
            self.fila.put(("erro", str(e)))
        except Exception as e:
            if _parece_fechamento(e):
                self.fila.put(("erro", "Operação abortada: navegador fechado."))
            else:
                log.exception("Falha no enforcement")
                self.fila.put(("erro", str(e)))
        finally:
            _liberar_navegador()
            self._avisar_fim()

    def concluidos_exibidos(self):
        return {self._exibir.get(a, a) for a in self._concluidos}

    def _alvo(self, id_, estado, detalhe=""):
        if estado == "concluido":
            self._concluidos.add(id_)
        self.fila.put(("alvo", self._exibir.get(id_, id_), estado, detalhe))

    def _ids_steam(self):
        """Steam64 entre os IDs da operação (principal, alvos e reportante), sem repetir."""
        ids = [self.main_id, *self.smurfs_ids, *self.nivel_por_alvo, self.toxicidade.get("reportante_id")]
        return list(dict.fromkeys(i for i in ids if i and eh_id_steam(i)))

    def _resolver_ids_steam(self, p):
        """O staff pode colar a URL do painel (ac.gcsys.ws/panel/user/<Steam64>) em vez da URL da GC. A punição é na
        página do membro da GC, então cada Steam64 é traduzido para o ID da GC lendo o EMAC (só leitura). Se alguma
        conta não for achada, nada é aplicado."""
        mapa = {}
        for steam in self._ids_steam():
            self.fila.put(("progresso_ban", f"Procurando a conta da GC do Steam {steam}...", 0, 1))
            pagina = self._pagina()
            while True:
                try:
                    self._ir_para(pagina, f"{EMAC_BASE}/user/{steam}")
                    break
                except SessaoExpirada as e:
                    self._ctx = self._relogin(p, self._ctx, e.args[0] if e.args else GC_BASE)
                    pagina = self._pagina()
            try:
                pagina.wait_for_function("document.querySelectorAll('.card-body .mb-2 span.text-muted').length > 0", timeout=8000)
            except Exception:
                pass
            dados = pagina.evaluate(JS_EMAC_COMPLETO) or {}
            vista = _RE_STEAM.search(str(dados.get("steam") or ""))
            if not vista or vista.group(1) != steam:    # falha fechada: sem o Steam da página igual ao pedido, nada é aplicado
                raise RuntimeError(f"O painel não confirmou o Steam {steam} (mostrou {vista.group(1) if vista else 'nenhum'}). "
                                   "Nada foi aplicado.")
            gc = str(dados.get("gc_id") or "")
            if not gc.isdigit():
                raise RuntimeError(f"Não achei a conta da GC do Steam {steam} no painel. Nada foi aplicado.")
            mapa[steam] = gc
        if not mapa:
            return
        troca = lambda i: mapa.get(i, i)
        principal, smurfs = troca(self.main_id), [troca(i) for i in self.smurfs_ids]
        # Steam64 e ID da GC digitados podem ser a MESMA conta: não vira dois alvos nem principal que também é smurf
        if len(set(smurfs)) != len(smurfs) or (principal and principal in smurfs):
            raise RuntimeError("Duas contas informadas são a mesma conta da GC. Nada foi aplicado.")
        self._exibir = {gc: steam for steam, gc in mapa.items()}
        self.main_id = principal
        self.smurfs_ids = smurfs
        self.nivel_por_alvo = {troca(k): v for k, v in self.nivel_por_alvo.items()}
        if self.toxicidade.get("reportante_id"):
            self.toxicidade["reportante_id"] = troca(self.toxicidade["reportante_id"])

    def _passo_resultado_final(self):
        """O resultado do report entra como o último passo do plano (mesmo navegador, sem reabrir)."""
        if not self.resultado_final:
            return []
        r = self.resultado_final
        acao = {"tipo": "resultado_report", "url": r["url"], "resultado": r["resultado"], "comentario": r["comentario"],
                **({"notificar": True} if r.get("notificar") else {})}
        return [(str(r["report_id"]), [acao], INFO_RESULTADO)]

    def _executar_plano(self, p, plano):
        total = len(plano)
        for atual, (alvo, acoes, info) in enumerate(plano, start=1):
            if info is INFO_RESULTADO and self._falhas:
                # nunca grava "Banido/Cartão N" num report em que alguma punição falhou: o staff confere e conclui à mão
                log.warning("Resultado do report %s NÃO gravado: %d passo(s) falharam antes", alvo, self._falhas)
                self._alvo(alvo, "ignorado", "não gravado: houve falha antes")
                continue
            estado = self._com_sessao(
                p,
                lambda a=alvo, c=acoes, i=info, n=atual, t=total: self._executar_alvo(a, c, i, n, t),
                alvo,
            )
            if self.porta is not None and self.modo in MODOS_LIGADOS and estado != "concluido":
                log.warning("Plano encerrado: um passo não concluiu e as contas desta ação são ligadas")
                return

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
                if estado == "falhou":
                    self._falhas += 1
                    log.warning("Passo falhou em %s: %s", alvo, detalhe)
                self._alvo(alvo, estado, detalhe)
                return estado
            except SessaoExpirada as e:
                self._ctx = self._relogin(p, self._ctx, e.args[0] if e.args else GC_BASE)

    # --- planejamento: transforma a escolha da tela em ações ---

    def _nivel(self, alvo):
        return self.nivel_por_alvo.get(alvo) or self.nivel_punicao.split(" ")[0]

    def _com_prova(self, nota):
        return f"{self.prova} - {nota}" if self.prova else nota

    def _ban(self, motivo, nota):
        return {"tipo": "ban", "motivo": self.motivo_ban or motivo, "nota": self._com_prova(nota)}

    def _punicao(self, alvo, motivo_id, nota, reporters, partida="", principal=False):
        nivel, reputacao = self._nivel(alvo), "-15"
        if principal and self.main_inativa:
            nivel, reputacao = "1", "0"
        return {
            "tipo": "punicao", "reason": motivo_id, "nivel": nivel, "reputacao": reputacao,
            # os dois são obrigatórios no site: vazios, o botão "Enviar" não faz nada
            "nota": self._com_prova(nota) or "Sem observação", "reporters": reporters or self.admin_id, "partida": partida,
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

    def _nota_toxicidade(self, cartao=False):
        """Observação interna da punição: "<descrição>" e, se houver, " - <partida> _ <reportante>". A Análise não manda
        partida nem reportante aqui (eles já vão nos campos próprios do formulário), então a nota fica só com a descrição."""
        t = self.toxicidade
        lista_no_campo = cartao and (t.get("reportantes") or t.get("sem_reportante_na_nota"))        # no cartão a lista já vai no campo do site
        partes = [x for x in (t.get("partida_txt"), None if lista_no_campo else t.get("reportante_txt")) if x]
        return f"{t['descricao']} - {' _ '.join(partes)}" if partes else t["descricao"]

    def _nota_ban(self):
        """Observação interna do BAN vinda da Análise: "<descrição> - <URL da partida> - <URL do perfil do reportante>"
        (a prova entra na frente, em `_com_prova`). Sem essas URLs na config (Garga manual) vale a nota de toxicidade."""
        t = self.toxicidade
        if "partida_url" not in t and "reportante_url" not in t:
            return self._nota_toxicidade()
        return " - ".join(x for x in (t["descricao"], t.get("partida_url"), t.get("reportante_url")) if x)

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

        if self.modo == MODO_RESULTADO:
            return self._plano_resultado()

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
                plano.append((alvo, [self._ban(MOTIVO_TOXICIDADE_BAN, self._nota_ban())], INFO_TOX_BAN))
            else:
                acao = self._punicao(alvo, t["motivo_id"], self._nota_toxicidade(cartao=True),
                                     t.get("reportantes") or t["reportante_id"] or self.admin_id, partida=t["partida_id"])
                plano.append((alvo, [acao], INFO_TOX_PUNICAO))
        return plano

    def _plano_alerta(self):
        """Alerta: só envia a mensagem padrão ao jogador. Não aplica cartão nem ban."""
        a = self.toxicidade
        acao = {"tipo": "mensagem", "nome": a["nome"], "obs": a.get("obs", a["nome"]),
                "assunto": a["assunto"], "texto": a["texto"], "sem_observacao": bool(a.get("sem_observacao"))}
        return [(alvo, [acao], INFO_ALERTA) for alvo in self.smurfs_ids]

    def _plano_resultado(self):
        """Resultado + comentário no report: um único passo, cujo "alvo" é o ID do report (o último pedaço da URL)."""
        r = self.toxicidade
        acao = {"tipo": "resultado_report", "url": r["url"], "resultado": r["resultado"], "comentario": r["comentario"],
                **({"notificar": True} if r.get("notificar") else {})}
        return [(str(r["report_id"]), [acao], INFO_RESULTADO)]

    # --- execução ---

    def _executar_alvo(self, alvo, acoes, info, atual, total):
        self.fila.put(("progresso_ban", f"Aplicando em {alvo}...", atual, total))
        pagina = self._pagina()
        feitas = self._feitas.setdefault((alvo, info["registro"]), set())   # o ID de um jogador pode ser igual ao de um report
        desbanir_junto = False
        try:
            for i, acao in enumerate(acoes):
                if i in feitas:     # passo refeito após o relogin: o que já foi feito não se repete
                    continue
                if acao["tipo"] == "desbanir" and self.porta is not None:
                    # a porta aceita uma passagem por conta: o desbanir vai dentro da passagem do cartão que vem a seguir
                    if [a["tipo"] for a in acoes[i + 1:]] != ["punicao"]:
                        raise PortaParou("Gravação parada (jogador): desbanir sem o cartão em seguida. Nada foi clicado.")
                    desbanir_junto = True
                    continue
                if acao["tipo"] == "desbanir":
                    resultado = self._desbanir(pagina, alvo)
                elif acao["tipo"] == "ban":
                    resultado = self._aplicar_ban(pagina, alvo, acao)
                elif acao["tipo"] == "mensagem":
                    resultado = self._enviar_mensagem(pagina, alvo, acao)
                elif acao["tipo"] == "resultado_report":
                    resultado = self._salvar_resultado(pagina, alvo, acao)
                elif acao["tipo"] == "observacao":
                    resultado = self._lancar_observacao(pagina, alvo, acao)
                elif desbanir_junto:
                    resultado = self._desbanir_e_punir(pagina, alvo, acao)
                else:
                    resultado = self._aplicar_punicao(pagina, alvo, acao)
                if resultado:
                    return resultado
                feitas.add(i)
        except (SessaoExpirada, NavegadorFechado, PortaParou, ReportNaoPendente):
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
        if info.get("silencioso"):
            self.fila.put(("toast", f"{info['registro']} #{alvo}: {info['status'].lower()}.", "success"))
            return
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

    def _pela_porta(self, alvo, ler, clicar, assentar):
        """Entrega à porta o único trecho que grava: `porta.conta` (com `alvo`) ou `porta.report` (alvo None). Qualquer
        recusa ou falha vira PortaParou, inclusive sessão expirada (que, fora daqui, refaria o passo) e erro que a porta
        engoliu. `clicar` e `assentar` rodam uma vez cada; com `alvo`, a página é relida antes de clicar."""
        feito, erros = [], []

        def passo(nome, funcao):
            def rodar():
                try:
                    if nome in feito:
                        raise RuntimeError(f"a porta pediu «{nome}» duas vezes")
                    feito.append(nome)
                    return funcao()
                except BaseException as e:
                    erros.append(e)
                    raise
            return rodar

        def conferido():
            if alvo is not None and ler() != str(alvo):
                raise RuntimeError("a página aberta não é a do alvo")
            return clicar()

        try:
            if alvo is None:
                self.porta.report(ler, passo("clicar", conferido), passo("assentar", assentar))
            else:
                self.porta.conta(str(alvo), ler, passo("clicar", conferido), passo("assentar", assentar))
            if erros:
                raise erros[0]
            if feito != ["clicar", "assentar"]:
                raise RuntimeError("a porta voltou sem clicar e depois assentar")
        except ReportNaoPendente:
            raise
        except Exception as e:
            quem = "report" if alvo is None else "jogador"          # sem ID: a mensagem vai para o log (regra E)
            # diagnóstico: em que passo parou e por quê, sem ID nem endereço (números longos viram #)
            log.warning("Porta parou no passo %s (%s): %s", feito[-1] if feito else "antes de clicar",
                        type(e).__name__, re.sub(r"\d{5,}", "#", str(e).splitlines()[0] if str(e) else "")[:200])
            raise PortaParou(f"Gravação parada ({quem}, {type(e).__name__}). Nada mais será clicado: "
                             "confira no site.") from e

    # --- trava "report já resolvido" (entre PCs) ---

    def _ligada_a_report(self):
        """Toxicidade, Alerta (inclui o do denunciante) e Resultado vindos de um report. O Garga manual não tem report.
        Pela porta vale como ligada a report, salvo `sem_report` e NENHUM sinal de report na configuração."""
        if self.modo == MODO_RESULTADO:
            return True
        if self.modo not in (MODO_TOXICIDADE, MODO_ALERTA):
            return False
        return bool((self.porta is not None and not self.sem_report) or self.resultado_final or self.report_url
                    or "report_id" in self.contexto or self.contexto.get("origem") == "analise")

    def _dados_do_report(self):
        """(número, URL) do report desta execução, ou None se faltar, divergir ou a URL não for do host do report."""
        fontes = [f for f in (self.resultado_final, self.toxicidade if self.modo == MODO_RESULTADO else None) if f]
        numeros = [str(f.get("report_id") or "").strip() for f in fontes]
        if "report_id" in self.contexto:
            numeros.append(str(self.contexto["report_id"] or "").strip())
        urls = [str(u) for u in [self.report_url, *(f.get("url") for f in fontes)] if u]
        if len(set(numeros)) != 1 or not re.fullmatch(r"[0-9]{1,12}", numeros[0]) or not urls:
            return None
        for url in urls:
            partes = urlsplit(url)
            if (partes.scheme != "https" or partes.netloc.lower() != HOST_DO_REPORT
                    or partes.path.rstrip("/").split("/")[-1] != numeros[0]):
                return None
        return numeros[0], urls[0]

    def _ler_report_em_outra_aba(self, numero, url):
        """Abre o report numa aba só para ler e a fecha: a página do alvo não sai do lugar. Nada é clicado."""
        aba = self._ctx.new_page()
        try:
            aba.goto(url, wait_until="domcontentloaded", timeout=15000)

            def ler():
                if urlsplit(str(aba.url)).netloc.lower() != HOST_DO_REPORT:
                    raise RuntimeError("a aba saiu do host do report")
                if not aba.locator("#reportResult").count():
                    raise RuntimeError("página sem o select do resultado")
                return aba.inner_text("body", timeout=3000)     # com as quebras de linha

            resolvido.exigir_pendente(ler, numero, esperar=lambda s: aba.wait_for_timeout(int(s * 1000)))
        finally:
            try:
                aba.close()
            except Exception:
                log.warning("A aba de conferência do report não fechou")

    def _exigir_report_pendente(self, alvo, pagina=None):
        """Chamar imediatamente antes de CADA clique que grava. Resolvido ou dúvida: levanta ReportNaoPendente.
        Alvo ainda sem clique avisa `intocada` (nada foi aplicado nele); alvo já tocado fica `interrompido` (incerto).
        Com `pagina`, confere também que ela continua no alvo: a leitura do report leva alguns segundos."""
        if not self._ligada_a_report():
            return
        try:
            dados = self._dados_do_report()
            if dados is None:
                raise resolvido.NaoPendente(resolvido.DUVIDA)
            self._ler_report_em_outra_aba(*dados)
        except Exception as e:
            motivo = e.motivo if isinstance(e, resolvido.NaoPendente) else resolvido.DUVIDA
            log.warning("Trava do report: %s (%s)", motivo, type(e).__name__)
            self._parar_pela_trava(alvo, resolvido.MENSAGENS[motivo], e)
        if self.porta is None and pagina is not None and not _url_e_do_alvo(pagina.url, alvo):
            self._parar_pela_trava(alvo, "A página do jogador mudou durante a conferência do report. "
                                   "Nada mais foi gravado.")

    def _parar_pela_trava(self, alvo, mensagem, causa=None):
        if alvo in self._tocados:
            self._alvo(alvo, "interrompido", mensagem)
        else:
            self.fila.put(("intocada", self._exibir.get(alvo, alvo)))
            self._alvo(alvo, "ignorado", mensagem)
        raise ReportNaoPendente(mensagem) from causa

    def tocados_exibidos(self):
        """Contas (como a tela as conhece) em que algum clique que grava já foi tentado."""
        return {self._exibir.get(a, a) for a in self._tocados}

    def _desbanir(self, pagina, alvo):
        self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
        btn = pagina.locator("#unBan").first
        btn.wait_for(state="attached", timeout=4000)
        self._tocados.add(alvo)
        _clicar(btn)
        # O desbanimento recarrega a página: espera o botão sumir (ou o prazo antigo de 2 s) para a próxima navegação não
        # esbarrar nesse recarregamento (ERR_ABORTED) e a punição seguinte não ficar sem a tabela.
        try:
            pagina.wait_for_selector("#unBan", state="detached", timeout=6000)
            pagina.wait_for_timeout(800)
        except Exception:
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
        # valor que o site não tem deixa o select vazio sem erro: não banir com o motivo errado
        if not pagina.evaluate(JS_VALOR_ESCOLHIDO, ["select#pMotivoBan", acao["motivo"]]):
            raise RuntimeError("O motivo do banimento não existe na página. Nada foi clicado")
        _preencher(pagina, "input#pTempoBan", TEMPO_PERMABAN)
        _preencher(pagina, "input#pOBSBan", acao["nota"])
        pagina.evaluate(JS_REMOVER_SOBREPOSICOES)
        enviar = pagina.locator("form#formBanir button[type='submit']").first
        self._exigir_report_pendente(alvo, pagina)
        self._tocados.add(alvo)
        if self.porta is None:
            _clicar(enviar)
            pagina.wait_for_timeout(2000)
            _parar(pagina)
            return None

        def clicar():
            _clicar_gravando(enviar)
            pagina.wait_for_timeout(2000)
            _parar(pagina)

        self._pela_porta(alvo, lambda: _id_do_perfil_aberto(pagina), clicar,
                         lambda: self._ir_para(pagina, f"{GC_BASE}/player/{alvo}"))
        return None

    def _enviar_mensagem(self, pagina, alvo, acao):
        """Abre a mensagem pelo botão de envelope da página do jogador e envia o alerta."""
        caminho = self._mensagens_enviadas.get(alvo)
        if self.porta is not None and caminho is not None:
            raise PortaParou("Gravação parada (jogador): a mensagem já tinha sido enviada. Confira no site.")
        if caminho is None:     # se o passo for refeito depois do relogin, a mensagem não é enviada de novo
            self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
            envelope = pagina.locator("a:has(i.fa-envelope)").first
            envelope.wait_for(state="attached", timeout=4000)
            _clicar(envelope)
            pagina.locator("#enviarMensagem").wait_for(state="visible", timeout=8000)
            _preencher(pagina, "#enviarMensagem input[name='subject']", acao["assunto"])
            _preencher(pagina, "#enviarMensagem textarea[name='message']", acao["texto"])
            # Print da janela do pop-up já preenchida, antes de enviar: é a prova do que foi mandado
            so_mensagem = acao.get("sem_observacao", False)
            caminho = None if so_mensagem else os.path.join(PRINTS_DIR, nome_arquivo_print(alvo))
            try:
                preparar_e_capturar_modal(pagina, caminho, acao["texto"], acao["assunto"], fora_da_tela=self.invisivel)
            except ErroCaptura as e:
                # Não envia sem a prova: o alerta só vale se o print saiu completo
                raise RuntimeError(f"Alerta NÃO enviado: não foi possível tirar o print ({e}).") from e
            enviar = pagina.locator("#enviarMensagem .enviar-mensagem-btn").first

            def mandar(clique):
                try:
                    clique(enviar)
                except Exception as e:
                    # O clique pode ter saído e só a espera estourado: o site decide. Só segue se ele confirmou o envio;
                    # sem confirmação o erro sobe e a tela manda conferir (nunca se clica de novo por conta própria).
                    # Só o tempo esgotado é perdoado (sessão caída, navegador fechado e o resto continuam parando tudo).
                    log.warning("Clique do alerta deu %s: conferindo se o site confirmou o envio", type(e).__name__)
                    if type(e).__name__ != "TimeoutError" or not _site_confirmou(pagina):
                        raise
                # Só conta como enviado quando o site confirmar
                pagina.locator(".enviar-success-content").wait_for(state="visible", timeout=10000)
                _parar(pagina)
                self._mensagens_enviadas[alvo] = caminho or ""

            self._exigir_report_pendente(alvo, pagina)
            self._tocados.add(alvo)
            if self.porta is not None:
                # a conta grava duas vezes (mensagem e observação com o print): as duas dentro da MESMA passagem
                def clicar():
                    mandar(_clicar_gravando)
                    if not so_mensagem:
                        self._registrar_print(pagina, alvo, acao, caminho)

                self._pela_porta(alvo, lambda: _id_do_perfil_aberto(pagina), clicar,
                                 lambda: self._ir_para(pagina, f"{GC_BASE}/player/{alvo}"))
                return None
            mandar(_clicar)
        if not acao.get("sem_observacao"):
            self._registrar_print(pagina, alvo, acao, caminho)
        return None

    def _ler_formulario_resultado(self, pagina):
        """(opções do dropdown, opção selecionada, comentário) da página de análise do report."""
        sel = pagina.locator("#reportResult").first
        sel.wait_for(state="attached", timeout=10000)
        opcoes = [t.strip() for t in sel.locator("option").all_inner_texts()]
        atual = sel.evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''")
        campo = pagina.locator("textarea[name='staffComments']").first
        campo.wait_for(state="attached", timeout=5000)
        return sel, campo, opcoes, (atual or "").strip(), (campo.input_value() or "").strip()

    def _resultado_gravado(self, pagina, report_id, escolha, comentario):
        """Confere no bloco "Resultado do Report" (o que a GC guardou) se o resultado e o comentário estão lá. Depois de
        salvar, o formulário de baixo volta vazio, então ele não serve para conferir. Aceita também o formulário preenchido.
        Só vale na página deste report: o mesmo comentário pode existir em outro."""
        if self._esperar_numero_do_report(pagina) != str(report_id):
            return False
        for _ in range(4):      # o bloco pode demorar um instante para refletir o salvamento
            try:
                corpo = _sem_acento(" ".join(pagina.inner_text("body", timeout=3000).split()))
                ini = corpo.find("resultado do report")
                if ini != -1:
                    fim = corpo.find("resultado da analise", ini)
                    bloco = corpo[ini: fim if fim != -1 else len(corpo)]
                    if _sem_acento(escolha) in bloco and _sem_acento(" ".join(comentario.split())) in bloco:
                        return True
                _, _, _, atual, escrito = self._ler_formulario_resultado(pagina)
                if _sem_acento(atual) == _sem_acento(escolha) and escrito == comentario.strip():
                    return True
            except Exception:
                pass
            pagina.wait_for_timeout(1000)
            try:
                pagina.reload(wait_until="domcontentloaded", timeout=15000)
            except Exception:
                pass
        return False

    def _esperar_numero_do_report(self, pagina):
        """Número no título da página, esperando ele aparecer; None se não aparecer dentro do limite."""
        for _ in range(ESPERA_TITULO_REPORT_MS // PASSO_TITULO_REPORT_MS):
            try:
                aberto = numero_do_report(pagina.inner_text("body", timeout=2000))
            except Exception as e:
                if _parece_fechamento(e):
                    raise NavegadorFechado() from e
                aberto = None
            if aberto:
                return aberto
            pagina.wait_for_timeout(PASSO_TITULO_REPORT_MS)
        return None

    def _botao_notificar(self, pagina):
        """O amarelo "Notificar report inválido"; None se não houver exatamente um."""
        botao = pagina.locator("button.btn-warning:has-text('Notificar')")
        return botao.first if botao.count() == 1 else None

    def _salvar_resultado(self, pagina, report_id, acao):
        """Escolhe o Resultado da análise, escreve o Comentário da Staff e clica em Salvar; depois reabre o report e confere
        o que ficou gravado. Nunca chuta uma opção: se o resultado não existir no dropdown, não salva nada."""
        log.info("Resultado do report %s: abrindo %s (resultado %r)", report_id, acao["url"], acao["resultado"])
        aberto = None
        for _ in range(ABERTURAS_DO_REPORT):
            self._ir_para(pagina, acao["url"])
            sel, campo, opcoes, _, _ = self._ler_formulario_resultado(pagina)
            aberto = self._esperar_numero_do_report(pagina)
            if aberto:
                break
        if aberto != str(report_id):    # a GC pode abrir outro report na URL pedida: só grava se o título for deste report
            return ("falhou", f"A página aberta não é o report #{report_id} "
                              f"({'mostra o #' + aberto if aberto else 'não mostra o número do report'}). Nada foi salvo")
        log.info("Resultado do report %s: opções do dropdown %s", report_id, opcoes)
        escolha = escolher_opcao_resultado(opcoes, acao["resultado"])
        if escolha is None:
            return ("falhou", f"Não existe «{acao['resultado']}» no Resultado da análise (opções: {', '.join(opcoes)}). Nada foi salvo")
        sel.select_option(label=escolha)
        campo.fill(acao["comentario"])
        _, _, _, atual, comentario = self._ler_formulario_resultado(pagina)
        if _sem_acento(atual) != _sem_acento(escolha) or comentario != acao["comentario"].strip():
            return ("falhou", "O formulário não aceitou o resultado ou o comentário. Nada foi salvo")
        botao = pagina.get_by_role("button", name="Salvar", exact=True)
        if botao.count() == 0:
            botao = pagina.locator("button:has-text('Salvar')")
        if botao.count() == 0:
            return ("falhou", "Botão Salvar não encontrado. Nada foi salvo")
        notificar = bool(acao.get("notificar"))
        amarelo = self._botao_notificar(pagina) if notificar else None
        if notificar and amarelo is None:       # sem notificar, não salva (decisões 21 e 23)
            return ("falhou", "Botão Notificar report inválido não encontrado. Nada foi salvo")
        if self._esperar_numero_do_report(pagina) != str(report_id):    # a GC pode trocar de página no meio do preenchimento
            return ("falhou", f"A página mudou antes de salvar o report #{report_id}. Nada foi salvo")
        self._exigir_report_pendente(report_id)
        if self._esperar_numero_do_report(pagina) != str(report_id):     # a conferência leva alguns segundos
            return ("falhou", f"A página mudou antes de salvar o report #{report_id}. Nada foi salvo")
        self._tocados.add(report_id)
        nao_confirmado = "Cliquei em Salvar, mas não consegui confirmar o resultado na página. Confira o report"

        def salvar(clique):
            if notificar:                        # falhou aqui: o erro sobe, nada é salvo e o clique não se repete
                _clicar_gravando(amarelo)        # dispara uma vez só, com ou sem porta
                pagina.wait_for_timeout(1000)
                self._exigir_report_pendente(report_id)
                if self._esperar_numero_do_report(pagina) != str(report_id):
                    raise RuntimeError("A página mudou depois de notificar")
                _, _, _, depois, escrito = self._ler_formulario_resultado(pagina)
                if _sem_acento(depois) != _sem_acento(escolha) or escrito != acao["comentario"].strip():
                    raise RuntimeError("O formulário mudou depois de notificar. Nada foi salvo")
            clique(botao.first)
            pagina.wait_for_timeout(2000)
            _parar(pagina)

        def conferir():
            self._ir_para(pagina, acao["url"])   # confere o que ficou gravado
            return self._resultado_gravado(pagina, report_id, escolha, acao["comentario"])

        if self.porta is None:
            salvar(_clicar)
            if not conferir():
                return ("falhou", nao_confirmado)
        else:
            def ler():
                return self._esperar_numero_do_report(pagina)

            def clicar():
                if ler() != str(report_id):
                    raise RuntimeError("A página aberta não é a deste report")
                salvar(_clicar_gravando)

            def assentar():
                if not conferir():
                    raise RuntimeError(nao_confirmado)

            self._pela_porta(None, ler, clicar, assentar)
        log.info("Resultado do report %s: gravado e conferido (%r)", report_id, escolha)
        if self.invisivel:
            _ocultar_janela_sync(pagina)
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
        enviar = pagina.locator(SELETOR_OBS_ENVIAR).first
        self._exigir_report_pendente(alvo, pagina)
        self._tocados.add(alvo)
        if self.porta is None:
            _clicar(enviar)
        else:   # segundo clique da conta: a porta conferiu antes do primeiro, aqui a página é relida
            if _id_do_perfil_aberto(pagina) != str(alvo):
                raise RuntimeError("A página aberta não é a do jogador: observação não adicionada")
            _clicar_gravando(enviar)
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
        enviar = pagina.locator(SELETOR_OBS_ENVIAR).first

        def gravar(clique):
            clique(enviar)
            pagina.wait_for_timeout(2000)
            # Só conta como feita se a observação aparecer na lista
            if acao["texto"][:40] not in pagina.locator(SELETOR_OBS_LISTA).inner_text():
                raise RuntimeError("A observação não apareceu na lista de observações")
            _parar(pagina)

        self._tocados.add(alvo)
        if self.porta is None:
            gravar(_clicar)
            return None
        self._pela_porta(alvo, lambda: _id_do_perfil_aberto(pagina), lambda: gravar(_clicar_gravando),
                         lambda: self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}"))
        return None

    def _abrir_punicoes_do_membro(self, pagina, alvo):
        """Abre o perfil admin e a aba de punições. Se a tabela não aparecer (página interrompida por um recarregamento,
        como logo depois de desbanir), recarrega e tenta de novo, até 3 vezes."""
        for tentativa in (1, 2, 3):
            self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}")
            try:
                _abrir_punicoes(pagina)
                return
            except (SessaoExpirada, NavegadorFechado):
                raise
            except Exception as e:
                if _parece_fechamento(e):
                    raise NavegadorFechado() from e
                if tentativa == 3:
                    raise
                log.warning("Aba de punições de %s não abriu (tentativa %d/3): %s. Recarregando.", alvo, tentativa, e)
                pagina.wait_for_timeout(1500)

    def _desbanir_e_punir(self, pagina, alvo, acao):
        """Inversão pela porta: desbanir e dar o cartão são os dois cliques da MESMA passagem. A página é relida antes de
        cada um; falha entre os dois deixa a ação incerta."""
        self._ir_para(pagina, f"{GC_BASE}/player/{alvo}")
        desbanir = pagina.locator("#unBan").first
        desbanir.wait_for(state="attached", timeout=4000)
        self._tocados.add(alvo)

        def clicar():
            _clicar_gravando(desbanir)
            try:
                pagina.wait_for_selector("#unBan", state="detached", timeout=6000)
                pagina.wait_for_timeout(800)
            except Exception:
                pagina.wait_for_timeout(2000)
            _parar(pagina)
            self._abrir_punicoes_do_membro(pagina, alvo)
            self._preencher_punicao(pagina, acao)
            enviar = _preparar_submit(pagina)
            if _id_do_perfil_aberto(pagina) != str(alvo):
                raise RuntimeError("A página aberta não é a do jogador: cartão não aplicado")
            _enviar_cartao(pagina, enviar)
            pagina.wait_for_timeout(2000)
            _parar(pagina)

        self._pela_porta(alvo, lambda: _id_do_perfil_aberto(pagina), clicar,
                         lambda: self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}"))
        return None

    def _preencher_punicao(self, pagina, acao):
        _preencher(pagina, "select#reasonId", acao["reason"])
        _preencher(pagina, "input#reputationDrop", acao["reputacao"])
        _preencher(pagina, "select#punishmentLevel", acao["nivel"])
        if acao["partida"]:
            _preencher(pagina, "input#matchId", acao["partida"])
        _preencher(pagina, "input#note", acao["nota"])
        _preencher(pagina, "input#reporters", acao["reporters"])
        vazios = pagina.evaluate(JS_CAMPOS_VAZIOS)
        if isinstance(vazios, list) and vazios:
            raise RuntimeError(f"cartão não enviado, campo obrigatório vazio: {', '.join(map(str, vazios))}")

    def _aplicar_punicao(self, pagina, alvo, acao):
        self._abrir_punicoes_do_membro(pagina, alvo)
        self._preencher_punicao(pagina, acao)
        if self.porta is None:
            self._exigir_report_pendente(alvo, pagina)
            self._tocados.add(alvo)
            _submeter_punicao(pagina)
            return None
        enviar = _preparar_submit(pagina)
        self._exigir_report_pendente(alvo, pagina)
        self._tocados.add(alvo)

        antes = _listar_punicoes(pagina)
        if antes is None:
            raise RuntimeError("não consegui ler a lista de punições antes: cartão não enviado")

        def clicar():
            _enviar_cartao(pagina, enviar)
            _diagnosticar_envio(pagina)
            _parar(pagina)

        def assentar():
            # 2ª etapa: recarrega a página do admin e procura a punição NOVA, com o nível pedido
            for tentativa in range(4):
                if tentativa:
                    pagina.wait_for_timeout(3000)
                self._ir_para(pagina, f"{GC_BASE}/admins/membros/view/{alvo}")
                _abrir_punicoes(pagina)
                depois = _listar_punicoes(pagina)
                if depois and any(n == str(acao["nivel"]) for i, n in depois.items() if i not in antes):
                    log.info("Cartão conferido na lista de punições do jogador")
                    return
            log.warning("Cartão enviado, mas não apareceu na lista de punições do jogador")
            raise RuntimeError("o cartão não apareceu na lista de punições do jogador")

        self._pela_porta(alvo, lambda: _id_do_perfil_aberto(pagina), clicar, assentar)
        return None

    # --- navegador ---

    def _abrir(self, p, headless, args=None):
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=SESSAO_PATH,
            channel="msedge",
            headless=headless,
            no_viewport=True,
            args=args or [],
        )
        _registrar_abas(ctx)
        return ctx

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

        alvo = urlsplit(url).path.rstrip("/").split("/")[-1].lower()
        erros = 0
        espera = ESPERA_ESTABILIZAR_INICIAL
        while True:
            pagina.wait_for_timeout(espera)
            espera = 2500   # se precisou repetir (redirecionamento/erro), volta à pausa longa de antes
            try:
                url_atual = pagina.url.lower()
                # o site troca /player/ID pelo apelido do jogador: aí quem prova é o ID escrito no perfil
                pelo_apelido = (re.fullmatch(r"/player/[0-9]+/?", urlsplit(url).path) is not None
                                and _id_do_perfil_aberto(pagina) == alvo)
                if (not _url_e_do_alvo(url_atual, alvo) and not pelo_apelido
                        and not any(t in url_atual for t in ("login", "auth"))):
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

    def _algo_foi_aplicado(self):
        """True se alguma ação deste lote já foi feita de verdade (`_feitas` só ganha o índice depois que a ação termina)."""
        return any(self._feitas.values())

    def _relogin(self, p, contexto_antigo, url):
        """Mostra o navegador normal na página que pediu login e só volta quando a conta estiver logada."""
        _fechar(contexto_antigo)
        self.fila.put(("toast", "⚠️ Sessão expirada! Resolva o login no navegador.", "warning"))
        self.fila.put(("progresso_extra", "Aguardando conclusão do login..."))
        self.fila.put(("pedir_login",))

        contexto = self._abrir(p, headless=False)
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        pagina.goto(url, timeout=15000)

        # Só conta como login resolvido depois de ver a tela de login e ela sair. F3: o robô só OBSERVA (nunca digita) e
        # desiste em 10 min (`toxigarga_core.seguranca.login.esperar_login`).
        from toxigarga_core.seguranca.login import LoginNaoFeito, esperar_login
        viu_login = [False]
        self.evento_login.clear()

        def dormir(segundos):
            pagina.wait_for_timeout(int(segundos * 1000))
            if self.evento_login.is_set():
                self.evento_login.clear()
                try:
                    pagina.bring_to_front()
                except Exception:
                    pass

        def logado():
            if not contexto.pages:          # o staff fechou a janela: segue como sempre (reabre o navegador do robô)
                return True
            if any(_pagina_em_login(pg) for pg in contexto.pages):
                viu_login[0] = True
                return False
            return viu_login[0]

        try:
            esperar_login(logado, passo_s=2.0, dormir=dormir)
        except LoginNaoFeito:
            _fechar(contexto)
            if self._algo_foi_aplicado():     # login caiu no meio de um lote: o que já saiu está no relatório
                raise RuntimeError("O login não foi feito em 10 minutos. O que já estava concluído está no relatório; "
                                   "o restante não foi aplicado.") from None
            raise RuntimeError("O login não foi feito em 10 minutos. Nada foi aplicado.") from None
        if viu_login[0] and contexto.pages:
            self.fila.put(("login_resolvido",))
            self.fila.put(("toast", "✅ Login detectado! Retomando automação...", "success"))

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
        self.externo = 0   # bans que o staff lançou direto na planilha e o software passou a contar

    def run(self):
        try:
            self.fila.put(("notificacao_planilha", "Sincronizando placar com os servidores Google..."))
            hoje_txt, hoje_iso = datetime.now().strftime("%d/%m/%Y"), _hoje()
            acao, novo_valor, delta = self._sincronizar(hoje_txt, hoje_iso)
            extra = f" Contei +{self.externo} lançados por fora na planilha." if self.externo else ""
            if acao == "nada":
                self.fila.put(("fim_planilha", f"Nada novo para enviar: a planilha já recebeu os {self.ja_enviado} bans de hoje.{extra}"))
                return
            if acao == "criada":
                self.fila.put(("fim_planilha", f"Planilha: linha do dia criada com {novo_valor} (+{delta}).{extra}"))
            else:
                self.fila.put(("fim_planilha", f"Planilha atualizada: +{delta} (agora {novo_valor}).{extra}"))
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
            # REGRA: a planilha nunca passa do total do dia. Se não há linha do bot, o que já está lançado à mão no dia
            # conta como parte dos bans do software (são os mesmos bans), então só a diferença sobe; nunca se soma por cima.
            ja_planilha = soma_bot_do_dia(linhas, self.nome, hoje) or soma_do_dia(linhas, self.nome, hoje)
            self.ja_enviado = min(int(self.quantidade), ja_planilha)
        # O que o staff lançou direto na planilha (ban feito por fora) passa a contar no software: a planilha tem mais do
        # que o software já enviou. A diferença entra no placar e no "já enviado", então nunca é somada de novo.
        externo = max(0, soma_do_dia(linhas, self.nome, hoje) - self.ja_enviado)
        if externo:
            self.ja_enviado += externo
            self.quantidade = int(self.quantidade) + externo
            self.externo = externo
            set_planilha_enviado(self.admin_id, self.nome, self.ja_enviado, hoje_iso)
            if self.admin_id:
                s, p = update_local_score(self.admin_id, externo, 0)
                self.fila.put(("placar", s, p))
        delta = calcular_delta_planilha(self.quantidade, self.ja_enviado)
        if delta == 0:
            set_planilha_enviado(self.admin_id, self.nome, self.quantidade, hoje_iso)
            return "nada", None, 0
        acao, novo = somar_na_aba(aba, self.nome, hoje, delta, linhas)
        set_planilha_enviado(self.admin_id, self.nome, self.quantidade, hoje_iso)
        return acao, novo, delta


def soma_do_dia(linhas, nome, hoje):
    """Soma de todas as linhas do dia desta pessoa na planilha, seja quem for que lançou (à mão ou o bot)."""
    total = 0
    for row in linhas:
        if len(row) >= 3 and row[0].strip().lower() == nome.strip().lower() and row[1].strip() == hoje:
            total += _inteiro_da_celula(row[2])
    return total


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