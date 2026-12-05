"""F3 e F4 LIGADAS no Garga (antes só existiam no núcleo): `core._tentar_reservar_navegador` / `_liberar_navegador` (usados pelo
Scanner, pela Punição e pelo navegador do Painel de Smurf) passam a pegar o perfil entre processos; o login do EMAC e o relogin
da Punição esperam por `app_unico.login.esperar_login`. Nenhum navegador é aberto: só locks, processos de espera e páginas falsas."""
import queue
import subprocess
import sys
import threading
import time

import pytest

from app_unico import config
from toxigarga_core.seguranca import login
from modulos.garga import core
from modulos.garga.painel_smurf import coletor, navegador


@pytest.fixture
def perfil(tmp_path, monkeypatch):
    p = tmp_path / ("PerfilGarga_%d" % time.time_ns())
    p.mkdir()
    monkeypatch.setattr(core, "SESSAO_PATH", str(p))
    monkeypatch.setattr(core, "ESPERA_LIBERAR_NAVEGADOR", 0.6)
    yield str(p)
    assert not core._lock_navegador.locked()


def _outro_processo(perfil, segundos=8):
    """Outro processo (o Painel Clássico) com o perfil na mão. Devolve o Popen depois de ele confirmar."""
    codigo = ("import sys, time; sys.path.insert(0, %r)\n"
              "from app_unico.perfil_lock import ReservaPerfil\n"
              "r = ReservaPerfil(%r)\nprint(r.adquirir(2), flush=True)\ntime.sleep(%d)\n" % (config.RAIZ_REPOSITORIO, perfil, segundos))
    p = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "True"
    return p


def _matar(p):
    p.kill()
    p.wait()


# ------------------------------------------------------------------ F4
def test_f4_outro_processo_com_o_perfil_barra_o_garga_com_mensagem_clara(perfil):
    outro = _outro_processo(perfil)
    try:
        fila = queue.Queue()
        assert core._tentar_reservar_navegador(fila) is False
        tipo, msg = fila.get_nowait()
        assert tipo == "erro" and msg == core.MSG_PERFIL_EM_USO and "Nada foi aberto" in msg
        assert not core._lock_navegador.locked()                       # devolveu o lock local: nada ficou preso
    finally:
        _matar(outro)


def test_f4_livre_o_garga_pega_os_dois_e_libera_os_dois(perfil):
    fila = queue.Queue()
    assert core._tentar_reservar_navegador(fila) is True and fila.empty()
    assert core._lock_navegador.locked() and threading.get_ident() in core._reservas_perfil
    core._liberar_navegador()
    assert not core._lock_navegador.locked() and threading.get_ident() not in core._reservas_perfil
    outro = _outro_processo(perfil, segundos=1)                         # o mutex também voltou: outro processo consegue
    _matar(outro)


def test_f4_depois_que_o_outro_sai_o_garga_entra(perfil):
    outro = _outro_processo(perfil)
    fila = queue.Queue()
    assert core._tentar_reservar_navegador(fila) is False
    _matar(outro)
    assert core._tentar_reservar_navegador(fila) is True
    core._liberar_navegador()


def test_f4_liberar_sem_reserva_do_mutex_so_solta_o_lock_local(perfil):
    """O leitor de nick do Toxi pega só o `_lock_navegador`; quem o solta (outra thread) não tem reserva de mutex."""
    assert core._lock_navegador.acquire(blocking=False)
    core._liberar_navegador()
    assert not core._lock_navegador.locked()


def test_f4_o_mutex_e_do_thread_que_reservou_e_o_proprio_thread_libera(perfil):
    resultado = {}

    def trabalho():
        resultado["pegou"] = core._tentar_reservar_navegador(queue.Queue())
        core._liberar_navegador()
    t = threading.Thread(target=trabalho)
    t.start()
    t.join(10)
    assert resultado == {"pegou": True} and not core._lock_navegador.locked()
    outro = _outro_processo(perfil, segundos=1)                         # se o mutex tivesse ficado preso, o outro não pegaria
    _matar(outro)


def test_f4_navegador_do_painel_recusa_com_a_mesma_mensagem_e_nunca_abre_o_edge(perfil, monkeypatch):
    aberturas = []
    monkeypatch.setitem(sys.modules, "playwright.sync_api", type("M", (), {"sync_playwright": lambda: aberturas.append(1)}))
    outro = _outro_processo(perfil)
    try:
        with pytest.raises(navegador.NavegadorOcupado) as e:
            navegador._abrir_real(True)
        assert str(e.value) == core.MSG_PERFIL_EM_USO and aberturas == []
    finally:
        _matar(outro)


def test_f4_scanner_e_punicao_pedem_a_reserva_pelas_funcoes_do_core():
    """Os dois motores do Garga reservam por `_tentar_reservar_navegador` (e liberam por `_liberar_navegador`): é por aí que a
    reserva entre processos vale para eles. Se alguém voltar a usar o lock direto, este teste avisa."""
    import inspect
    for motor in (core.GargaEnforcer, core.GargaWorker):
        fonte = inspect.getsource(motor.run)
        assert "_tentar_reservar_navegador(self.fila)" in fonte and "_liberar_navegador()" in fonte
        assert "_lock_navegador.acquire" not in fonte


# ------------------------------------------------------------------ F3: login do EMAC
class _PaginaEmac:
    """Página que registra qualquer coisa que o robô tente FAZER (digitar, clicar, navegar além do painel)."""

    def __init__(self):
        self.url = coletor.URL_PAINEL
        self.feito = []

    def goto(self, url, **k):
        self.feito.append(("goto", url))

    def __getattr__(self, nome):
        def anota(*a, **k):
            self.feito.append((nome,))
        return anota


class _Relogio:
    def __init__(self):
        self.t = 0.0

    def agora(self):
        return self.t

    def dormir(self, s):
        self.t += s


class _Estado:
    def __init__(self):
        self.cancelar = threading.Event()
        self.mensagens = []

    def atualizar(self, **k):
        self.mensagens.append(k.get("mensagem"))


def _core_falso(monkeypatch, pede_login):
    mostradas = []
    falso = type("C", (), {"_mostrar_janela_sync": staticmethod(lambda p: mostradas.append("mostrar")),
                           "_ocultar_janela_sync": staticmethod(lambda p: mostradas.append("ocultar"))})
    monkeypatch.setattr(coletor, "_emac_pede_login", lambda c, p: pede_login())
    return falso, mostradas


def test_f3_emac_espera_o_staff_pelo_esperar_login_e_nao_faz_nada_na_pagina(monkeypatch):
    chamadas = []
    real = login.esperar_login
    monkeypatch.setattr(login, "esperar_login", lambda *a, **k: chamadas.append(1) or real(*a, **k))
    leituras = iter([True, True, True] + [False] * 6)                   # pede login, o staff entra, 3 leituras e a confirmação
    falso, mostradas = _core_falso(monkeypatch, lambda: next(leituras))
    rel, pag, est = _Relogio(), _PaginaEmac(), _Estado()
    coletor.garantir_login_emac(falso, pag, est, invisivel=True, dormir=rel.dormir, agora=rel.agora)
    assert chamadas == [1] and mostradas == ["mostrar", "ocultar"]
    assert [x[0] for x in pag.feito] == ["goto", "goto"]                # só abriu o painel (duas vezes): não digitou nem clicou
    assert est.mensagens[0].startswith("O EMAC pediu login") and est.mensagens[-1] == "Login feito. Lendo..."


def test_f3_emac_desiste_em_10_minutos_com_permissionerror_login(monkeypatch):
    falso, mostradas = _core_falso(monkeypatch, lambda: True)
    rel, pag = _Relogio(), _PaginaEmac()
    with pytest.raises(PermissionError, match="login"):
        coletor.garantir_login_emac(falso, pag, _Estado(), invisivel=True, dormir=rel.dormir, agora=rel.agora)
    assert 600 <= rel.t <= 604 and mostradas == ["mostrar", "ocultar"]
    assert [x[0] for x in pag.feito] == ["goto"]


def test_f3_emac_cancelar_para_a_espera(monkeypatch):
    falso, _ = _core_falso(monkeypatch, lambda: True)
    est = _Estado()
    rel = _Relogio()

    def dormir(s):
        rel.dormir(s)
        est.cancelar.set()
    with pytest.raises(coletor.BuscaCancelada):
        coletor.garantir_login_emac(falso, _PaginaEmac(), est, invisivel=False, dormir=dormir, agora=rel.agora)
    assert rel.t < 10


def test_f3_emac_janela_fechada_devolve_o_erro_em_vez_de_esperar_10_minutos(monkeypatch):
    estado_leitura = iter([True, True])

    def pede():
        try:
            return next(estado_leitura)
        except StopIteration:
            raise core.NavegadorFechado()
    falso, mostradas = _core_falso(monkeypatch, pede)
    rel = _Relogio()
    with pytest.raises(core.NavegadorFechado):
        coletor.garantir_login_emac(falso, _PaginaEmac(), _Estado(), invisivel=True, dormir=rel.dormir, agora=rel.agora)
    assert rel.t < 10 and mostradas == ["mostrar", "ocultar"]


# ------------------------------------------------------------------ F3: relogin da Punição
class _PagLogin:
    def __init__(self, em_login):
        self.em_login = em_login                     # função -> bool
        self.feito = []

    def goto(self, *a, **k):
        self.feito.append("goto")

    def wait_for_timeout(self, ms):
        self.feito.append("espera")

    def bring_to_front(self):
        self.feito.append("frente")

    def __getattr__(self, nome):
        def anota(*a, **k):
            self.feito.append(nome)
        return anota


class _Ctx:
    def __init__(self, pagina):
        self.pages = [pagina]

    def new_page(self):
        return self.pages[0]


def _punicao(monkeypatch, em_login):
    m = core.GargaEnforcer(modo=core.MODO_SMURF, main_id="9000000", smurfs_ids=[], obs_principal="", obs_smurfs="", admin_id="1",
                           nivel_punicao="2 (x)", main_inativa=False, fila_eventos=queue.Queue(), evento_login=threading.Event(),
                           invisivel=False)
    pag = _PagLogin(em_login)
    ctx = _Ctx(pag)
    aberturas = []
    monkeypatch.setattr(m, "_abrir", lambda p, **k: aberturas.append(k) or ctx)
    monkeypatch.setattr(core, "_pagina_em_login", lambda pg: em_login())
    monkeypatch.setattr(core, "_fechar", lambda c: None)
    return m, pag, aberturas


def test_f3_relogin_so_conta_depois_de_ver_o_login_sair_e_nao_digita(monkeypatch):
    leituras = iter([True, True, False])
    m, pag, aberturas = _punicao(monkeypatch, lambda: next(leituras, False))
    m._relogin(None, _Ctx(pag), "https://gamersclub.com.br/player/9000000")
    tipos = [e[0] for e in list(m.fila.queue)]
    assert "login_resolvido" in tipos and len(aberturas) == 2           # reabriu o navegador do robô depois
    assert set(pag.feito) <= {"goto", "espera", "frente"}               # nunca digitou nem clicou


def test_f3_relogin_nao_aceita_pagina_que_nunca_mostrou_login(monkeypatch):
    """Se a página carregou sem login visível (ainda), isso NÃO é login resolvido: continua esperando o staff e desiste no prazo."""
    original = login.esperar_login
    monkeypatch.setattr(login, "esperar_login", lambda *a, **k: original(*a, **{**k, "espera_max_s": 0.05, "passo_s": 0.01}))
    m, pag, aberturas = _punicao(monkeypatch, lambda: False)
    with pytest.raises(RuntimeError, match="10 minutos"):
        m._relogin(None, _Ctx(pag), "https://gamersclub.com.br/player/9000000")
    assert len(aberturas) == 1                                          # não reabriu para agir: parou
    assert "login_resolvido" not in [e[0] for e in list(m.fila.queue)]


def test_f3_relogin_desiste_no_prazo_se_o_login_nao_sai(monkeypatch):
    original = login.esperar_login
    monkeypatch.setattr(login, "esperar_login", lambda *a, **k: original(*a, **{**k, "espera_max_s": 0.05, "passo_s": 0.01}))
    m, pag, aberturas = _punicao(monkeypatch, lambda: True)             # a tela de login nunca sai
    with pytest.raises(RuntimeError, match="10 minutos"):
        m._relogin(None, _Ctx(pag), "https://gamersclub.com.br/player/9000000")
    assert len(aberturas) == 1


def test_f3_relogin_que_desiste_no_meio_de_um_lote_nao_diz_que_nada_foi_aplicado(monkeypatch):
    original = login.esperar_login
    monkeypatch.setattr(login, "esperar_login", lambda *a, **k: original(*a, **{**k, "espera_max_s": 0.05, "passo_s": 0.01}))
    m, pag, aberturas = _punicao(monkeypatch, lambda: True)
    m._feitas[("9000001", "Smurf")] = {0}                               # uma conta do lote já foi punida
    with pytest.raises(RuntimeError) as e:
        m._relogin(None, _Ctx(pag), "https://gamersclub.com.br/player/9000002")
    assert str(e.value) == ("O login não foi feito em 10 minutos. O que já estava concluído está no relatório; "
                            "o restante não foi aplicado.")
    assert "Nada foi aplicado" not in str(e.value)


def test_f3_relogin_com_lote_sem_nada_feito_continua_dizendo_nada_foi_aplicado(monkeypatch):
    original = login.esperar_login
    monkeypatch.setattr(login, "esperar_login", lambda *a, **k: original(*a, **{**k, "espera_max_s": 0.05, "passo_s": 0.01}))
    m, pag, _ = _punicao(monkeypatch, lambda: True)
    m._feitas[("9000001", "Smurf")] = set()                             # chegou no alvo, nenhuma ação terminou
    with pytest.raises(RuntimeError, match="Nada foi aplicado"):
        m._relogin(None, _Ctx(pag), "https://gamersclub.com.br/player/9000001")


def test_f3_relogin_janela_fechada_pelo_staff_segue_como_antes(monkeypatch):
    m, pag, aberturas = _punicao(monkeypatch, lambda: True)
    ctx = _Ctx(pag)
    ctx.pages = []
    monkeypatch.setattr(m, "_abrir", lambda p, **k: aberturas.append(k) or ctx)
    ctx.new_page = lambda: pag
    m._relogin(None, ctx, "https://gamersclub.com.br/player/9000000")
    assert "login_resolvido" not in [e[0] for e in list(m.fila.queue)] and len(aberturas) == 2
