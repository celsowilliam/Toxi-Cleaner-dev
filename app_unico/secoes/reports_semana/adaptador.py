"""Ponte de LEITURA para o `report_dados.py` do Replay GC (a mesma montagem da tela `report.html`), sem escrever nada.

A regra de montagem (`dados_report`) é a do Replay. Este adaptador carrega uma cópia PRIVADA do módulo (outro nome em
`sys.modules`, para as travas daqui não afetarem as outras seções, nem as delas afetarem esta) e troca, só por atribuição
de atributo, tudo o que toca em disco:

1. A planilha (CSV) e os JSON são lidos AQUI, de uma vez, com o arquivo fechado antes de interpretar. No Windows, um
   arquivo aberto para leitura faz o `os.replace` do Replay clássico falhar (acesso negado), mesmo com compartilhamento
   READ|WRITE|DELETE. Por isso só se abre um arquivo PARADO (sem mudar há `QUIETO_S` e sem `.tmp` recente), uma vez por
   mudança (cache por data/tamanho/ID), numa leitura única, e nunca se interpreta com ele aberto.
2. O clássico grava a planilha por cima (não é troca atômica): só vale a leitura que se repete igual, termina em fim de
   linha e tem todas as colunas em todas as linhas. Senão é erro, nunca uma semana vazia ou pela metade.
3. Arquivo que existe e não abre é erro (o Replay trata a situação de banimento ilegível como "ninguém banido"; aqui não).
4. Nada de notas externas (`COFRES` vazio) e nenhuma função que grava: `salvar_*` e `completar_link` passam a recusar.

Não importa `extrair_semana`, `admin_gc` nem `limpeza`: nada de navegador, rede ou arquivo apagado.
"""
import csv
import importlib.util
import io
import json
import os
import re
import sys
import threading
import time
import types

from app_unico import replay_exe
from app_unico.secoes.smurf_voz import adaptador as base

NOME_PRIVADO = "replay_semana_report_dados"
NOME_CSV = "partidas_report_toxi.csv"
COLUNAS = ("Semana", "Nº planilha", "IDGC", "Nick", "idPartida", "Mapa", "Data do report", "Round", "Motivo",
           "ID do reporter", "Nick do reporter", "urlDemo")
LIMITE_ARQUIVO = 50 * 1024 * 1024
TENTATIVAS = 6
PAUSA_S = 0.15
TMP_RECENTE_S = 5.0          # `.tmp` mais velho que isto é sobra de uma queda, não uma gravação em andamento
QUIETO_S = 1.0                # só se abre arquivo que não muda há este tempo (as gravações do clássico vêm em rajada)
PRAZO_S = 3.0                 # quanto um pedido espera o arquivo parar antes de devolver erro

_trava = threading.RLock()
_modulo = None
_cache = {}                  # caminho -> (assinatura do arquivo, conteúdo já conferido)


class ReplayAusente(Exception):
    pass


class SemPlanilha(Exception):
    pass


class Ilegivel(Exception):
    """`codigo` é curto e sem dado de jogador."""

    def __init__(self, codigo):
        super().__init__(codigo)
        self.codigo = codigo


# ---------------------------------------------------------------- pastas (as do Replay; testes apontam para falsas)
def pasta_dados():
    return replay_exe.variavel("APP_UNICO_REPLAY_DADOS") or os.path.join(os.path.expanduser("~"), "ReplayGC", "dados")


def pasta_demos():
    return replay_exe.variavel("APP_UNICO_REPLAY_DEMOS") or os.path.join(os.path.expanduser("~"), "Demos_GC")


def pasta_semanas():
    """Onde o `extrair_semana.py` guarda a situação de cada semana (mesma conta de lá)."""
    return replay_exe.variavel("APP_UNICO_REPLAY_SEMANAS") or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ReplayGC", "semanas")


def pasta_partida(ident):
    return os.path.join(pasta_dados(), f"replay_{int(ident)}")


# ---------------------------------------------------------------- leitura de arquivo
def _bytes(caminho):
    """Abre, lê tudo e FECHA. É a única abertura de arquivo desta seção."""
    with open(caminho, "rb") as f:
        dados = f.read(LIMITE_ARQUIVO + 1)
    if len(dados) > LIMITE_ARQUIVO:
        raise ValueError("arquivo grande demais")
    return dados


def _gravando(caminho):
    """O clássico está no meio de uma troca: há um `.tmp` recente ao lado."""
    try:
        return time.time() - os.stat(caminho + ".tmp").st_mtime <= TMP_RECENTE_S
    except OSError:
        return False


def ler(caminho, interpretar, codigo, repetir=False):
    """Conteúdo interpretado de `caminho`; None se o arquivo não existe; `Ilegivel(codigo)` se existe e não deu para ler.
    `repetir`: para a planilha, que cortada ainda pode parecer inteira: duas leituras seguidas têm de sair iguais.
    (JSON cortado nunca interpreta, então não precisa.)"""
    fim, falhas = time.monotonic() + PRAZO_S, 0
    while falhas < TENTATIVAS:
        try:
            st = os.stat(caminho)
            assinatura = (st.st_mtime_ns, st.st_size, st.st_ino)
            guardado = _cache.get(caminho)
            if guardado and guardado[0] == assinatura:
                return guardado[1]
            if abs(time.time() - st.st_mtime) < QUIETO_S or _gravando(caminho):
                if time.monotonic() >= fim:          # não parou a tempo: erro, sem abrir
                    break
                time.sleep(PAUSA_S)
                continue
            dados = _bytes(caminho)
            if repetir:
                time.sleep(PAUSA_S)
                if _gravando(caminho) or _bytes(caminho) != dados:
                    falhas += 1
                    continue
            depois = os.stat(caminho)
            if (depois.st_mtime_ns, depois.st_size, depois.st_ino) != assinatura:
                falhas += 1
                continue
            valor = interpretar(dados)
        except FileNotFoundError:
            _cache.pop(caminho, None)
            return None
        except (OSError, ValueError, csv.Error, RecursionError):
            falhas += 1
            time.sleep(PAUSA_S)
            continue
        _cache[caminho] = (assinatura, valor)
        return valor
    raise Ilegivel(codigo)


def _planilha(dados):
    texto = dados.decode("utf-8-sig")
    if not texto.endswith("\n"):
        raise ValueError("planilha cortada")
    linhas = csv.reader(io.StringIO(texto, newline=""), delimiter=";", strict=True)
    cabecalho = next(linhas, None)
    if not cabecalho or not set(COLUNAS) <= set(cabecalho):
        raise ValueError("cabeçalho")
    if any(l and len(l) != len(cabecalho) for l in linhas):
        raise ValueError("linha incompleta")
    return texto


def _dicionario(dados):
    obj = json.loads(dados.decode("utf-8-sig"))
    if not isinstance(obj, dict) or not all(isinstance(v, dict) for v in obj.values()):
        raise ValueError("formato")
    return obj


def _objeto(dados):
    obj = json.loads(dados.decode("utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("formato")
    return obj


def _json_opcional(nome, codigo):
    valor = ler(os.path.join(pasta_dados(), nome), _dicionario, codigo)
    return {} if valor is None else valor          # arquivo que ainda não existe é vazio de verdade, como no Replay


# ---------------------------------------------------------------- módulo do Replay (cópia privada)
def _recusa(*_a, **_k):
    raise RuntimeError("somente_leitura")


def _carregar():
    pasta = base.pasta_replay()
    arquivo = os.path.join(pasta, "report_dados.py")
    if not os.path.isfile(arquivo):
        raise ReplayAusente()
    if pasta not in sys.path:
        sys.path.append(pasta)                       # no fim: nunca esconde um módulo do ToxiBot com o mesmo nome
    spec = importlib.util.spec_from_file_location(NOME_PRIVADO, arquivo)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[NOME_PRIVADO] = modulo
    with base.sem_trocar_o_popen():
        try:
            spec.loader.exec_module(modulo)
        except BaseException:
            sys.modules.pop(NOME_PRIVADO, None)
            raise
    modulo.COFRES = []                                # I1: o app único não lê notas externas
    modulo.decisoes = lambda semana, id_gc: {}
    for nome in ("salvar_veredito", "salvar_rascunho", "salvar_final", "completar_link"):
        setattr(modulo, nome, _recusa)
    return modulo


def modulo():
    global _modulo
    with _trava:
        if _modulo is None:
            _modulo = _carregar()
        base.isolar_subprocess_do_replay()
        return _modulo


def reiniciar():
    """Testes: esquece o módulo carregado e o cache de leitura."""
    global _modulo
    with _trava:
        _modulo = None
        _cache.clear()
        sys.modules.pop(NOME_PRIVADO, None)


def dados_report():
    """A saída do `report_dados.dados_report()` do Replay, montada sobre uma foto conferida dos arquivos."""
    with _trava:
        m = modulo()
        raiz = pasta_dados()
        caminho_csv = os.path.join(raiz, NOME_CSV)
        planilha = ler(caminho_csv, _planilha, "planilha_ilegivel", repetir=True)
        if planilha is None:
            raise SemPlanilha()                       # o Replay devolveria "nenhuma semana"; aqui é erro
        vereditos = _json_opcional("vereditos_report.json", "vereditos_ilegiveis")
        rascunhos = _json_opcional("rascunhos_report.json", "rascunhos_ilegiveis")
        finais = _json_opcional("finais_report.json", "finais_ilegiveis")
        banidos = _json_opcional("status_report.json", "banidos_ilegivel")

        def abrir(alvo, *_a, **_k):
            if alvo != caminho_csv:
                raise Ilegivel("leitura_inesperada")  # o Replay passou a ler outro arquivo: revisar este adaptador
            return io.StringIO(planilha, newline="")

        m.CSV_PATH, m.DEMOS_ROOT, m.open = caminho_csv, pasta_demos(), abrir
        m.vereditos, m.rascunhos, m.finais = (lambda: vereditos), (lambda: rascunhos), (lambda: finais)
        m.banidos = types.SimpleNamespace(status=lambda: banidos)
        m.nomes_guardados = set                      # a pasta de demos guardadas é só da tela do Replay
        return m.dados_report()


# ---------------------------------------------------------------- por partida e por semana
def situacao_da_semana(semana):
    """"extraida" (falta gravar na planilha), "gravada", None (veio de antes) ou "ilegivel"."""
    caminho = os.path.join(pasta_semanas(), re.sub(r"\W+", "_", semana) + ".json")
    try:
        dados = ler(caminho, _objeto, "situacao_ilegivel")
    except Ilegivel:
        return "ilegivel"
    if dados is None:
        return None
    return "gravada" if dados.get("gravada") else "extraida"


def estado_da_partida(ident):
    """O que a tela mostra do replay no PC: pronto, limpo (só o resumo) e os avisos do `info.json`."""
    saida = {"replay_pronto": False, "limpa": False, "sem_log": False, "mapa_replay": "", "conferencia": [], "info_ilegivel": False}
    if not str(ident).isdigit():
        return saida
    pasta = pasta_partida(ident)
    pronto = os.path.exists(os.path.join(pasta, "data.js"))
    saida["replay_pronto"] = pronto
    saida["limpa"] = not pronto and os.path.exists(os.path.join(pasta, "resumo.json"))
    saida["sem_log"] = pronto and not os.path.exists(os.path.join(pasta, "cache", "gc_log.txt"))
    try:
        info = ler(os.path.join(pasta, "info.json"), _objeto, "info_ilegivel") or {}
    except Ilegivel:
        saida["info_ilegivel"] = True
        return saida
    saida["mapa_replay"] = str(info.get("mapa") or "")
    conferencia = info.get("conferencia")
    saida["conferencia"] = [str(x) for x in conferencia] if isinstance(conferencia, list) else []
    return saida


def resumo_da_partida(ident):
    """O `resumo.json` de uma partida limpa; None se não existe."""
    return ler(os.path.join(pasta_partida(ident), "resumo.json"), _objeto, "resumo_ilegivel")
