"""Alertas: catálogo de textos, nome do arquivo do print e falha da captura (sem navegador: página falsa)."""
import os
import queue
import re
import struct
import threading
import zlib

import pytest

from modulos.garga import core
from modulos.garga.alertas import ALERTAS, ROTULOS_OBSERVACAO

CATALOGO = r"C:\Users\celso\Documents\backup_toxibot\catalogo_alertas_celso.txt"
TEXTO = "Olá! Tudo bem?\n\nLinha dois."


# ------------------------------------------------------------------ catálogo de textos
def test_catalogo_tem_13_modelos_com_chave_unica_e_rotulo():
    chaves = [a["chave"] for a in ALERTAS]
    assert len(chaves) == 13 and len(set(chaves)) == 13
    assert set(chaves) == set(ROTULOS_OBSERVACAO)
    assert all(a["assunto"].strip() and a["texto"].strip() and a["nome"].strip() for a in ALERTAS)


@pytest.mark.skipif(not os.path.exists(CATALOGO), reason="catálogo do Celso não está neste PC")
def test_textos_sao_exatamente_os_do_catalogo_do_celso():
    bruto = open(CATALOGO, encoding="utf-8").read().replace("\r\n", "\n")
    blocos = re.split(r"\n---\n", bruto.split("\n\n", 1)[1])
    catalogo = [(b.strip("\n").partition("\n")[0].strip(), b.strip("\n").partition("\n")[2].strip("\n")) for b in blocos]
    assert len(catalogo) == len(ALERTAS)
    for (titulo, corpo), a in zip(catalogo, ALERTAS):
        assert a["texto"].strip("\n") == corpo, titulo


# ------------------------------------------------------------------ nome do arquivo
def test_nome_do_arquivo_do_print():
    from datetime import datetime
    assert core.nome_arquivo_print("2512789", datetime(2026, 10, 23, 3, 0, 7)) == "2512789_20261023_030007.png"
    assert re.fullmatch(r"\d+_\d{8}_\d{6}\.png", core.nome_arquivo_print("464490"))


# ------------------------------------------------------------------ página falsa
def _png(largura, altura, preencher=20000):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", os.urandom(preencher)) + chunk(b"IEND", b"")


class _Locator:
    def __init__(self, pag):
        self.pag = pag
        self.first = self

    def wait_for(self, **kw):
        if not self.pag.visivel:
            raise TimeoutError("não visível")

    def bounding_box(self):
        return dict(self.pag.caixa)

    def screenshot(self, path, **kw):
        if self.pag.erro_screenshot:
            raise RuntimeError("falhou")
        with open(path, "wb") as f:
            f.write(self.pag.png)


class _Pagina:
    def __init__(self, tmp, valor=TEXTO, assunto="Alerta", visivel=True, png=None, erro_screenshot=False,
                 caixa=None):
        self.valor, self.assunto, self.visivel = valor, assunto, visivel
        self.png = png if png is not None else _png(512, 665)
        self.erro_screenshot = erro_screenshot
        self.caixa = caixa or {"x": 10, "y": 10, "width": 512, "height": 665}
        self.context = self
        self.chamadas = []

    def new_cdp_session(self, _):
        raise RuntimeError("sem CDP")

    def evaluate(self, js, *a):
        self.chamadas.append(js[:30])
        if "value" in js and "subject" in js:
            return [self.valor, self.assunto]
        return 0

    def locator(self, _):
        return _Locator(self)

    def wait_for_timeout(self, _):
        pass


def _capturar(tmp_path, **kw):
    pag = _Pagina(tmp_path, **kw)
    caminho = str(tmp_path / "p.png")
    core.preparar_e_capturar_modal(pag, caminho, TEXTO, "Alerta")
    return pag, caminho


def test_captura_ok(tmp_path):
    pag, caminho = _capturar(tmp_path)
    assert os.path.getsize(caminho) > core.PRINT_TAMANHO_MIN_BYTES
    assert core._dimensoes_png(caminho) == (512, 665)
    assert any("overflow" in c or "textarea" in c or "scrollHeight" in c or "=>" in c for c in pag.chamadas)


def test_captura_aceita_quebra_de_linha_do_windows(tmp_path):
    _capturar(tmp_path, valor=TEXTO.replace("\n", "\r\n"))


@pytest.mark.parametrize("kw,trecho", [
    ({"visivel": False}, "não está visível"),
    ({"valor": "outro texto"}, "texto do alerta"),
    ({"valor": None}, "texto do alerta"),
    ({"assunto": "Outro"}, "assunto"),
    ({"erro_screenshot": True}, "captura falhou"),
    ({"png": _png(512, 665, 100)}, "vazio ou pequeno"),
    ({"png": _png(512, 300)}, "cortado"),
    ({"png": b"x" * 30000}, "cortado"),
    ({"caixa": {"x": 0, "y": 0, "width": 50, "height": 50}}, "pequeno demais"),
])
def test_captura_falha_com_erro_claro(tmp_path, kw, trecho):
    with pytest.raises(core.ErroCaptura) as e:
        _capturar(tmp_path, **kw)
    assert trecho in str(e.value)


# ------------------------------------------------------------------ não envia sem print
def test_alerta_nao_e_enviado_se_o_print_falhar(monkeypatch):
    enf = core.GargaEnforcer(core.MODO_ALERTA, "", ["2512789"], "", "", "", "", False, queue.Queue(), threading.Event(),
                             True, toxicidade={"nome": "x", "obs": "x", "assunto": "A", "texto": TEXTO})
    cliques = []
    monkeypatch.setattr(enf, "_ir_para", lambda *a, **k: None)
    monkeypatch.setattr(core, "_preencher", lambda *a, **k: None)
    monkeypatch.setattr(core, "_clicar", lambda loc: cliques.append(loc))

    def falha(*a, **k):
        raise core.ErroCaptura("o print saiu cortado")
    monkeypatch.setattr(core, "preparar_e_capturar_modal", falha)

    class Loc:
        first = None
        def __init__(self):
            self.first = self
        def wait_for(self, **k):
            pass

    class Pag:
        def locator(self, _):
            return Loc()

    acao = {"tipo": "mensagem", "nome": "x", "obs": "x", "assunto": "A", "texto": TEXTO}
    with pytest.raises(RuntimeError) as e:
        enf._enviar_mensagem(Pag(), "2512789", acao)
    assert "NÃO enviado" in str(e.value) and "cortado" in str(e.value)
    assert len(cliques) == 1      # só o envelope; o botão Enviar nunca foi clicado

def test_denuncia_bem_sucedida_tem_titulo_proprio_e_alertas_seguem_iguais():
    por_chave = {a["chave"]: a["assunto"] for a in ALERTAS}
    assert por_chave["denuncia_ok"] == "Denúncia bem-sucedida"
    assert por_chave["denuncia_ok_smurfs"] == "Denúncia bem-sucedida"
    outros = [v for k, v in por_chave.items() if not k.startswith("denuncia_ok")]
    assert outros and all(v == "Alerta - Regras de conduta" for v in outros)
