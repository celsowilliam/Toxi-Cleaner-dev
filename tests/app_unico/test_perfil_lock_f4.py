"""F4: um perfil, um dono, entre processos (mutex nomeado por perfil) somado ao lock local do core."""
import os
import subprocess
import sys
import threading
import time

import pytest

from app_unico import config
from toxigarga_core.seguranca.perfil_lock import PerfilOcupado, ReservaPerfil, nome_do_mutex, usar_perfil


@pytest.fixture
def perfil(tmp_path):
    p = tmp_path / ("PerfilGarga_%d" % time.time_ns())
    p.mkdir()
    return str(p)


def _outro_processo(perfil, segundos=6, abandonar=False):
    """Sobe um processo que PEGA o perfil e segura; devolve o Popen depois de ele confirmar que pegou."""
    codigo = (
        "import sys, time, os; sys.path.insert(0, %r)\n"
        "from toxigarga_core.seguranca.perfil_lock import ReservaPerfil\n"
        "r = ReservaPerfil(%r)\n"
        "print(r.adquirir(2), flush=True)\n"
        "%s\n" % (config.RAIZ_REPOSITORIO, perfil, "os._exit(0)" if abandonar else "time.sleep(%d)" % segundos))
    p = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "True"
    return p


def _matar(p):
    p.kill()
    p.wait()


def test_f4_o_nome_vem_do_caminho_real_do_perfil(perfil):
    assert nome_do_mutex(perfil) == nome_do_mutex(perfil.upper()) == nome_do_mutex(perfil + os.sep + ".")
    assert nome_do_mutex(perfil) != nome_do_mutex(perfil + "_outro")
    assert nome_do_mutex(perfil).startswith("Local\\ToxiGargaPerfil.")
    assert perfil not in nome_do_mutex(perfil)                     # o caminho não vaza para o nome do objeto


def test_f4_dois_processos_no_mesmo_perfil_o_segundo_recusa(perfil):
    dono = _outro_processo(perfil)
    try:
        r = ReservaPerfil(perfil)
        assert r.adquirir(0.5) is False                            # esperou 0,5 s e desistiu: não mexe no navegador
        r.liberar()
    finally:
        _matar(dono)


def test_f4_o_segundo_espera_e_entra_quando_o_primeiro_sai(perfil):
    dono = _outro_processo(perfil, segundos=2)
    try:
        r = ReservaPerfil(perfil)
        t0 = time.monotonic()
        assert r.adquirir(10) is True and time.monotonic() - t0 >= 1.0     # esperou o dono sair
        r.liberar()
    finally:
        _matar(dono)


def test_f4_perfis_diferentes_nao_se_bloqueiam(perfil, tmp_path):
    outro = str(tmp_path / "PerfilApp_x")
    os.makedirs(outro)
    dono = _outro_processo(perfil)
    try:
        r = ReservaPerfil(outro)
        assert r.adquirir(0.5) is True
        r.liberar()
    finally:
        _matar(dono)


def test_f4_dono_que_morreu_sem_liberar_nao_trava_o_perfil(perfil):
    dono = _outro_processo(perfil, abandonar=True)                # sai com o mutex na mão (os._exit)
    dono.wait(10)
    r = ReservaPerfil(perfil)
    assert r.adquirir(3) is True                                   # mutex abandonado: o próximo segue
    r.liberar()


def test_f4_outra_thread_do_mesmo_processo_tambem_espera(perfil):
    a = ReservaPerfil(perfil)
    assert a.adquirir(1)
    resultado = []

    def outra():
        b = ReservaPerfil(perfil)
        resultado.append(b.adquirir(0.4))
        b.liberar()
    t = threading.Thread(target=outra)
    t.start()
    t.join(10)
    a.liberar()
    assert resultado == [False]


def test_f4_soma_com_o_lock_local_e_devolve_o_mutex_se_o_local_falhar(perfil):
    local = threading.Lock()
    local.acquire()                                                # outra automação do MESMO processo já está com o navegador
    r = ReservaPerfil(perfil, lock_local=local)
    assert r.adquirir(0.3) is False
    # o mutex entre processos NÃO pode ter ficado preso: outro processo consegue pegar o perfil
    codigo = ("import sys; sys.path.insert(0, %r)\nfrom toxigarga_core.seguranca.perfil_lock import ReservaPerfil\n"
              "print(ReservaPerfil(%r).adquirir(1))\n" % (config.RAIZ_REPOSITORIO, perfil))
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=30).stdout.strip()
    assert saida == "True"
    local.release()


def test_f4_com_os_dois_livres_pega_os_dois_e_libera_os_dois(perfil):
    local = threading.Lock()
    r = ReservaPerfil(perfil, lock_local=local)
    assert r.adquirir(1) is True and local.locked()
    r.liberar()
    assert not local.locked()
    assert ReservaPerfil(perfil).adquirir(0.3) is True             # e o mutex voltou


def test_f4_usar_perfil_recusa_com_erro_claro_e_nunca_roda_o_corpo(perfil):
    dono = _outro_processo(perfil)
    rodou = []
    try:
        with pytest.raises(PerfilOcupado):
            with usar_perfil(perfil, espera_s=0.3):
                rodou.append(1)
        assert rodou == []
    finally:
        _matar(dono)


def test_f4_usar_perfil_libera_mesmo_se_o_corpo_levantar(perfil):
    with pytest.raises(RuntimeError):
        with usar_perfil(perfil, espera_s=1):
            raise RuntimeError("falhou no meio")
    codigo = ("import sys; sys.path.insert(0, %r)\nfrom toxigarga_core.seguranca.perfil_lock import ReservaPerfil\n"
              "print(ReservaPerfil(%r).adquirir(1))\n" % (config.RAIZ_REPOSITORIO, perfil))
    assert subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=30).stdout.strip() == "True"


def test_f4_usa_o_lock_do_core_de_verdade_sem_abrir_navegador():
    """O `_lock_navegador` do core é o `threading.Lock` que a reserva soma: existe e é um lock (não é aberto nada)."""
    from modulos.garga import core
    assert hasattr(core._lock_navegador, "acquire") and hasattr(core._lock_navegador, "release")
