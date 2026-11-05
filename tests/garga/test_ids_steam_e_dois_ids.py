"""Scanner: com 2+ IDs só eles são lidos; Punição: URL do painel (Steam64) vale como a URL da GC."""
import asyncio
import queue
import threading

import pytest

from modulos.garga import core

STEAM_A, STEAM_B = "76561198960668414", "76561198367238553"
URL_A = f"https://ac.gcsys.ws/panel/user/{STEAM_A}"
URL_B = f"https://ac.gcsys.ws/panel/user/{STEAM_B}"


def _worker(ids, limite):
    return core.GargaWorker(ids, queue.Queue(), threading.Event(), True, limite, False)


def test_url_do_painel_vira_steam64():
    assert core.extrair_id_limpo(URL_B) == STEAM_B
    assert core.eh_id_steam(STEAM_B) and not core.eh_id_steam("1234567")


def test_dois_ids_ignoram_o_limite_e_nao_puxam_contas_ligadas():
    w = _worker([URL_A, URL_B], 3)
    assert w.ids == [STEAM_A, STEAM_B] and w.limite == 0 and w.so_informados
    fila = asyncio.Queue()
    w._enfileirar(fila, set(), "76561198000000001")   # conta ligada achada no EMAC
    assert fila.qsize() == 0


def test_um_id_usa_o_limite_e_puxa_contas_ligadas():
    w = _worker([URL_A], 3)
    assert w.limite == 3 and not w.so_informados
    fila = asyncio.Queue()
    w._enfileirar(fila, set(), "76561198000000001")
    assert fila.qsize() == 1


class _Pagina:
    def __init__(self, gcs):
        self.gcs, self.atual = gcs, None

    def wait_for_function(self, *a, **k):
        pass

    def evaluate(self, js):
        return {"gc_id": self.gcs.get(self.atual, "Não encontrado"), "steam": self.atual}


def _motor(monkeypatch, gcs, **k):
    base = dict(modo=core.MODO_SMURF, main_id=STEAM_A, smurfs_ids=[STEAM_B], obs_principal="", obs_smurfs="", admin_id="1",
                nivel_punicao="2 (x)", main_inativa=False, fila_eventos=queue.Queue(), evento_login=threading.Event(),
                invisivel=False)
    base.update(k)
    m = core.GargaEnforcer(**base)
    pag = _Pagina(gcs)
    monkeypatch.setattr(m, "_pagina", lambda: pag)
    monkeypatch.setattr(m, "_ir_para", lambda p, url: setattr(p, "atual", url.rsplit("/", 1)[-1]))
    return m


def test_punicao_traduz_steam_para_conta_da_gc_e_a_tela_ve_o_id_digitado(monkeypatch):
    m = _motor(monkeypatch, {STEAM_A: "111111", STEAM_B: "222222"})
    m._resolver_ids_steam(None)
    assert (m.main_id, m.smurfs_ids) == ("111111", ["222222"])
    plano = m._montar_plano()
    assert {a for a, _, _ in plano} == {"111111", "222222"}
    m._alvo("222222", "concluido", "Feito")
    eventos = []
    while not m.fila.empty():
        eventos.append(m.fila.get_nowait())
    assert eventos[-1] == ("alvo", STEAM_B, "concluido", "Feito")


def test_ids_da_gc_passam_sem_abrir_o_painel(monkeypatch):
    m = _motor(monkeypatch, {}, main_id="111111", smurfs_ids=["222222"])
    assert m._ids_steam() == []


def test_steam_sem_conta_da_gc_aborta_sem_aplicar(monkeypatch):
    m = _motor(monkeypatch, {STEAM_A: "111111"})
    with pytest.raises(RuntimeError, match="Nada foi aplicado"):
        m._resolver_ids_steam(None)
