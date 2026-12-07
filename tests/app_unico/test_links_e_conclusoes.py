"""Decisões 24 e 25 (07/12): classe do link da prova e a conclusão compartilhada. Nada aqui fala com site ou nuvem."""
import json

import pytest

from app_unico import acoes_fluxo, caminho_novo, caminho_resultado, conclusoes, guardados
from app_unico.contrato import ErroDeRota
from app_unico.secoes.report_vivo import api as vivo
from modulos.toxi.bot import evidence

BRANCA = ["youtube.com", "ibb.co"]
NEGRA = ["gamersclub.com.br/player", "steamcommunity.com"]


def _status(texto):
    return evidence.classificar_links(texto, BRANCA, NEGRA)["status"]


@pytest.mark.parametrize("link", [
    "http://192.168.0.9/video", "http://[::1]/a", "http://3232235529/a", "https://bit.ly/abc", "https://tinyurl.com/x",
    "https://site.exemplo/prova.exe", "https://site.exemplo/p.ZIP", "https://cdn.discordapp.com/a/b/c.rar?x=1",
    "https://site.exemplo/baixar?arquivo=prova.scr", "https://steamcommunnity.exemplo/x", "https://stearncommunity.com/x",
    "https://steam-community.exemplo/x", "https://disc0rd-nitro.com/x", "https://gamersclub.suporte.exemplo/x",
    "https://xn--stemcommunity-abc.com/x", "https://stéam.com/x", "https://steamcommunity.com@mal.exemplo/x",
    "https://mal.exemplo\\@drive.google.com/x",
])
def test_perigoso_invalida_notifica_e_nunca_conta_como_confiavel(link):
    r = evidence.classificar_links(link, BRANCA, NEGRA)
    assert r["status"] == "invalido" and r["perigoso"]
    assert evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


@pytest.mark.parametrize("link", [
    "https://www.youtube.com/watch?v=1", "https://youtu.be/1", "https://drive.google.com/file/d/1", "https://i.imgur.com/a.png",
    "https://medal.tv/x", "https://streamable.com/x", "https://clips.twitch.tv/x", "https://gyazo.com/x", "https://prnt.sc/x",
    "https://vm.tiktok.com/x", "https://steamcommunity.com/sharedfiles/1", "https://cdn.discordapp.com/a/b.png",
    "https://ibb.co/x.",
])
def test_confiavel_passa_e_nao_notifica(link):
    assert _status(link) == "valido" and not evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


@pytest.mark.parametrize("link", [
    "https://site.exemplo/video", "https://meuyoutube.com.exemplo/x", "https://mal.exemplo/?u=youtube.com",
    "https://steamdb.info/app",
])
def test_desconhecido_vai_para_revisao_e_nao_notifica(link):
    assert _status(link) == "ambiguo" and not evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


def test_perigoso_junto_de_confiavel_fica_para_o_staff():
    assert _status("https://youtu.be/1 https://bit.ly/x") == "ambiguo"
    assert _status("https://bit.ly/x https://site.exemplo/y") == "invalido"
    assert _status("https://gamersclub.com.br/player/1") == "invalido" and _status("sem link") == "invalido"


def test_app_nao_abre_link_perigoso(monkeypatch):
    abertos = []
    monkeypatch.setattr(vivo, "_abrir_url", lambda u: abertos.append(u) or True)
    monkeypatch.setitem(vivo._provas, "c_x", ["https://bit.ly/x", "https://youtu.be/1"])
    with pytest.raises(ErroDeRota) as e:
        vivo.abrir_prova({"caso": "c_x", "indice": 0})
    assert e.value.codigo == "link_perigoso" and abertos == []
    assert vivo.abrir_prova({"caso": "c_x", "indice": 1}) == {"aberto": True}


class Equipe:
    def __init__(self, linhas=(), falha=None):
        self.enviadas, self.linhas, self.falha = [], list(linhas), falha

    def registrar_conclusoes(self, itens):
        if self.falha:
            raise self.falha
        self.enviadas += itens

    def ler_conclusoes(self, dias):
        return self.linhas


def test_sem_a_tabela_fica_local_e_envia_depois(monkeypatch):
    monkeypatch.setattr(conclusoes, "sincronizar_ao_fundo", lambda forcar=False: None)
    guardados.guardar("123", {"report_id_pagina": "123", "jogadores": [{"id": "1"}]})
    conclusoes.registrar("123", "Cartão 2", "A: C2", "Ana")
    assert guardados.ler("123") is None
    monkeypatch.setattr(conclusoes, "_criar_cliente", lambda: Equipe(falha=RuntimeError("HTTP 404")))
    conclusoes.sincronizar()
    assert conclusoes.de(["123"])["123"]["punicao"] == "A: C2"
    equipe = Equipe([{"report_id": "456", "resultado": "Inválido", "punicao": "", "por": "Bia", "quando": conclusoes._agora()},
                     {"report_id": "789", "resultado": "x", "punicao": "Fulano: C1", "por": "B", "quando": conclusoes._agora()}])
    monkeypatch.setattr(conclusoes, "_criar_cliente", lambda: equipe)
    conclusoes.sincronizar()
    assert [i["report_id"] for i in equipe.enviadas] == ["123"]
    assert set(equipe.enviadas[0]) == {"report_id", "resultado", "punicao", "concluido_em"}
    assert set(conclusoes.de(["123", "456", "789"])) == {"123", "456"}       # punição fora do formato não entra
    conclusoes.sincronizar()
    assert len(equipe.enviadas) == 1


def test_conclusao_nao_leva_nome_nem_id_de_jogador(monkeypatch):
    monkeypatch.setattr(conclusoes, "sincronizar_ao_fundo", lambda forcar=False: None)
    pedido = acoes_fluxo.Pedido("55", {"A": "7000001", "B": "7000002", "R": "7000009"}, {}, 0)
    dados = {"staff": "Ana", "motivo_id": "1", "prova": "", "descricao": "texto", "alerta": "x", "motivo_ban": ""}
    caminho_novo.ao_concluir(pedido, {"A": "2", "B": "alerta"}, dados)
    gravado = conclusoes.de(["55"])["55"]
    assert gravado["punicao"] == "A: C2; B: Alerta" and "700000" not in json.dumps(gravado)
    caminho_resultado.ao_concluir(acoes_fluxo.Pedido("56", {}, {}, 0), "invalido", {"staff": "Ana", "obs": ""})
    assert conclusoes.de(["56"])["56"]["resultado"] == "Inválido"
    assert caminho_novo.CAMINHO.ao_concluir and caminho_resultado.CAMINHO.ao_concluir
