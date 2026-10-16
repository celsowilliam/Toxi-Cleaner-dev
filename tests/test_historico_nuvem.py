"""Integração do histórico na nuvem (src/nucleo.py) com transporte falso.
Sem rede, sem chave real, sem tocar em ~/GargaIntelData (APP_DIR e .env apontam para pasta temporária)."""
import os
import sys
import time

import pytest

pytest.importorskip("toxigarga_core")
pytest.importorskip("dotenv")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))  # raiz: pacote `src`

from src import core  # noqa: E402
from src import nucleo  # noqa: E402
from toxigarga_core.history import ErroTemporario, HistoricoStore, nuvem  # noqa: E402

CHAVE_FALSA = "chave-publica-falsa"


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    app = tmp_path / "GargaIntelData"
    app.mkdir()
    monkeypatch.setattr(core, "APP_DIR", str(app))
    monkeypatch.setattr(core, "ENV_PATH", str(tmp_path / "nao-existe.env"))
    monkeypatch.setattr(nucleo, "_hist", None)
    monkeypatch.setattr(nucleo, "_hist_tentado", False)
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", CHAVE_FALSA)
    yield app
    estado = nucleo._hist
    if estado and estado[1]:
        estado[1].parar()


def _esperar(cond, limite=5.0):
    fim = time.time() + limite
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_registro_vai_para_fila_local_e_e_enviado_em_segundo_plano(ambiente, monkeypatch):
    chamadas = []

    def falso(metodo, url, cab, corpo, timeout):
        chamadas.append((metodo, url, dict(cab), corpo))
        return 201, ""

    monkeypatch.setattr(nuvem, "transporte_urllib", falso)
    assert nucleo.registrar_historico("Smurf", "2512789", "Banida", "42") is True
    store, bg = nucleo._hist
    assert bg is not None and _esperar(lambda: store.pendentes() == [] and chamadas)
    metodo, url, cab, corpo = chamadas[0]
    assert metodo == "POST" and url.endswith("/rest/v1/historico?on_conflict=id")
    assert cab["apikey"] == CHAVE_FALSA
    import json
    linha = json.loads(corpo)[0]
    assert linha["modulo"] == "garga" and linha["tipo"] == "Smurf" and linha["alvo"] == "2512789"
    assert linha["admin_id"] == "42" and linha["payload"] == {"status": "Banida"}
    # arquivo local cifrado, chave ao lado da pasta temporária (nunca a real)
    arq = ambiente / nucleo.ARQUIVO_FILA_HISTORICO
    assert arq.exists() and b"Smurf" not in arq.read_bytes()
    assert (ambiente.parent / "GargaIntelKeys" / ".garga_master.key").exists()


def test_offline_mantem_pendente_e_nao_levanta(ambiente, monkeypatch):
    def falso(*a, **k):
        raise ErroTemporario("sem rede")

    monkeypatch.setattr(nuvem, "transporte_urllib", falso)
    assert nucleo.registrar_historico("Principal", "7", "Punida", "1") is True
    store, _bg = nucleo._hist
    time.sleep(0.3)
    assert len(store.pendentes()) == 1
    # sobrevive a reinício: reabrir o arquivo enxerga o pendente
    assert len(HistoricoStore(ambiente / nucleo.ARQUIVO_FILA_HISTORICO, store._cofre).pendentes()) == 1


def test_sem_credenciais_so_grava_localmente(ambiente, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL")
    monkeypatch.delenv("SUPABASE_KEY")
    assert nucleo.registrar_historico("Smurf", "1", "Banida", "") is True
    store, bg = nucleo._hist
    assert bg is None and len(store.pendentes()) == 1


def test_nunca_levanta_se_algo_quebrar(ambiente, monkeypatch):
    monkeypatch.setattr(core, "APP_DIR", os.path.join(str(ambiente), "arquivo.txt", "x"))
    (ambiente / "arquivo.txt").write_text("não é pasta")
    assert nucleo.registrar_historico("Smurf", "1", "Banida", "") is False
