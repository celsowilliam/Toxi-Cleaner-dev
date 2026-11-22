"""F3/F4 moram em `toxigarga_core` (que sempre vai no executável): o `core.py` antigo não pode perder a trava entre processos EM SILÊNCIO
se o .exe sair sem `app_unico`. E: token vencido sai da memória na emissão."""
import ast
import os
import re

import pytest

from app_unico import config
from app_unico.tokens import Tokens

RAIZ = config.RAIZ_REPOSITORIO


def _py(pasta):
    for dirpath, dirnames, nomes in os.walk(os.path.join(RAIZ, pasta)):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "node_modules", "estatico")]
        for n in nomes:
            if n.endswith(".py"):
                yield os.path.join(dirpath, n)


def _importa_app_unico(caminho):
    with open(caminho, encoding="utf-8") as f:
        arvore = ast.parse(f.read())
    achados = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            achados += [(no.lineno, a.name) for a in no.names if a.name.split(".")[0] == "app_unico"]
        elif isinstance(no, ast.ImportFrom) and (no.module or "").split(".")[0] == "app_unico":
            achados.append((no.lineno, no.module))
    return achados


# ---------------------------------------------------------------------------- o código mora em toxigarga_core
def test_o_codigo_das_travas_esta_em_toxigarga_core():
    from toxigarga_core.seguranca import login, perfil_lock
    for nome in ("ReservaPerfil", "usar_perfil", "PerfilOcupado", "nome_do_mutex"):
        assert getattr(perfil_lock, nome).__module__ == "toxigarga_core.seguranca.perfil_lock" or nome == "nome_do_mutex"
    assert login.esperar_login.__module__ == "toxigarga_core.seguranca.login"


def test_o_caminho_antigo_e_so_um_reexport_do_mesmo_objeto():
    from app_unico import login as login_antigo, perfil_lock as lock_antigo
    from toxigarga_core.seguranca import login, perfil_lock
    for nome in ("ESPERA_PADRAO_S", "PerfilOcupado", "ReservaPerfil", "nome_do_mutex", "usar_perfil"):
        assert getattr(lock_antigo, nome) is getattr(perfil_lock, nome)
    for nome in ("ESPERA_LOGIN_S", "PASSO_LOGIN_S", "LoginNaoFeito", "esperar_login"):
        assert getattr(login_antigo, nome) is getattr(login, nome)


@pytest.mark.parametrize("arquivo", ["app_unico/perfil_lock.py", "app_unico/login.py"])
def test_o_reexport_nao_tem_logica_propria(arquivo):
    with open(os.path.join(RAIZ, arquivo), encoding="utf-8") as f:
        arvore = ast.parse(f.read())
    corpo = [n for n in arvore.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    assert len(corpo) == 1 and isinstance(corpo[0], ast.ImportFrom) and corpo[0].module.startswith("toxigarga_core.seguranca.")


def test_toxigarga_core_nao_depende_de_app_unico():
    """Se `toxigarga_core` importasse `app_unico`, o exe sem `app_unico` quebraria de novo."""
    ruins = {p: _importa_app_unico(p) for p in _py("toxigarga_core")}
    assert {p: v for p, v in ruins.items() if v} == {}


def test_as_travas_so_usam_a_biblioteca_padrao():
    for nome in ("perfil_lock", "login"):
        with open(os.path.join(RAIZ, "toxigarga_core", "seguranca", nome + ".py"), encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        externos = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                externos |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom):
                externos.add((no.module or "").split(".")[0])
        assert externos <= {"__future__", "contextlib", "ctypes", "hashlib", "os", "sys", "threading", "time", "typing"}, externos


def test_o_spec_do_executavel_empacota_toxigarga_core():
    with open(os.path.join(RAIZ, "ToxiCleaner.spec"), encoding="utf-8") as f:
        spec = f.read()
    assert re.search(r"for pacote in \([^)]*\"toxigarga_core\"", spec, re.S)


def test_o_codigo_antigo_importa_do_caminho_novo_e_nao_de_app_unico():
    ruins = {}
    for pasta in ("modulos", "app"):
        for p in _py(pasta):
            achados = _importa_app_unico(p)
            if achados:
                ruins[os.path.relpath(p, RAIZ)] = achados
    assert ruins == {}


# ---------------------------------------------------------------------------- tokens vencidos saem da memória na emissão
def _relogio():
    class R:
        t = 1_000_000.0

        def __call__(self):
            return self.t
    return R()


def test_token_vencido_sai_da_memoria_quando_outro_e_emitido_sem_ninguem_usar():
    r = _relogio()
    tk = Tokens(agora=r)
    antigos = [tk.emitir_arquivo(f"caso-{i}")[0] for i in range(50)] + [tk.emitir_acao(f"p{i}")[0] for i in range(50)]
    assert len(tk._tokens) == 100
    r.t += 601                                               # arquivo (10 min) vence; acao (120 s) vence
    tk.emitir_arquivo("caso-novo")
    assert len(tk._tokens) == 1 and not (set(antigos) & set(tk._tokens))


def test_so_sai_o_que_venceu_o_que_vale_continua():
    r = _relogio()
    tk = Tokens(agora=r)
    sessao, _ = tk.trocar_chave(tk.nova_abertura())          # `ler`: 12 h
    acao, _ = tk.emitir_acao("p")                            # 120 s
    r.t += 121
    tk.emitir_arquivo("c")
    assert tk.validar(sessao, "ler")[0] == "ok"
    assert acao not in tk._tokens


def test_chave_de_abertura_e_token_usado_vencidos_tambem_saem():
    r = _relogio()
    tk = Tokens(agora=r)
    chave = tk.nova_abertura()
    gasto, _ = tk.emitir_acao("p")
    assert tk.validar(gasto, "acao")[0] == "ok"              # gasta: vai para `_usados`
    assert chave in tk._chaves and gasto in tk._usados
    r.t += 3600
    tk.emitir_arquivo("c")
    assert chave not in tk._chaves and gasto not in tk._usados


def test_a_limpeza_nao_muda_as_regras_de_validade():
    r = _relogio()
    tk = Tokens(agora=r)
    t, _ = tk.emitir_arquivo("c")
    r.t += 599
    tk.emitir_acao("p")                                      # emitir limpa, mas o de 599 s ainda vale
    assert tk.validar(t, "arquivo")[0] == "ok"
    r.t += 2
    assert tk.validar(t, "arquivo")[0] == "ausente"
