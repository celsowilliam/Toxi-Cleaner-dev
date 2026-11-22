"""F1: o perfil do app nasce de uma cópia do PerfilGarga, fora do repositório e do OneDrive; nada de perfil no git."""
import os
import subprocess

import pytest

from app_unico import config, perfil

RAIZ = config.RAIZ_REPOSITORIO


@pytest.fixture
def origem(tmp_path):
    p = tmp_path / "PerfilGarga"
    (p / "Default").mkdir(parents=True)
    (p / "Default" / "Cookies").write_bytes(b"sessao-falsa")
    (p / "Local State").write_text("{}")
    (p / "SingletonLock").write_text("trava")
    return p


@pytest.fixture
def local(tmp_path, monkeypatch):
    base = tmp_path / "LocalAppData"
    base.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(base))
    return base


def test_f1_perfil_do_app_mora_em_localappdata_fora_do_repo_e_do_onedrive(local):
    p = perfil.pasta_perfil_app()
    assert p.startswith(str(local.resolve())) and p.endswith(os.path.join("ToxiGarga", "PerfilApp"))
    assert "onedrive" not in p.lower() and not p.lower().startswith(os.path.realpath(RAIZ).lower())


def test_f1_cria_a_copia_e_deixa_o_original_intocado(origem, local):
    antes = sorted(os.path.join(d, f) for d, _, fs in os.walk(origem) for f in fs)
    destino = perfil.criar_do_garga(str(origem))
    assert os.path.isfile(os.path.join(destino, "Default", "Cookies"))
    assert not os.path.exists(os.path.join(destino, "SingletonLock"))              # trava do navegador não vai junto
    assert sorted(os.path.join(d, f) for d, _, fs in os.walk(origem) for f in fs) == antes
    assert (origem / "Default" / "Cookies").read_bytes() == b"sessao-falsa"


def test_f1_nao_copia_de_novo_se_o_destino_existe(origem, local):
    destino = perfil.criar_do_garga(str(origem))
    marca = os.path.join(destino, "marca.txt")
    open(marca, "w").write("meu")
    assert perfil.criar_do_garga(str(origem)) == destino and os.path.isfile(marca)


def test_f1_recusa_destino_no_repositorio_e_no_onedrive(origem, tmp_path):
    with pytest.raises(config.PastaInvalida):
        perfil.criar_do_garga(str(origem), os.path.join(RAIZ, "PerfilApp"))
    with pytest.raises(config.PastaInvalida):
        perfil.criar_do_garga(str(origem), str(tmp_path / "OneDrive" / "PerfilApp"))
    assert not os.path.exists(os.path.join(RAIZ, "PerfilApp"))


def test_f1_recusa_destino_dentro_da_origem(origem):
    with pytest.raises(config.PastaInvalida):
        perfil.criar_do_garga(str(origem), str(origem / "PerfilApp"))


def test_f1_sem_origem_nao_inventa_perfil(local, tmp_path):
    with pytest.raises(FileNotFoundError):
        perfil.criar_do_garga(str(tmp_path / "nao_existe"))
    assert not os.path.exists(os.path.join(str(local), "ToxiGarga", "PerfilApp"))


def test_f1_sem_localappdata_falha_fechado(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    with pytest.raises(config.PastaInvalida):
        perfil.pasta_perfil_app()


def test_f1_pasta_de_dados_do_app_tambem_fora_do_onedrive(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "OneDrive" / "Local"))
    with pytest.raises(config.PastaInvalida):
        config.pasta_dados()


def _git(*args):
    return subprocess.run(["git", "-C", RAIZ, *args], capture_output=True, text=True)


def test_f1_git_nao_lista_perfil_chave_nem_banco():
    r = _git("ls-files")
    if r.returncode != 0:
        pytest.skip("git indisponível")
    ruins = [f for f in r.stdout.splitlines()
             if f.startswith(("PerfilGarga/", "PerfilApp/")) or f.endswith((".key", ".db"))]
    assert ruins == [], ruins


@pytest.mark.parametrize("caminho", [
    "PerfilGarga/Default/Cookies",
    "PerfilApp/Default/Cookies",
    "segredo.key",
    "registro.db",
])
def test_f1_gitignore_cobre_perfis_chaves_e_bancos(caminho):
    r = _git("check-ignore", "-q", "--no-index", caminho)
    if r.returncode not in (0, 1):
        pytest.skip("git indisponível")
    assert r.returncode == 0, f"{caminho} não está no .gitignore"
