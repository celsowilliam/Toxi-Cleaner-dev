"""B4 (lote) e F2 (quantidade máxima). Cada teste falharia sem a proteção que descreve."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.lote_limpar import rodar_lote, validar_quantidade

CASOS = [f"c_{i:020d}" for i in range(5)]


def _ok(caso):
    return {"ok": True, "duvida": False, "motivo": ""}


# ---------------------------------------------------------------- F2
@pytest.mark.parametrize("valor", [None, "", 1, 500, 1000])
def test_quantidade_aceita(valor):
    esperado = None if valor in (None, "") else valor
    assert validar_quantidade(valor) == esperado


@pytest.mark.parametrize("valor", [0, -1, 1001, True, False, "5", 1.5, [], {}])
def test_quantidade_invalida_nunca_vira_todos(valor):
    # sem isto, um 0 ou um texto viraria "todos" em silêncio
    with pytest.raises(ErroDeRota) as e:
        validar_quantidade(valor)
    assert (e.value.status, e.value.codigo) == (400, "quantidade_invalida")


# ---------------------------------------------------------------- B4: para no primeiro erro ou dúvida
def test_lote_resolve_todos_sem_limite():
    chamados = []
    r = rodar_lote(CASOS, None, lambda c: chamados.append(c) or _ok(c))
    assert chamados == CASOS and r == {"feitos": CASOS, "parou_em": None, "motivo": None}


def test_lote_respeita_quantidade():
    chamados = []
    r = rodar_lote(CASOS, 2, lambda c: chamados.append(c) or _ok(c))
    assert chamados == CASOS[:2] and r["feitos"] == CASOS[:2] and r["parou_em"] is None


def test_lote_para_no_primeiro_erro_e_nao_chama_os_seguintes():
    # protege: um erro no meio não pode deixar os próximos reports serem resolvidos
    chamados = []

    def resolver(c):
        chamados.append(c)
        return {"ok": False, "duvida": False, "motivo": "alvo_nao_conferido"} if c == CASOS[2] else _ok(c)

    r = rodar_lote(CASOS, None, resolver)
    assert chamados == CASOS[:3]
    assert r == {"feitos": CASOS[:2], "parou_em": CASOS[2], "motivo": "alvo_nao_conferido"}


def test_lote_para_na_duvida_mesmo_com_ok_falso_ausente():
    def resolver(c):
        return {"ok": True, "duvida": True, "motivo": "ficha_incerta"} if c == CASOS[1] else _ok(c)

    r = rodar_lote(CASOS, None, resolver)
    assert r["parou_em"] == CASOS[1] and r["motivo"] == "duvida" and r["feitos"] == [CASOS[0]]


def test_lote_para_quando_resposta_nao_e_dict():
    r = rodar_lote(CASOS, None, lambda c: None)
    assert r["parou_em"] == CASOS[0] and r["feitos"] == [] and r["motivo"] == "sem_resposta"


def test_lote_para_em_excecao_so_guarda_o_tipo():
    def resolver(c):
        if c == CASOS[1]:
            raise RuntimeError("c_segredo_que_nao_pode_sair")
        return _ok(c)

    r = rodar_lote(CASOS, None, resolver)
    assert r == {"feitos": [CASOS[0]], "parou_em": CASOS[1], "motivo": "erro:RuntimeError"}
    assert "segredo" not in repr(r)


def test_lote_nao_reaproveita_resposta_entre_reports():
    # cada report é chamado uma vez, com o seu caso: o "ok" de um não serve para o outro
    vistos = []
    rodar_lote(CASOS, None, lambda c: vistos.append(c) or _ok(c))
    assert len(vistos) == len(set(vistos)) == len(CASOS)
