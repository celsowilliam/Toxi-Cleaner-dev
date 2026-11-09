"""Reports limpos compartilhados pela equipe: o que vai para a nuvem, a fila de pendentes e a junção na tela."""
from datetime import date, datetime

import pytest

from modulos.toxi import reports_equipe as re_

HOJE = date(2026, 11, 9)


def _local(rid, dia="04/11/2026", grupo="aprovados", salvo="2026-11-04T10:00:00", **extra):
    return {"id": str(rid), "grupo": grupo, "resultado": "Válido", "motivo": "Racismo", "data_report": dia,
            "registro": {"salvo_em": salvo, "descricao": "texto que NÃO pode sair", "corpo": "página inteira",
                         "reportante": "2553083", **extra}}


def test_para_nuvem_leva_so_o_minimo():
    linha = re_.para_nuvem(_local(187010, duplicado_de="187001"), HOJE)
    assert linha == {"report_id": "187010", "dia": "2026-11-04", "grupo": "aprovados", "resultado": "Válido",
                     "motivo": "Racismo", "duplicado_de": "187001", "limpo_em": "2026-11-04T10:00:00-03:00"}
    assert "NÃO pode sair" not in str(linha) and "2553083" not in str(linha)


def test_report_antigo_do_csv_usa_a_hora_da_limpeza_do_csv():
    item = {"id": "186000", "grupo": "hack", "resultado": "Hack", "motivo": "", "data_report": "25/10/2026",
            "registro": None, "ordem": (date(2026, 10, 25), datetime(2026, 10, 26, 9, 30, 5))}
    assert re_.para_nuvem(item, HOJE)["limpo_em"] == "2026-10-26T09:30:05-03:00"


@pytest.mark.parametrize("item", [
    _local("12a"), _local(1, dia="sem data"), _local(1, grupo="qualquer"), _local(1, salvo="ontem"),
    _local(1, dia="01/06/2026"),                       # mais de 120 dias: o servidor recusaria
])
def test_para_nuvem_recusa_o_que_o_servidor_nao_aceita(item):
    assert re_.para_nuvem(item, HOJE) is None


def test_pendentes_so_o_que_ainda_nao_foi_ou_mudou():
    itens = [_local(1), _local(2), _local(3, salvo="2026-11-05T08:00:00")]
    enviados = {"1": "2026-11-04T10:00:00-03:00", "3": "2026-11-04T10:00:00-03:00"}
    assert [l["report_id"] for l in re_.pendentes(itens, enviados, HOJE)] == ["2", "3"]


class ClienteFalso:
    def __init__(self, linhas=None, falha_no_lote=None):
        self.lotes, self.linhas, self.falha_no_lote = [], linhas or [], falha_no_lote

    def registrar_reports(self, lote):
        if self.falha_no_lote is not None and len(self.lotes) == self.falha_no_lote:
            raise ConnectionError("sem internet")
        self.lotes.append(list(lote))
        return len(lote)

    def ler_reports(self, desde, ate):
        return self.linhas


@pytest.fixture
def config(tmp_path):
    return {"arquivo_log_csv": str(tmp_path / "logs" / "processed_reports.csv")}


def test_sincronizar_envia_em_lotes_e_nao_reenvia(config, tmp_path):
    (tmp_path / "logs").mkdir()
    itens = [_local(100000 + i) for i in range(450)]
    c = ClienteFalso()
    assert re_.sincronizar(config, c, carregar_itens=lambda: itens, hoje=HOJE) == 450
    assert [len(l) for l in c.lotes] == [200, 200, 50]
    assert re_.sincronizar(config, c, carregar_itens=lambda: itens, hoje=HOJE) == 0       # nada pendente


def test_queda_no_meio_guarda_o_que_ja_foi_e_retoma(config, tmp_path):
    (tmp_path / "logs").mkdir()
    itens = [_local(100000 + i) for i in range(450)]
    with pytest.raises(ConnectionError):
        re_.sincronizar(config, ClienteFalso(falha_no_lote=1), carregar_itens=lambda: itens, hoje=HOJE)
    c = ClienteFalso()
    assert re_.sincronizar(config, c, carregar_itens=lambda: itens, hoje=HOJE) == 250
    assert [len(l) for l in c.lotes] == [200, 50]


def test_o_que_a_equipe_limpou_aparece_junto_sem_duplicar(config, tmp_path):
    (tmp_path / "logs").mkdir()
    linhas = [{"report_id": "187010", "dia": "2026-11-04", "grupo": "hack", "resultado": "Hack", "motivo": "",
               "duplicado_de": "", "limpo_por_nome": "Bia"},
              {"report_id": "187099", "dia": "2026-11-04", "grupo": "duplicado", "resultado": "Duplicado", "motivo": "",
               "duplicado_de": "187001", "limpo_por_nome": "Bia"}]
    re_.sincronizar(config, ClienteFalso(linhas), carregar_itens=lambda: [], hoje=HOJE)
    juntos = re_.juntar([_local(187010)], re_.itens_da_nuvem())
    assert [(i["id"], i["grupo"]) for i in juntos] == [("187010", "aprovados"), ("187099", "duplicado")]   # o local vale
    da_bia = juntos[1]
    assert da_bia["data_report"] == "04/11/2026" and da_bia["staff"] == "Bia" and da_bia["nuvem"] is True
    from modulos.toxi import limpezas_por_dia
    assert limpezas_por_dia.status_do_item(da_bia) == ("inválido ❌", "Duplicado do #187001")


def test_sem_equipe_conectada_nada_e_lido_nem_enviado(config):
    chamadas = []
    re_._thread["t"] = None
    t = re_.iniciar(config, ao_atualizar=lambda: chamadas.append("x"), criar_cliente=lambda: None)
    assert re_.iniciar(config, criar_cliente=lambda: None) is t             # uma só por app
    re_.avisar()
    t.join(0.3)
    assert chamadas == []
