"""Fumaça do app inteiro com os módulos REAIS (Toxi e Garga) numa página falsa: percorre todas as telas,
barra lateral e cabeçalho. Isolado: sem navegador, sem rede, sem Supabase e SEM tocar nos dados reais do usuário
(~/GargaIntelData e a pasta do projeto são trocados por uma pasta temporária)."""
import os
from unittest.mock import MagicMock

import pytest

from app import shell

_TOCADOS = ("garga_data.json", "garga_prefs.json", "garga_history.json", "garga_system.log", "garga_historico_nuvem.dat",
            "preferencias_user.json")


def _listas(*pastas):
    """Nomes presentes em cada pasta: pega arquivo/pasta NOVO criado por uma constante não redirecionada."""
    return {p: set(os.listdir(p)) if os.path.isdir(p) else None for p in pastas}


def _mtimes(*pastas):
    achados = {}
    for pasta in pastas:
        for nome in _TOCADOS:
            caminho = os.path.join(pasta, nome)
            if os.path.exists(caminho):
                achados[caminho] = (os.path.getmtime(caminho), os.path.getsize(caminho))
    return achados


@pytest.fixture
def app_real(monkeypatch, tmp_path):
    from modulos.garga import core, main as garga_main, nucleo
    from modulos.toxi import caminhos, toxi_flet
    from modulos.toxi.bot import browser, drive_check, historico_nuvem, storage

    real_garga = os.path.join(os.path.expanduser("~"), "GargaIntelData")
    antes = _mtimes(real_garga, caminhos.RAIZ_PROJETO)
    listas_antes = _listas(real_garga, caminhos.RAIZ_PROJETO)

    dados = tmp_path / "GargaIntelData"
    dados.mkdir()
    # Garga: nada de rede/Supabase, nada de fila real, nada de log real
    monkeypatch.setattr(core, "get_supabase", lambda: None)
    monkeypatch.setattr(core, "configurar_logs", lambda: None)
    monkeypatch.setattr(garga_main, "configurar_logs", lambda: None)
    monkeypatch.setattr(core, "sincronizar_dados_nuvem_para_local", lambda a: (0, 0))
    monkeypatch.setattr(garga_main, "sincronizar_dados_nuvem_para_local", lambda a: (0, 0))
    for modulo in (nucleo, garga_main):
        monkeypatch.setattr(modulo, "iniciar_historico", lambda *a, **k: None)
        monkeypatch.setattr(modulo, "registrar_historico", lambda *a, **k: None)
    monkeypatch.setattr(historico_nuvem, "iniciar", lambda *a, **k: None)
    # Garga: todos os arquivos de dados na pasta temporária
    monkeypatch.setattr(core, "APP_DIR", str(dados))
    for nome, arq in (("LOCAL_DATA_FILE", "garga_data.json"), ("LOCAL_PREFS_FILE", "garga_prefs.json"),
                      ("LOCAL_HISTORY_FILE", "garga_history.json"), ("LOG_PATH", "garga_system.log"),
                      ("SESSAO_PATH", "PerfilGarga"), ("DRIVE_TOKEN_PATH", "garga_drive.json"),
                      ("ENV_PATH", ".env")):
        monkeypatch.setattr(core, nome, str(dados / arq))
    # Toxi: a "raiz de dados" (config, preferências, logs, perfis) também vai para a pasta temporária
    raiz = str(tmp_path / "toxi")
    os.makedirs(raiz)
    for modulo in (caminhos, toxi_flet, browser, drive_check, historico_nuvem, storage):
        if hasattr(modulo, "raiz_dados"):
            monkeypatch.setattr(modulo, "raiz_dados", lambda: raiz)

    page = MagicMock()
    page.overlay = []
    page.width, page.height = 1400, 900
    page.client_storage.get.return_value = None
    h = shell.montar(page)          # carregar_visoes de verdade
    yield page, h, str(dados), raiz
    # nada fora da pasta temporária foi tocado
    assert core.LOCAL_PREFS_FILE.startswith(str(tmp_path)) and core.LOG_PATH.startswith(str(tmp_path))
    assert _mtimes(real_garga, caminhos.RAIZ_PROJETO) == antes
    depois = _listas(real_garga, caminhos.RAIZ_PROJETO)
    for pasta, nomes in listas_antes.items():
        novos = (depois[pasta] or set()) - (nomes or set()) - {"__pycache__", ".pytest_cache"}
        assert not novos, f"criado fora da pasta temporária em {pasta}: {sorted(novos)}"


def test_todas_as_telas_abrem_sem_erro(app_real):
    page, h, _, _ = app_real
    ids = list(h["por_id"])
    assert {"toxi.triagem", "toxi.rp_partida", "toxi.rp_jogador", "toxi.historico", "toxi.config",
            "garga.scanner", "garga.enforcement", "garga.registros", "garga.config"} <= set(ids)
    for vid in ids:
        h["mostrar"](vid)
        visiveis = [k for k, w in h["envoltorios"].items() if w.visible]
        assert visiveis == [vid] or vid not in h["envoltorios"], vid


def test_barra_e_janela_estreita_com_as_telas_reais(app_real):
    page, h, _, _ = app_real
    for largura in (1040, 700):
        page.width = largura
        for modo in ("icones", "oculto", "expandido"):
            h["definir_menu"](modo, salvar=False)
        h["definir_menu"]("expandido", largura=360, salvar=False)
        assert h["menu"].width <= max(236, int(largura * 0.6))
    for vid in list(h["por_id"]):
        h["mostrar"](vid)


def test_nada_foi_gravado_fora_da_pasta_temporaria(app_real):
    page, h, dados_garga, raiz_toxi = app_real
    from modulos.garga import core
    from modulos.toxi import caminhos
    assert core.APP_DIR == dados_garga and caminhos.raiz_dados() == raiz_toxi
    assert core.get_supabase() is None            # sem nuvem nos testes
