"""Garga > Registros no app novo: mesmos números da tela antiga, e arquivo ilegível nunca vira zero. Dados falsos."""
from datetime import datetime

import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import registros as r
from modulos.garga import core, security
from modulos.garga import main as antigo

AGORA = datetime(2026, 11, 30, 15, 0, 0)


def item(i, tipo, status, data="30/11/2026 14:00:00", **k):
    return {"id": str(i), "tipo": tipo, "status": status, "data": data, **k}


HISTORICO = [
    item(1, "Toxicidade", "Punida", "29/11/2026 10:00:00", nivel="2"),
    item(2, "Toxicidade", "Punida", nivel="3", prova="https://x/p"),
    item(3, "Toxicidade", "Banida", nivel="ban", prova="javascript:alert(1)"),
    item(4, "Alerta", "Enviado"), item(5, "Toxicidade", "Punida"),
    item(6, "Smurf", "Banida"), item(7, "Principal", "Punida"),
]


@pytest.fixture(autouse=True)
def pasta(monkeypatch, tmp_path):
    dados = tmp_path / "dados"
    dados.mkdir()
    monkeypatch.setattr(core, "APP_DIR", str(dados))
    for nome, arquivo in (("LOCAL_DATA_FILE", "d.json"), ("LOCAL_PREFS_FILE", "p.json"),
                          ("LOCAL_HISTORY_FILE", "h.json"), ("LOG_PATH", "g.log")):
        monkeypatch.setattr(core, nome, str(dados / arquivo))
    monkeypatch.setattr(r, "_agora", lambda: AGORA)
    monkeypatch.setattr(r, "_INICIO", datetime(2026, 11, 30, 13, 0, 0))
    return dados


def gravar(caminho, dados):
    assert security.salvar_criptografado(caminho, dados, core.APP_DIR)


def test_mesmas_listas_da_tela_antiga():
    assert r.PLANILHAS == antigo.PLANILHAS and r.GRUPO_TOXICIDADE == antigo.GRUPO_TOXICIDADE
    assert r.resumo_toxicidade(HISTORICO, AGORA) == antigo.resumo_toxicidade(HISTORICO, AGORA)
    for n in ("1", "5", "ban", "9"):
        assert r.rotulo_nivel(n) == antigo.GargaApp._rotulo_nivel_registro(None, n)


def test_pc_novo_sem_arquivos_vem_vazio():
    s = r.registros({})
    assert s["placar"] is None and s["smurf"]["links"] == [] and s["toxicidade"]["resumo"]["punidos"] == 0


def test_placar_links_e_sessao():
    gravar(core.LOCAL_PREFS_FILE, {"admin_id": "42", "planilha": "Gui"})
    gravar(core.LOCAL_DATA_FILE, {"scores": {"2026-11-30": {"42": {"smurfs": 3, "principais": 1}},
                                             "2026-11-29": {"42": {"smurfs": 9, "principais": 9}}}})
    gravar(core.LOCAL_HISTORY_FILE, HISTORICO)
    s = r.registros({})
    assert s["placar"] == {"smurfs": 3, "principais": 1, "corrigido": False} and s["planilha"] == "Gui"
    assert [x["id"] for x in s["smurf"]["links"]] == ["7", "6"]
    assert [x["id"] for x in s["toxicidade"]["links"]] == ["5", "4", "3", "2", "1"]
    assert [x["id"] for x in s["toxicidade"]["sessao"]] == ["5", "4", "3", "2"]
    provas = {x["id"]: x["prova"] for x in s["toxicidade"]["links"]}
    assert provas["2"] == "https://x/p" and provas["3"] == ""


@pytest.mark.parametrize("arquivo", ["LOCAL_PREFS_FILE", "LOCAL_HISTORY_FILE", "LOCAL_DATA_FILE"])
def test_arquivo_ilegivel_e_erro_e_nao_zero(arquivo):
    gravar(core.LOCAL_PREFS_FILE, {"admin_id": "42"})
    with open(getattr(core, arquivo), "wb") as f:
        f.write(b"\x00lixo")
    with pytest.raises(ErroDeRota) as e:
        r.registros({})
    assert (e.value.status, e.value.codigo) == (503, "nao_consegui_ler")


def test_log_mascarado_e_com_limite():
    with open(core.LOG_PATH, "w", encoding="utf-8") as f:
        f.write("linha 1\nlinha 2\n")
    assert r.log({"linhas": 1}) == {"texto": "linha 2", "existe": True}
    for ruim in ({"linhas": 0}, {"linhas": 501}, {"linhas": "2"}, {"caminho": "x"}):
        with pytest.raises(ErroDeRota):
            r.log(ruim)


def test_incerta_manual_de_qualquer_dia_aparece_sem_conta(monkeypatch):
    from toxigarga_core.acoes.registro import RegistroAcoes
    reg = RegistroAcoes()
    for chave, fim in (("garga-smurf-20261128", "incerta"), ("garga-alerta-20261130", "feita"),
                       ("garga-inversao-20261130", "incerta")):
        reserva = reg.reservar("smurf.punir", None, ["100001"], chave_alternativa=chave, espaco="gc",
                               letras={"100001": "A"})
        reg.marcar_incerta(reserva) if fim == "incerta" else reg.concluir(reserva, True)
    reg.marcar_incerta(reg.reservar("toxi.punir", "186184", ["100001"], espaco="gc"))       # com report: outra tela
    s = r.registros({})["incertas"]
    assert [(x["modalidade"], x["dia"], x["letras"]) for x in s] == [
        ("inversao", "30/11/2026", ["A"]), ("smurf", "28/11/2026", ["A"])]
    assert "100001" not in str(s)


def test_registro_ilegivel_nao_vira_lista_vazia(monkeypatch):
    def quebra():
        from toxigarga_core.acoes.registro import RegistroIndisponivel
        raise RegistroIndisponivel("x")

    monkeypatch.setattr(r, "pendencias", quebra)
    assert r.registros({})["incertas"] is None
