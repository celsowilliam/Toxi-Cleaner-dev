"""Configurações do Garga (F8) e a escolha da planilha (F7): preferências, pasta dos logs e conexão com a equipe.

- `ler` (token `ler`): só lê. Preferências ilegíveis = 503, nunca o padrão no lugar de erro.
- `salvar` (ROTAS_LOCAIS): grava só `invisivel` (Modo Fantasma), `admin_id` e `planilha` no mesmo arquivo cifrado do
  Garga antigo, mantendo as outras chaves. Arquivo ilegível = 503 e não sobrescreve.
- `abrir_logs` (ROTAS_LOCAIS): abre no Explorer a pasta fixa do `garga_system.log`. A tela não manda caminho.
- `equipe_conectar` / `equipe_desconectar` (ROTAS_LOCAIS): o mesmo pareamento do Clássico. Conectar valida o código no
  servidor da equipe e só então grava no cofre do Windows; desconectar só apaga deste PC.

Nada aqui fala com a GC, o EMAC ou a planilha. O código da equipe nunca volta na resposta nem vai para log.
"""
import logging
import os
import re
import threading

from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import registros
from modulos.garga import core
from toxigarga_core.cofre import pareamento
from toxigarga_core.history import conexao

log = logging.getLogger("app_unico.config_garga")

CHAVES = {"invisivel", "admin_id", "planilha"}
INVISIVEL_PADRAO = True                 # o Modo Fantasma do Garga antigo abre ligado
MAX_CODIGO = 2000
_trava = threading.Lock()
_abrir = None                           # teste troca; None = `os.startfile` (só Windows)


def _erro(codigo: str, status: int = 400):
    raise ErroDeRota(status, codigo)


def _campos(params, obrigatorios: set) -> dict:
    if not isinstance(params, dict) or set(params) != obrigatorios:
        _erro("campos_invalidos")
    return params


def _prefs() -> dict:
    return registros._ler(core.LOCAL_PREFS_FILE, {})


def _equipe() -> dict:
    """{conectada, gcid, nome}. Cofre que não abre = 503: "não conectado" levaria a digitar o código de novo."""
    try:
        cfg = pareamento.carregar()
    except Exception as erro:
        log.warning("cofre indisponível (%s)", type(erro).__name__)
        _erro("nao_consegui_ler", 503)
    if cfg is None:
        return {"conectada": False, "gcid": "", "nome": ""}
    return {"conectada": True, "gcid": cfg.gcid, "nome": cfg.nome}


def _visao(prefs: dict) -> dict:
    planilha = str(prefs.get("planilha", ""))
    invisivel = prefs.get("invisivel", INVISIVEL_PADRAO)
    return {"invisivel": invisivel if isinstance(invisivel, bool) else INVISIVEL_PADRAO,
            "admin_id": str(prefs.get("admin_id", "")).strip(), "planilhas": list(registros.PLANILHAS),
            "planilha": planilha if planilha in registros.PLANILHAS else registros.PLANILHAS[0]}


def ler(params: dict) -> dict:
    _campos(params, set())
    return {**_visao(_prefs()), "equipe": _equipe()}


def salvar(params: dict) -> dict:
    if not isinstance(params, dict) or not params or set(params) - CHAVES:
        _erro("campos_invalidos")
    if "invisivel" in params and not isinstance(params["invisivel"], bool):
        _erro("campo_invalido")
    if "admin_id" in params and (not isinstance(params["admin_id"], str)
                                 or not re.fullmatch(r"[1-9][0-9]{0,11}", params["admin_id"])):
        _erro("admin_invalido")
    if "planilha" in params and params["planilha"] not in registros.PLANILHAS:
        _erro("planilha_invalida")
    with _trava:
        dados = {**_prefs(), **params}
        try:
            core.save_local_prefs(dados)
            gravado = _prefs()
        except ErroDeRota:
            raise
        except Exception as erro:
            log.warning("não gravei as preferências (%s)", type(erro).__name__)
            _erro("nao_consegui_gravar", 503)
        if any(gravado.get(k) != v for k, v in params.items()):         # o salvar antigo falha calado
            _erro("nao_consegui_gravar", 503)
    return _visao(gravado)


def abrir_logs(params: dict) -> dict:
    _campos(params, set())
    pasta = os.path.dirname(core.LOG_PATH)
    try:
        os.makedirs(pasta, exist_ok=True)
        (_abrir or os.startfile)(pasta)
    except Exception as erro:
        log.warning("não abri a pasta dos logs (%s)", type(erro).__name__)
        _erro("nao_consegui_abrir", 503)
    return {"aberta": True}


def equipe_conectar(params: dict) -> dict:
    """`codigo` vazio = manter o código já guardado e trocar só o GCID e o nome, como no Clássico."""
    _campos(params, {"codigo", "gcid", "nome"})
    codigo, gcid, nome = (params[k] for k in ("codigo", "gcid", "nome"))
    if not all(isinstance(v, str) for v in (codigo, gcid, nome)) or len(codigo) > MAX_CODIGO:
        _erro("campo_invalido")
    try:
        gcid, nome = pareamento.validar_identidade(gcid, nome)
    except pareamento.ErroPareamento:
        _erro("identidade_invalida")
    try:
        texto = codigo.strip()
        if not texto:
            atual = pareamento.carregar()
            if atual is None:
                _erro("codigo_vazio")
            texto = pareamento.montar_string(atual.url, atual.chave, atual.codigo)
        pareamento.parear(texto, gcid, nome)
    except ErroDeRota:
        raise
    except pareamento.ErroFormatoCodigo:
        _erro("codigo_invalido")
    except pareamento.ErroServidorNaoConfigurado:
        _erro("servidor_nao_configurado", 409)
    except pareamento.ErroSemInternet:
        _erro("sem_internet", 503)
    except pareamento.ErroPareamento:
        _erro("codigo_recusado", 409)
    except Exception as erro:
        log.warning("não conectei à equipe (%s)", type(erro).__name__)
        _erro("nao_consegui_conectar", 503)
    conexao.notificar_mudanca()
    return {"equipe": _equipe()}


def equipe_desconectar(params: dict) -> dict:
    _campos(params, {"confirmar"})
    if params["confirmar"] is not True:
        _erro("confirmacao_ausente")
    try:
        pareamento.desparear()
    except Exception as erro:
        log.warning("não desconectei (%s)", type(erro).__name__)
        _erro("nao_consegui_gravar", 503)
    conexao.notificar_mudanca()
    return {"equipe": _equipe()}


ROTAS_LER = {"ler": ler}
ROTAS_AGIR = {}                          # nenhuma ação real na GC, no EMAC ou na planilha
ROTAS_LOCAIS = {"salvar": salvar, "abrir_logs": abrir_logs, "equipe_conectar": equipe_conectar,
                "equipe_desconectar": equipe_desconectar}
