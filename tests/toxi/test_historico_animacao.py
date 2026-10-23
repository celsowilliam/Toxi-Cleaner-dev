"""Animação do Histórico GC: pool fixo de barras, curva/duração, segmentos por categoria e contagem dos cartões."""
import csv
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import flet as ft

from modulos.toxi import historico_visoes as hv
from modulos.toxi.historico_visoes import Animador, AnimadorInstantaneo


def _config(tmp_path, n_reports=6):
    agora = datetime.now().replace(microsecond=0)
    caminho = tmp_path / "r.csv"
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "report_numero", "data_report", "staff", "resultado", "motivo", "links_encontrados"])
        for i in range(n_reports):
            ts = (agora - timedelta(days=i % 5, minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
            w.writerow([ts, str(700000 + i), "", "S", "Válido" if i % 2 else "Hack", "", ""])
    return {"arquivo_log_csv": str(caminho)}


def _h(tmp_path, **kw):
    return hv.construir_historico(MagicMock(), _config(tmp_path), animador=AnimadorInstantaneo(),
                                  agendar=lambda a, f: f(), **kw)


def _largura(h, i):
    return h.barras[i]["slot"].width


def test_curva_e_duracao_lentas_e_fluidas():
    assert hv.DURACAO_MS == 900 and hv.CURVA == ft.AnimationCurve.EASE_OUT_CUBIC
    assert 700 <= hv.DURACAO_MS <= 1100


def test_pool_e_fixo_ao_trocar_de_periodo_e_so_larguras_e_alturas_mudam(tmp_path):
    h = _h(tmp_path)
    h.atualizar()
    slots_antes = [b["slot"] for b in h.barras]
    ids_antes = [id(s) for s in slots_antes]
    assert sum(1 for i in range(30) if _largura(h, i) > 0) == 30           # mês: 30 barras
    chips = h.pagina.controls[0].controls[1].controls[0].controls          # chips de período (o menu 'Ver reports' fica ao lado)
    chips[1].on_click(None)                                                # semana: 7 barras
    assert [id(b["slot"]) for b in h.barras] == ids_antes                  # mesmas barras, nada recriado
    assert sum(1 for i in range(30) if _largura(h, i) > 0) == 7
    for i in range(7, 30):                                                 # as que somem encolhem a zero
        assert all(s.height == 0 and s.width == 0 for s in h.barras[i]["segs"].values())
    chips[2].on_click(None)                                                # mês de novo: as novas crescem de zero
    assert sum(1 for i in range(30) if _largura(h, i) > 0) == 30


def test_toda_a_geometria_tem_animacao_implicita(tmp_path):
    h = _h(tmp_path)
    for b in h.barras:
        for c in [b["slot"], b["vazio"], *b["segs"].values()]:
            assert c.animate.duration == 900 and c.animate.curve == hv.CURVA
    assert h.kpis.animate_opacity.duration == 900 and h.kpis.animate_offset.duration == 900
    assert h.eixo.transition == ft.AnimatedSwitcherTransition.FADE


def test_desligar_categoria_zera_o_segmento_e_o_maximo_reajusta(tmp_path):
    h = _h(tmp_path)
    h.atualizar()
    idx = next(i for i in range(30) if h.barras[i]["segs"]["hack"].height > 0)
    altura_antes = max(b["segs"]["aprovados"].height for b in h.barras)
    chips = h.pagina.controls[1].controls                                  # chips de categoria
    chips[3].on_click(None)                                                # desliga "Hack"
    assert h.barras[idx]["segs"]["hack"].height == 0
    assert "hack" not in h.grupos_visiveis
    assert max(b["segs"]["aprovados"].height for b in h.barras) >= altura_antes   # escala sobe com o máximo menor
    chips[3].on_click(None)
    assert h.barras[idx]["segs"]["hack"].height > 0


def test_entrada_comeca_zerada_e_depois_revela(tmp_path):
    fila = []
    h = hv.construir_historico(MagicMock(), _config(tmp_path), animador=AnimadorInstantaneo(),
                               agendar=lambda a, f: fila.append((a, f)))
    h.atualizar()
    assert h.kpis.opacity == 0 and all(_largura(h, i) == 0 for i in range(30))       # 1º quadro: invisível e em zero
    assert fila and fila[0][0] > 0
    fila[0][1]()                                                                       # revelação
    assert h.kpis.opacity == 1 and h.kpis.offset == ft.Offset(0, 0) and _largura(h, 0) > 0


def test_larguras_e_alturas_puras():
    assert hv.largura_barra(30, 700) == 19 and hv.largura_barra(7, 700) == 56 and hv.largura_barra(0, 700) == hv.LARG_MIN
    assert hv.altura_segmento(0, 10) == 0 and hv.altura_segmento(1, 1000) == 2 and hv.altura_segmento(10, 10) == hv.CH_GRAFICO


# ----------------------------------------------------------------- contagem dos números
class Relogio:
    t = 0.0

    def __call__(self):
        return self.t


def test_contagem_vai_do_valor_atual_ao_novo_com_ease_out():
    rel = Relogio()
    page = MagicMock()
    a = Animador(page, duracao=0.9, relogio=rel, dormir=lambda s: None)
    a._laco = lambda: None                      # sem thread: dirigimos os quadros à mão
    txt = ft.Text("0")
    a.numero(txt, 100, lambda v: str(int(round(v))))
    valores = []
    for t in (0.0, 0.225, 0.45, 0.675, 0.9, 1.2):
        rel.t = t
        a.tick()
        valores.append(int(txt.value))
    assert valores[0] == 0 and valores[-1] == 100 and valores == sorted(valores)    # sobe sem recuar
    assert valores[2] > 50                                                          # ease-out: metade do tempo, >50%
    rel.t = 2.0
    a.numero(txt, 40, lambda v: str(int(round(v))))                                  # nova contagem parte de 100
    rel.t = 2.0
    a.tick()
    assert int(txt.value) == 100
    rel.t = 3.0
    a.tick()
    assert int(txt.value) == 40
    assert page.update.called


def test_cartoes_mostram_numeros_finais_dos_reports_unicos(tmp_path):
    h = _h(tmp_path)
    h.atualizar()
    assert h.textos.total.value == "6" and h.textos.aprovados.value == "3 reports válidos"
