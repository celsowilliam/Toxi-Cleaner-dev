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


def _classe(link):
    return evidence.classe_link(link, BRANCA)


@pytest.mark.parametrize("link", [
    "http://192.168.0.9/video", "http://[::1]/a", "http://3232235529/a", "grabify.link/x", "https://iplogger.org/x",
    "https://site.exemplo/prova.exe", "https://site.exemplo/a.exe;x", "https://site.exemplo/a.EXE%3F",
    "https://site.exemplo/baixar?arquivo=prova.scr", "https://stearncommunity.com/x", "https://steam-community.net/x",
    "https://disc0rd-nitro.com/x", "https://gamersclub.xyz/x",
    "https://xn--stemcommunity-abc.com/x",
    "https://steamcommunity.com@mal.exemplo/x", "https://mal.exemplo\\@drive.google.com/x",
])
def test_so_o_certo_e_perigoso_invalida_e_notifica(link):
    assert _classe(link) == "perigoso"
    assert _status(link) == "invalido" and evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


@pytest.mark.parametrize("link", [
    "https://bit.ly/abc", "https://t.co/x", "https://tinyurl.com/x", "https://steamcharts.com/app/730", "https://steamladder.com/x", "https://xgamesclub.com/x",
    "https://www.dropbox.com/s/1/video.zip", "https://site.exemplo/p.rar", "https://site.exemplo/app.js",
    "https://cdn.discordapp.com/a/b/c.exe", "https://yout0be.com/x", "https://drive-google.com/x", "https://imgur.co/x",
    "https://lightshot.com.ru/x", "https://steamcommunnity.exemplo/x", "https://gamersclub.suporte.exemplo/x",
    "https://youtube.com/redirect?q=https://grabify.link/x", "https://youtube.com/redirect?q=https%3A%2F%2Fmal.exemplo",
    "https://steamcommunity.com/linkfilter/?url=http://mal.exemplo", "https://youtu.be/1?next=//mal.exemplo",
    "https://youtu.be/1?u=mal.exemplo/x",
])
def test_na_duvida_e_revisao_sem_notificar(link):
    assert _classe(link) == "suspeito"
    assert _status(link) == "ambiguo" and not evidence.sem_prova_ou_so_demo(link + " demo", BRANCA, NEGRA)


@pytest.mark.parametrize("link", [
    "https://www.youtube.com/watch?v=1&t=1m30s", "https://youtu.be/1", "youtu.be/1", "https://drive.google.com/file/d/1",
    "https://i.imgur.com/a.png", "https://medal.tv/x", "https://streamable.com/x", "https://clips.twitch.tv/x",
    "https://gyazo.com/x", "https://prnt.sc/x", "https://vm.tiktok.com/x", "https://steamcommunity.com/sharedfiles/1",
    "https://cdn.discordapp.com/a/b.png?ex=65a&is=65b&hm=0f", "https://ibb.co/x.",
])
def test_confiavel_passa_e_nao_notifica(link):
    assert _classe(link) == "confiavel"
    assert _status(link) == "valido" and not evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


@pytest.mark.parametrize("link", [
    "https://site.exemplo/video", "https://meuvideo.exemplo/?u=youtube.com", "https://s.team/p/abc",
    "https://steamdb.info/app", "https://www.google.com.br/x", "https://discord.js.org/x", "https://discord.co/x",
])  # link da própria GC saiu daqui em 10/12: agora é não-prova (tests/toxi/test_prova_so_demo_gc.py)
def test_desconhecido_vai_para_revisao_e_nao_notifica(link):
    assert _classe(link) == "desconhecido"
    assert _status(link) == "ambiguo" and not evidence.sem_prova_ou_so_demo(link, BRANCA, NEGRA)


def test_misturas_ficam_para_o_staff():
    assert _status("https://youtube.com/watch?v=1 grabify.link/abc") == "ambiguo"      # sem https:// não escapa
    assert _status("https://grabify.link/x https://site.exemplo/y") == "ambiguo"
    assert _status("https://youtu.be/1 https://imgur.co/x") == "ambiguo"
    assert _status("https://grabify.link/x gamersclub.com.br/player/1") == "invalido"
    assert _status("https://gamersclub.com.br/player/1") == "invalido" and _status("sem link") == "invalido"


def test_app_so_abre_site_confiavel(monkeypatch):
    abertos = []
    monkeypatch.setattr(vivo, "_abrir_url", lambda u: abertos.append(u) or True)
    monkeypatch.setitem(vivo._provas, "c_x", ["https://bit.ly/x", "https://site.exemplo/y", "https://imgur.co/x",
                                              "https://youtu.be/1"])
    for i in range(3):
        with pytest.raises(ErroDeRota) as e:
            vivo.abrir_prova({"caso": "c_x", "indice": i})
        assert e.value.codigo == "link_nao_confiavel"
    assert abertos == [] and vivo.abrir_prova({"caso": "c_x", "indice": 3}) == {"aberto": True}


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


def test_item_recusado_nao_trava_o_lote_e_conclusao_nova_nao_some(monkeypatch):
    from toxigarga_core.history.equipe import ErroEquipe
    monkeypatch.setattr(conclusoes, "sincronizar_ao_fundo", lambda forcar=False: None)
    conclusoes.registrar("1", "Inválido", "", "Ana")
    conclusoes.registrar("2", "Inválido", "", "Ana")

    class Recusa(Equipe):
        def registrar_conclusoes(self, itens):
            if any(i["report_id"] == "1" for i in itens):
                raise ErroEquipe("formato_invalido")
            self.enviadas += itens
            conclusoes.registrar("2", "Cartão 1", "A: C1", "Ana")        # concluído de novo durante o envio

    equipe = Recusa()
    monkeypatch.setattr(conclusoes, "_criar_cliente", lambda: equipe)
    conclusoes.sincronizar()
    assert [i["report_id"] for i in equipe.enviadas] == ["2"]
    guardado = conclusoes._ler()
    assert guardado["1"]["enviada"] and not guardado["2"]["enviada"]
