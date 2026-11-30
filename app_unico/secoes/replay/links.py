"""Abre no navegador padrão deste PC os links que o Replay oferecia: o perfil na GC e a planilha dos reports.

A tela não manda endereço: manda o ID do jogador, ou nada. O endereço é montado aqui e só sai para os dois destinos fixos.
"""
import re
import webbrowser

from app_unico.contrato import ErroDeRota

from . import escritas, motor
from .campos import RE_JOGADOR, RE_PARTIDA, RE_SEMANA, campos, ok, texto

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


RE_DRIVE = re.compile(r"https://drive\.google\.com/(?:file/d|drive/folders)/[A-Za-z0-9_-]{5,100}(?:/view)?")


def _prova_do_report(p):
    semana = texto(p["semana"], RE_SEMANA, "semana_invalida")
    jogador = texto(p["jogador"], RE_JOGADOR, "jogador_invalido")
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    for s in motor.ler("report").get("semanas", []):
        for j in s.get("jogadores", []) if s.get("nome") == semana else []:
            for x in j.get("partidas", []) if str(j.get("id")) == jogador else []:
                if str(x.get("id")) == partida:
                    return " ".join(str((x.get(c) or {}).get("prova") or "") for c in ("veredito", "rascunho"))
    return ""


def rota_abrir_drive(params):
    """O link de uma prova: o do envio que acabou de sair (`caso`) ou o do veredito/rascunho. A tela não manda endereço."""
    if isinstance(params, dict) and "caso" in params:
        p = campos(params, ("caso",))
        links_ = str(escritas.rota_andamento({"caso": p["caso"]}).get("link", ""))
    else:
        links_ = _prova_do_report(campos(params, ("semana", "jogador", "partida")))
    achado = next((u for u in links_.split() if RE_DRIVE.fullmatch(u)), "")
    if not achado:
        raise ErroDeRota(404, "sem_link")
    return _abrir(achado)


ROTAS_LOCAIS = {"abrir_perfil": rota_abrir_perfil, "abrir_planilha": rota_abrir_planilha, "abrir_drive": rota_abrir_drive}
