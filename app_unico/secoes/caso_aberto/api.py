"""Seção Caso aberto do app único (passo 8b): SÓ LEITURA e SIMULAÇÃO. Nada aqui age, grava, pune ou devolve RP.

Caso aberto = report salvo no grupo "Revisão manual" (aguarda a decisão do staff). Os jogadores viram letras A a F (no máximo
6). Caso sem jogadores lidos, ou com mais de 6, sai `nao_consegui_ler`: nada é inventado.

O id do caso (`c_...`) é criado aqui, com um segredo do processo: não dá para voltar ao número do report a partir dele.
A tela recebe só o número do caso e as letras; nick, ID de jogador, Steam e IP NÃO saem daqui.

Reaproveita por import: `arquivo_reports.combinar` / `carregar` e `estatisticas.carregar` (leitura do CSV e do arquivo),
e a regra da Análise em `modulos/toxi/decisao.py` (ações e papel no Devolver RP).

Leitura sem criar nada: `storage.garantir_arquivo` CRIA o CSV se faltar, então só chamo as leituras quando o arquivo existe.

Presença (`presenca` / `presenca_sair`): a única coisa que sai do PC. Só marca "este admin está neste report" na nuvem da
equipe e devolve a frase de aviso. É SÓ AVISO: não libera nem bloqueia nada. O nome do outro admin só vai na resposta para a
tela, nunca em log. O número do report sai do caso aberto aqui; a tela só manda o id `c_`.

ROTAS_AGIR fica vazio de propósito. A ação real (passo 8c) fica em `app_unico/acoes_fluxo.py`, depois da revisão do Cyber.
Nunca importa Selenium, navegador, perfil, mutex nem motor de punição (há um teste que confere os módulos carregados).
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from typing import Callable

from app_unico.contrato import ErroDeRota
from modulos.toxi import decisao
from modulos.toxi.bot import arquivo_reports, estatisticas
from modulos.toxi.caminhos import raiz_dados, recurso

log = logging.getLogger("app_unico.caso_aberto")

LETRAS = "ABCDEF"
GRUPO_ABERTO = "revisao"                                  # "Revisão manual": aguarda a decisão do staff
_CASO = re.compile(r"^c_[A-Za-z0-9_-]{16,64}$")
AVISO_QUEM_DECIDE = "Quem decide é o staff."
AVISO_SIMULACAO = ("Simulação: nada foi punido, gravado nem enviado. Antes de punir de verdade, o 8c reconfere no site "
                   "o cabeçalho 'ANALISANDO REPORT ID' do caso.")

# decisões que a tela oferece: as da Análise + "Sem decisão" (sem devolução sugerida)
_DECISOES = [*decisao.ACOES, ("sem_decisao", "Sem decisão")]
_ROTULO_DECISAO = dict(_DECISOES)
_VALORES_DECISAO = {v for v, _ in _DECISOES}
_ROTULO_ACAO = dict(decisao.ACOES)

_SEGREDO = secrets.token_bytes(32)                       # o id muda a cada abertura do app (de propósito)

_NUMERO_REPORT = re.compile(r"[0-9]{1,12}")
_presentes: dict = {}                                    # id do caso -> número com presença marcada (só neste processo)
_trava_presenca = threading.Lock()

_fontes = {"itens": None}                                 # () -> lista no formato de arquivo_reports.combinar; None = real


def definir_fontes(**fontes: Callable[..., object]) -> None:
    """Liga uma fonte falsa (testes). Chave desconhecida é recusada. Sem fonte: leitura real, só leitura."""
    for chave, valor in fontes.items():
        if chave not in _fontes:
            raise ValueError("fonte desconhecida")
        _fontes[chave] = valor


# ------------------------------------------------------------------ leitura real (sem criar nada)
def _config_local() -> dict:
    try:
        with open(recurso("config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["arquivo_log_csv"]                            # chave obrigatória (KeyError vira 503 abaixo)
        return cfg
    except (OSError, ValueError, KeyError, TypeError):
        raise ErroDeRota(503, "config_indisponivel") from None


def _itens_reais() -> list:
    cfg = _config_local()
    csv_path = os.path.join(raiz_dados(), cfg["arquivo_log_csv"])
    unicos = estatisticas.carregar(cfg).unicos if os.path.isfile(csv_path) else []
    arquivo = os.path.join(os.path.dirname(csv_path), arquivo_reports.NOME_ARQUIVO)
    arquivados = arquivo_reports.carregar(cfg) if os.path.isfile(arquivo) else {}
    return arquivo_reports.combinar(unicos, arquivados)


def _itens() -> list:
    fonte = _fontes["itens"] or _itens_reais
    try:
        return list(fonte())
    except ErroDeRota:
        raise
    except Exception as e:                                # E2: só o tipo
        log.warning("leitura dos reports falhou (%s)", type(e).__name__)
        raise ErroDeRota(503, "dados_ilegiveis") from None


# ------------------------------------------------------------------ casos
def _caso_id(numero: str) -> str:
    digesto = hmac.new(_SEGREDO, numero.encode("utf-8"), hashlib.sha256).digest()
    return "c_" + base64.urlsafe_b64encode(digesto[:16]).decode("ascii").rstrip("=")


def _jogadores(item: dict) -> list:
    """Só para contar e numerar as letras. Nunca sai para a resposta."""
    r = item.get("registro") or {}
    return [j for j in (r.get("jogadores") or []) if isinstance(j, dict)]


def _visao(item: dict) -> dict:
    """O que a tela pode ver de um caso: número, id opaco, letras e estado. Nada de jogador."""
    numero = str(item.get("id", ""))
    n = len(_jogadores(item))
    base = {"caso": _caso_id(numero), "numero": numero}
    if not 1 <= n <= len(LETRAS):
        return {**base, "estado": "nao_consegui_ler", "letras": []}
    return {**base, "estado": "ok", "letras": list(LETRAS[:n])}


def _abertos() -> list:
    return [i for i in _itens() if i.get("grupo") == GRUPO_ABERTO]


def _achar(opaco) -> dict:
    if not isinstance(opaco, str) or not _CASO.match(opaco):
        raise ErroDeRota(400, "caso_invalido")
    for item in _abertos():
        if _caso_id(str(item.get("id", ""))) == opaco:
            return item
    raise ErroDeRota(404, "caso_nao_encontrado")


def _so_campos(params, campos: set) -> dict:
    """Campo a mais (ou a menos) é 400, não é ignorado: a tela não manda número de report, Steam nem alvo."""
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def casos(params: dict) -> dict:
    _so_campos(params, set())
    return {"casos": [_visao(i) for i in _abertos()]}


def caso(params: dict) -> dict:
    _so_campos(params, {"caso"})
    item = _achar(params["caso"])
    return {**_visao(item), "decisoes": [{"valor": v, "texto": t} for v, t in _DECISOES],
            "quem_decide": AVISO_QUEM_DECIDE}


# ------------------------------------------------------------------ simulação (o que aconteceria; não executa)
def _o_que_faria(letra: str, valor: str) -> dict:
    """Uma letra, uma decisão. Puro: só texto e a regra da Análise."""
    if valor == "sem_decisao":
        acao, decidir, punir = None, "Sem decisão", "não aplica nada (ainda sem decisão)"
    else:
        acao = decisao.acao_de(valor)
        decidir = _ROTULO_ACAO[valor]
        punir = "não pune" if valor == "nada" else f"aplicaria {decidir}"
    papel = decisao.papel_no_devolver(acao)
    return {"letra": letra, "decidir": decidir, "punir": punir, "devolver_rp": papel,
            "recebe_devolucao": papel == "Reportado"}


def simular(params: dict) -> dict:
    _so_campos(params, {"caso", "decisao", "letras"})
    item = _achar(params["caso"])
    visao = _visao(item)
    if visao["estado"] != "ok":
        raise ErroDeRota(409, "caso_nao_consegui_ler")
    valor, letras = params["decisao"], params["letras"]
    if not isinstance(valor, str) or valor not in _VALORES_DECISAO:
        raise ErroDeRota(400, "decisao_invalida")
    if (not isinstance(letras, list) or not letras or not all(isinstance(x, str) for x in letras)
            or len(set(letras)) != len(letras)):
        raise ErroDeRota(400, "letras_invalidas")
    if any(x not in visao["letras"] for x in letras):
        raise ErroDeRota(400, "letra_invalida")
    escolhidas = sorted(letras)
    log.info("simulação caso=%s letras=%s decisao=%s", visao["caso"], "".join(escolhidas), valor)
    return {"caso": visao["caso"], "numero": visao["numero"], "executada": False,
            "decisao": _ROTULO_DECISAO[valor],
            "itens": [_o_que_faria(x, valor) for x in escolhidas],
            "aviso": AVISO_SIMULACAO, "quem_decide": AVISO_QUEM_DECIDE}


# ------------------------------------------------------------------ presença (só aviso)
def _nucleo_presenca():
    from toxigarga_core.history import presenca as nucleo       # só quando usada: a leitura dos casos não carrega a nuvem
    return nucleo


def presenca(params: dict) -> dict:
    """Uma batida no report do caso. Aviso vazio = a nuvem respondeu que não há mais ninguém."""
    _so_campos(params, {"caso"})
    item = _achar(params["caso"])
    opaco, numero = params["caso"], str(item.get("id", ""))
    nucleo = _nucleo_presenca()
    if not _NUMERO_REPORT.fullmatch(numero):                    # sem número de report: não chama
        return {"caso": opaco, "aviso": nucleo.INDISPONIVEL}
    with _trava_presenca:
        _presentes[opaco] = numero
    aviso = nucleo.bater(numero).aviso                          # fora da trava: a rede não segura as outras rotas
    with _trava_presenca:
        saiu = opaco not in _presentes
    if saiu:                                                    # fechou durante a batida: tira o que ela recolocou
        nucleo.sair(numero)
        return {"caso": opaco, "aviso": nucleo.INDISPONIVEL}
    return {"caso": opaco, "aviso": aviso}


def presenca_sair(params: dict) -> dict:
    """Melhor esforço. Não relê os reports: o caso pode já ter saído da revisão."""
    _so_campos(params, {"caso"})
    opaco = params["caso"]
    if not isinstance(opaco, str) or not _CASO.match(opaco):
        raise ErroDeRota(400, "caso_invalido")
    with _trava_presenca:
        numero = _presentes.pop(opaco, None)
    if numero is not None:
        _nucleo_presenca().sair(numero)
    return {"caso": opaco}


def encerrar(esperar: float = 3.0) -> None:
    """Ao fechar o app: tira as presenças que sobraram, sem passar de `esperar` segundos (o servidor vence o resto)."""
    with _trava_presenca:
        numeros = set(_presentes.values())
        _presentes.clear()
    if not numeros:
        return
    nucleo = _nucleo_presenca()
    saidas = [threading.Thread(target=nucleo.sair, args=(n,), daemon=True) for n in numeros]
    for t in saidas:
        t.start()
    limite = time.monotonic() + esperar
    for t in saidas:
        t.join(max(0.0, limite - time.monotonic()))


ROTAS_LER = {"casos": casos, "caso": caso, "simular": simular, "presenca": presenca, "presenca_sair": presenca_sair}
ROTAS_AGIR = {}      # passo 8b: nenhuma ação real aqui. O 8c entra em acoes_fluxo.py, depois da revisão do Cyber
