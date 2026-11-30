"""Abre no navegador padrão deste PC os links que o Replay oferecia: o perfil na GC e a planilha dos reports.

A tela não manda endereço: manda o ID do jogador, ou nada. O endereço é montado aqui e só sai para os dois destinos fixos.
"""
import re
import webbrowser

from app_unico.contrato import ErroDeRota

from . import motor
from .campos import RE_JOGADOR, campos, ok, texto

PERFIL = "https://gamersclub.com.br/player/{}"
RE_PLANILHA = re.compile(r"https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]{10,100}(?:/edit)?(?:[?#]gid=[0-9]{1,20})?")


def _abrir(url):
    if not webbrowser.open(url):
        raise ErroDeRota(502, "navegador_nao_abriu")
    return ok()


def rota_abrir_perfil(params):
    p = campos(params, ("jogador",))
    return _abrir(PERFIL.format(texto(p["jogador"], RE_JOGADOR, "jogador_invalido")))


def rota_abrir_planilha(params):
    campos(params, ())
    url = str(motor.ler("report").get("planilha") or "")
    if not RE_PLANILHA.fullmatch(url):
        raise ErroDeRota(502, "planilha_desconhecida")
    return _abrir(url)


ROTAS_LOCAIS = {"abrir_perfil": rota_abrir_perfil, "abrir_planilha": rota_abrir_planilha}
