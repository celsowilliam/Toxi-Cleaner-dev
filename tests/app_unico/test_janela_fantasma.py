import os

from modulos.garga import janela_fantasma as jf


def test_so_e_do_robo_quem_traz_o_perfil_do_robo(monkeypatch):
    jf._cache_pid.clear(); jf._perfis.clear()
    jf._perfis.add(jf._norm(r"C:\dados\PerfilGarga"))
    comandos = {1: r'msedge.exe --user-data-dir=C:\dados\PerfilGarga --no-sandbox --window-position=-32000,-32000',
                4: r'msedge.exe --user-data-dir=C:\dados\PerfilGarga --no-sandbox',     # robô aberto VISÍVEL: não esconde
                2: r'msedge.exe --profile-directory=Default',            # navegador do staff
                3: r'msedge.exe --user-data-dir=C:\Users\x\Outro'}
    monkeypatch.setattr(jf, "_cmdline", lambda pid: comandos.get(pid, ""))
    assert jf._e_do_robo(1) is True and jf._e_do_robo(2) is False and jf._e_do_robo(3) is False and jf._e_do_robo(4) is False
    assert jf._e_do_robo(99) is False and 99 not in jf._cache_pid          # ilegível: tenta de novo depois


def test_liberar_e_prender_mudam_o_estado_do_vigia():
    jf._liberada.clear()
    jf._liberada.set(); assert jf._liberada.is_set()
    jf.prender(); assert not jf._liberada.is_set()


def test_sem_windows_nao_faz_nada(monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    assert jf.iniciar("x") is False
