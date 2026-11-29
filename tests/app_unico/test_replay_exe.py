"""Localização do Replay no executável (`app_unico.replay_exe`). Só pastas falsas; o executável é simulado por `sys.frozen`."""
import ast
import importlib.util
import os
import sys

import pytest

from app_unico import replay_exe
from app_unico.contrato import ErroDeRota
from app_unico.secoes.ferramentas_replay import adaptador as ferramentas
from app_unico.secoes.historico_replay import api as historico
from app_unico.secoes.partida import leitura, paginas
from app_unico.secoes.partida_dados import api as dados_api
from app_unico.secoes.reports_semana import adaptador as semana
from app_unico.secoes.smurf_voz import adaptador as voz
from app_unico.secoes.smurf_voz import api as voz_api

REPLAY = replay_exe.pasta_replay_padrao()
precisa_do_replay = pytest.mark.skipif(not os.path.isfile(os.path.join(REPLAY, "smurf.py")),
                                       reason="Replay GC não está ao lado do worktree")
VARIAVEIS = ("APP_UNICO_REPLAY_DIR", "APP_UNICO_REPLAY_DADOS", "APP_UNICO_REPLAY_DEMOS", "APP_UNICO_REPLAY_SEMANAS",
             "APP_UNICO_REPLAY_PORTA", "APP_UNICO_PARTIDA_DADOS_DB")


@pytest.fixture
def hostil(monkeypatch, tmp_path):
    for nome in VARIAVEIS:
        monkeypatch.setenv(nome, "1" if nome.endswith("PORTA") else str(tmp_path / "hostil" / nome))
    return str(tmp_path / "hostil")


@pytest.fixture
def exe(monkeypatch, tmp_path):
    pacote = tmp_path / "pacote"
    pacote.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(pacote), raising=False)
    return os.path.realpath(str(pacote / "replay"))


def test_todas_as_secoes_acham_a_mesma_pasta_embutida(hostil, exe):
    assert {replay_exe.pasta_replay(), voz.pasta_replay(), voz.pasta_replay_padrao(), leitura.pasta_replay()} == {exe}


def test_no_exe_nenhuma_variavel_troca_dados_demos_ou_banco(hostil, exe):
    caminhos = (leitura.pasta_dados(), semana.pasta_dados(), semana.pasta_demos(), semana.pasta_semanas())
    assert not any("hostil" in c for c in caminhos)
    assert dados_api._banco() is None and historico._banco() is None


def test_fora_do_exe_as_variaveis_continuam_valendo(hostil):
    for caminho in (replay_exe.pasta_replay(), leitura.pasta_dados(), semana.pasta_dados(), semana.pasta_demos(),
                    semana.pasta_semanas(), dados_api._banco(), historico._banco()):
        assert "hostil" in caminho


def test_no_exe_o_redirecionamento_e_a_porta_das_ferramentas_ignoram_o_ambiente(hostil, exe, monkeypatch):
    ferramentas._redirecionar(None)            # com as variáveis valendo, mexeria nos módulos (None) e estouraria
    portas = []
    monkeypatch.setattr(ferramentas, "_alguem_escuta", lambda p: portas.append(p))
    ferramentas.ocupadas_do_classico()
    assert portas == [ferramentas.PORTA_PADRAO_CLASSICO]


def test_exe_sem_meipass_nao_cai_numa_pasta_relativa(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    pasta = replay_exe.pasta_replay()
    assert pasta.startswith(os.devnull) and not os.path.exists(pasta)


# ---------------------------------------------------------------- o que vai para o .spec
@precisa_do_replay
def test_datas_e_uma_lista_fechada_de_codigo_e_paginas():
    itens = replay_exe.datas(REPLAY)
    nomes = sorted(os.path.relpath(o, REPLAY).replace("\\", "/") for o, _ in itens)
    esperado = [f"{m}.py" for m in replay_exe.MODULOS] + [f"replay_modelo/{p}" for p in replay_exe.PAGINAS]
    assert nomes == sorted(esperado)
    assert all(os.path.isfile(o) and d.replace("\\", "/") in ("replay", "replay/replay_modelo") for o, d in itens)
    assert set(replay_exe.PAGINAS) == set(paginas.PAGINAS.values())
    assert set(ferramentas.MODULOS) <= set(replay_exe.MODULOS)


@precisa_do_replay
def test_hiddenimports_cobre_o_que_os_modulos_importam_sem_os_pesados():
    achados = replay_exe.hiddenimports(REPLAY)
    assert {"csv", "websocket", "urllib.request", "winreg", "secrets"} <= set(achados)
    proibidos = set(replay_exe.PESADOS) | set(replay_exe.MODULOS) | set(replay_exe.MODULOS_FORA)
    assert not proibidos & {a.split(".")[0] for a in achados}


@precisa_do_replay
def test_todo_import_do_replay_feito_ao_carregar_vai_embutido():
    for modulo in replay_exe.MODULOS:
        with open(os.path.join(REPLAY, f"{modulo}.py"), encoding="utf-8-sig") as f:
            for no in ast.parse(f.read()).body:
                nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else \
                    [no.module] if isinstance(no, ast.ImportFrom) else []
                for nome in nomes:
                    if os.path.isfile(os.path.join(REPLAY, f"{nome}.py")):
                        assert nome in replay_exe.MODULOS, (modulo, nome)


def _replay_falso(raiz, extra=""):
    os.makedirs(raiz / "replay_modelo")
    for m in replay_exe.MODULOS:
        (raiz / f"{m}.py").write_text("import os\n", encoding="utf-8")
    for p in replay_exe.PAGINAS:
        (raiz / "replay_modelo" / p).write_text("<script></script>", encoding="utf-8")
    if extra:
        (raiz / "smurf.py").write_text(extra, encoding="utf-8")
    return str(raiz)


def test_build_falha_se_falta_arquivo(tmp_path):
    raiz = _replay_falso(tmp_path / "r")
    os.remove(os.path.join(raiz, "limpeza.py"))
    with pytest.raises(FileNotFoundError):
        replay_exe.datas(raiz)


def test_build_falha_com_link_para_fora(tmp_path):
    raiz = _replay_falso(tmp_path / "r")
    segredo = tmp_path / "segredo.txt"
    segredo.write_text("x", encoding="utf-8")
    alvo = os.path.join(raiz, "limpeza.py")
    os.remove(alvo)
    os.link(segredo, alvo)
    with pytest.raises(ValueError):
        replay_exe.datas(raiz)


def test_build_falha_com_modulo_novo_do_replay_fora_das_listas(tmp_path):
    raiz = _replay_falso(tmp_path / "r", extra="def f():\n    import novo\n")
    (tmp_path / "r" / "novo.py").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        replay_exe.hiddenimports(raiz)


# ---------------------------------------------------------------- o que não funciona no exe
def test_no_exe_tirar_voz_falha_na_hora_sem_abrir_processo(exe):
    class Modulo:
        def _rodar_python(self, *a):
            raise AssertionError("abriria o executável de novo")

    m = voz.travar_no_exe(Modulo())
    assert m._rodar_python(["voz"], "c") == {"erro": replay_exe.AVISO_VOZ}


def test_o_aviso_chega_a_tela(exe, monkeypatch):
    monkeypatch.setattr(voz_api, "find_spec", lambda m: object())          # mesmo com tudo instalado, no exe não sai
    monkeypatch.setattr(voz_api.shutil, "which", lambda n: n)
    monkeypatch.setattr(voz_api.os.path, "isfile", lambda c: True)
    x = {"lobby": "1", "estado": "erro", "msg": replay_exe.AVISO_VOZ}
    saida = voz_api._visao_partida(None, x, 0)
    assert (saida["codigo"], saida["msg"]) == ("indisponivel_no_exe", replay_exe.AVISO_VOZ)
    ambiente = voz_api.rota_ambiente({})
    assert ambiente["voz_pronta"] is False and ambiente["aviso"] == replay_exe.AVISO_VOZ


def test_no_exe_nada_enfileira_nem_baixa(exe, monkeypatch):
    def nunca():
        raise AssertionError("carregou o Replay")

    monkeypatch.setattr(voz_api, "_backend", nunca)
    for nome in ("preparar", "mais_uma", "tentar_de_novo", "ler_de_novo", "iniciar"):
        with pytest.raises(ErroDeRota) as e:
            voz_api.ROTAS_AGIR[nome]({"letras": ["A", "B"]})
        assert (e.value.status, e.value.codigo) == (503, "voz_indisponivel_no_exe"), nome


# ---------------------------------------------------------------- download de demo: só da GC (revisão do Cyber)
def _url_pedida(monkeypatch, tmp_path, nome):
    """A URL que o `baixar_demo` embutido pediria. Sem rede: o `urlopen` é falso e para ali."""
    spec = importlib.util.spec_from_file_location("replay_exe_admin_gc", os.path.join(REPLAY, "admin_gc.py"))
    admin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(admin)
    pedidas = []

    def falso(req, **_):
        pedidas.append(req.full_url)
        raise LookupError("sem rede")

    monkeypatch.setattr(admin.urllib.request, "urlopen", falso)
    with pytest.raises(LookupError):
        admin.baixar_demo(nome, str(tmp_path / "d" / "x.dem"))
    return pedidas[0]


@precisa_do_replay
@pytest.mark.parametrize("link", [
    "https://xgamersclub.com.br/x.dem", "https://evil-gamersclub.com.br/x.dem", "https://a.xgamersclub.com.br/x.dem",
    "https://gamersclub.com.br.evil.com/x.dem", "https://evil.com/gamersclub.com.br/x.dem",
    "https://gamersclub.com.br@evil.com/x.dem", "https://.gamersclub.com.br/x.dem", "http://gamersclub.com.br/x.dem",
])
def test_link_de_outro_dominio_nao_e_baixado(monkeypatch, tmp_path, link):
    assert _url_pedida(monkeypatch, tmp_path, link) == "https://demos.gamersclub.com.br/x.dem"


@precisa_do_replay
@pytest.mark.parametrize("link", [
    "https://gamersclub.com.br/x.dem", "https://demos.gamersclub.com.br/a/x.dem", "https://a.b-c.gamersclub.com.br/x.dem?t=1",
])
def test_link_da_gc_e_usado_como_veio(monkeypatch, tmp_path, link):
    assert _url_pedida(monkeypatch, tmp_path, link) == link
