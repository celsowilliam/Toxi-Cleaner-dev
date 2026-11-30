"""Trava "já resolvido". Textos montados pela descrição dos prints do Celso (29/11), anonimizados; não são captura
da página."""
from pathlib import Path

import pytest

from toxigarga_core.acoes import resolvido as r

TOPO = ["ANALISANDO REPORT ID: 9000200", "Provas", "https://exemplo.invalid/prova", "Descrição do Report", "texto",
        "Jogadores reportados"]
FORM = ["Resultado da analise:", "", "Inválido", "Banido", "Cartão 3", "Comentários da Staff:", "", "Salvar"]


def bloco(valor="Inválido", comentario="Staff - Inválido"):
    return ["Resultado do Report:", "Comentários da Staff:", "Resultado:", valor, "Comentário:", comentario]


def pagina(*partes):
    return "\n".join(TOPO + [l for p in partes for l in p] + FORM)


@pytest.mark.parametrize("valor", ["Inválido", "Banido", "Cartão 3", "qualquer outro valor"])
def test_bloco_com_resultado_e_resolvido_mesmo_com_o_formulario_embaixo(valor):
    assert r.situacao(pagina(bloco(valor)), "9000200") == r.RESOLVIDO


@pytest.mark.parametrize("linhas", [
    ["Resultado do Report:", "Comentários da Staff:", "Resultado: Banido", "Comentário: C"],
    ["Resultado do Report:", "Resultado: Cartão 3"],
    ["Resultado:", "Banido"],                                              # título do bloco mudou
])
def test_outras_formas_de_resolvido(linhas):
    assert r.situacao(pagina(linhas), "9000200") == r.RESOLVIDO


PENDENTE_DO_PRINT = (Path(__file__).parent / "fixtures" / "report_pendente.txt").read_text(encoding="utf-8")


def test_pendente_do_print():
    assert r.situacao(PENDENTE_DO_PRINT, "9000200") == r.PENDENTE
    r.exigir_pendente(lambda: PENDENTE_DO_PRINT, "9000200", lambda s: None)


@pytest.mark.parametrize("velho,novo", [
    ("Resultado da analise:", "Resultado do Report:\nResultado da analise:"),     # título sozinho (bloco chegando)
    ("Resultado da analise:", ""),                                               # página não terminou de carregar
    ("REPORT ID: 9000200", "REPORT ID: 9000201"),
])
def test_pendente_do_print_alterado_para(velho, novo):
    assert velho in PENDENTE_DO_PRINT
    assert r.situacao(PENDENTE_DO_PRINT.replace(velho, novo), "9000200") == r.DUVIDA


def test_pendente_sem_o_bloco():
    assert r.situacao(pagina(), "9000200") == r.PENDENTE


@pytest.mark.parametrize("linhas", [
    ["Resultado do Report:", "Comentários da Staff:", "Resultado:", "Comentário:", ""],
    ["Resultado do Report:", "Resultado:", "", "Comentário:"],
    ["Resultado do Report:", "Resultado: Comentário:"],
    ["Resultado do Report:", "Resultado:"],                                 # logo acima do formulário
])
def test_titulo_do_bloco_sem_valor_nao_e_pendente(linhas):
    assert r.situacao(pagina(linhas), "9000200") == r.DUVIDA


@pytest.mark.parametrize("texto,report", [
    (None, "9000200"), ("", "9000200"), (b"x", "9000200"),
    (pagina(), "9000201"),                                                  # cabeçalho de outro report
    (pagina(), ""), (pagina(), "abc"),
    ("\n".join(TOPO[1:] + FORM), "9000200"),                                # sem cabeçalho
    ("\n".join(TOPO), "9000200"),                                           # página pela metade, sem formulário
    (pagina(["ANALISANDO REPORT ID: 999"]), "9000200"),                     # dois números
    (pagina(["Resultado do Report:", "Comentários da Staff:"]), "9000200"),  # bloco sem o rótulo
    ("Entrar\nSign in", "9000200"),                                         # login caído
])
def test_duvida(texto, report):
    assert r.situacao(texto, report) == r.DUVIDA


def _leitor(*textos):
    fila, lidas, esperas = list(textos), [], []

    def ler():
        lidas.append(1)
        t = fila.pop(0) if len(fila) > 1 else fila[0]
        if isinstance(t, Exception):
            raise t
        return t

    return ler, lidas, esperas


def test_libera_so_com_duas_leituras_pendentes():
    ler, lidas, esperas = _leitor(pagina())
    r.exigir_pendente(ler, "9000200", esperas.append)
    assert len(lidas) == 2 and esperas == [r.PAUSA_SEG]


def test_bloco_que_aparece_depois_do_resto_para():
    ler, lidas, esperas = _leitor(pagina(), pagina(bloco()))
    with pytest.raises(r.NaoPendente) as e:
        r.exigir_pendente(ler, "9000200", esperas.append)
    assert e.value.motivo == r.RESOLVIDO and len(lidas) == 2


def test_pagina_que_demora_a_carregar_ainda_libera():
    ler, lidas, esperas = _leitor("", RuntimeError("carregando"), pagina(), pagina())
    r.exigir_pendente(ler, "9000200", esperas.append)
    assert len(lidas) == 4


@pytest.mark.parametrize("textos", [[""], [OSError("tempo esgotado")], [pagina(), "", pagina(), ""] ])
def test_ilegivel_ou_instavel_para_como_duvida(textos):
    fila = textos * r.LEITURAS_MAX
    with pytest.raises(r.NaoPendente) as e:
        r.exigir_pendente(_leitor(*fila)[0], "9000200", lambda s: None)
    assert e.value.motivo == r.DUVIDA


def test_mensagem_sem_dado_da_pagina():
    with pytest.raises(r.NaoPendente) as e:
        r.exigir_pendente(_leitor(pagina(bloco("Banido", "texto do staff 123456")))[0], "9000200", lambda s: None)
    assert str(e.value) == r.MENSAGENS[r.RESOLVIDO] and "123456" not in str(e.value) and "9000200" not in str(e.value)
