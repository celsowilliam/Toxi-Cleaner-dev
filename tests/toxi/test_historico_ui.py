"""Dashboard do Histórico GC: os cartões e as barras vêm dos reports ÚNICOS (página falsa, CSV temporário)."""
import csv
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import flet as ft

from modulos.toxi import historico_visoes
from modulos.toxi.historico_visoes import AnimadorInstantaneo


def _h(config):
    return historico_visoes.construir_historico(MagicMock(), config, animador=AnimadorInstantaneo(),
                                                agendar=lambda atraso, fn: fn())


def _csv(tmp_path, linhas):
    caminho = tmp_path / "processed_reports.csv"
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "report_numero", "data_report", "staff", "resultado", "motivo", "links_encontrados"])
        w.writerows(linhas)
    return {"arquivo_log_csv": str(caminho)}


def _textos(c, acc=None):
    acc = [] if acc is None else acc
    try:
        v = getattr(c, "value", None)
    except ValueError:
        v = None
    if isinstance(v, str) and v:
        acc.append(v)
    for f in getattr(c, "controls", None) or []:
        _textos(f, acc)
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        _textos(f, acc)
    return acc


def test_tres_rodadas_do_mesmo_report_aparecem_como_um(tmp_path):
    agora = datetime.now().replace(microsecond=0)
    linhas = [[(agora - timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S"), "600001", "", "Staff", "válido ✅", "", ""]
              for m in (30, 20, 10)]
    linhas.append([agora.strftime("%Y-%m-%d %H:%M:%S"), "600002", "", "Staff", "Inválido - Hack/Smurf ❌", "", ""])
    h = _h(_csv(tmp_path, linhas))
    h.atualizar()
    kpis = _textos(h.pagina)
    assert "2" in kpis                      # Total no período = 2 reports (e não 4 linhas)
    assert "50%" in kpis                    # 1 aprovado em 2 reports únicos
    assert "2 reports únicos em 4 linhas" in h.textos.nota.value and "2 repetições ignoradas" in h.textos.nota.value   # a nota virou dica do "i"


def test_csv_ausente_nao_quebra_a_tela(tmp_path):
    h = _h({"arquivo_log_csv": str(tmp_path / "nao_existe.csv")})
    h.atualizar()
    assert "0%" in _textos(h.pagina)


def test_chip_de_categoria_liga_e_desliga_sem_quebrar(tmp_path):
    h = _h(_csv(tmp_path, []))
    h.atualizar()
    assert len(h.grupos_visiveis) == 8
    chips = [c for c in h.pagina.controls[1].controls]      # linha dos chips de categoria
    chips[0].on_click(None)
    assert "aprovados" not in h.grupos_visiveis
    chips[0].on_click(None)
    assert "aprovados" in h.grupos_visiveis
