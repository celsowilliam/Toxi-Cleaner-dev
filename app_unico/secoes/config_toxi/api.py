"""Configurações do Toxi (F2): o limite de pontos por jogador do Devolver RP.

Guardado em `preferencias_user.json` deste PC (mesma chave `rp_limite` do Clássico, padrão 100, teto 10000).
- `ler` (token `ler`): só lê. Arquivo ausente = padrão. Arquivo ilegível = 503, nunca o padrão no lugar de erro.
- `salvar` (ROTAS_LOCAIS, token `ler`, sem chave): grava SÓ `rp_limite` e mantém as outras chaves do arquivo.
  Fora de 1..10000 = 400 `limite_invalido`, e o arquivo não muda. Arquivo ilegível = 503 e não sobrescreve.

Nada aqui fala com a GC, o EMAC ou a nuvem. Nenhum log leva o valor do limite nem dado de jogador.
"""
import json
import logging
import os
import re

from app_unico.contrato import ErroDeRota
from modulos.toxi.caminhos import raiz_dados

log = logging.getLogger("app_unico.config_toxi")

ARQUIVO = "preferencias_user.json"
CHAVE = "rp_limite"
PADRAO = 100
TETO = 10000


def _caminho() -> str:
    return os.path.join(raiz_dados(), ARQUIVO)


def _ler_arquivo() -> dict:
    """Conteúdo do arquivo. Ausente = {}. Ilegível ou que não é objeto = 503 (não sobrescreve o que não entendeu)."""
    caminho = _caminho()
    if not os.path.isfile(caminho):
        return {}
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        log.warning("preferências ilegíveis (%s)", "arquivo")
        raise ErroDeRota(503, "nao_consegui_ler") from None
    if not isinstance(dados, dict):
        raise ErroDeRota(503, "nao_consegui_ler")
    return dados


def _so_campos(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def ler(params: dict) -> dict:
    _so_campos(params, set())
    bruto = _ler_arquivo().get(CHAVE, PADRAO)
    valor = _do_arquivo(bruto)
    if valor is None:                                    # lixo na chave: mostra o erro, nunca o padrão
        raise ErroDeRota(503, "nao_consegui_ler")
    return {"rp_limite": valor, "padrao": PADRAO, "teto": TETO}


def _do_arquivo(bruto):
    """Valor da chave como o Clássico grava: número, ou texto só com dígitos ("100", que a tela salva assim). Outra
    coisa = None. Fora de 1..10000 = None."""
    if type(bruto) is str and re.fullmatch(r"[0-9]{1,5}", bruto):
        bruto = int(bruto)
    return bruto if _valido(bruto) else None


def _valido(valor) -> bool:
    return type(valor) is int and 1 <= valor <= TETO          # bool e float ficam de fora


def salvar(params: dict) -> dict:
    _so_campos(params, {CHAVE})
    valor = params[CHAVE]
    if not _valido(valor):
        raise ErroDeRota(400, "limite_invalido")
    dados = _ler_arquivo()
    dados[CHAVE] = valor
    _gravar(dados)
    return {"rp_limite": valor}


def _gravar(dados: dict) -> None:
    """Escrita atômica: grava ao lado e troca. Se falhar, o arquivo antigo continua inteiro."""
    caminho = _caminho()
    tmp = caminho + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        os.replace(tmp, caminho)
    except OSError:
        log.warning("não gravei as preferências (%s)", "OSError")
        raise ErroDeRota(503, "nao_consegui_gravar") from None


ROTAS_LER = {"ler": ler}
ROTAS_AGIR = {}                          # nenhuma ação real: é config local
ROTAS_LOCAIS = {"salvar": salvar}
