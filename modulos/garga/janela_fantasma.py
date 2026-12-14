"""Modo fantasma de verdade: a janela do navegador do robô NÃO pode aparecer (nem na tela, nem na barra de tarefas).

Só posicionar a janela em -32000 deixa ela piscar ao abrir e, às vezes, o Windows a puxa de volta para a tela ("aparece o
Google lá embaixo"). Aqui um vigia esconde (ShowWindow SW_HIDE) toda janela de navegador cujo `--user-data-dir` é o perfil do
robô, a cada 40 ms, SALVO enquanto o staff precisa entrar (`liberar()`); `prender()` volta a esconder.

Só mexe em janelas de processos cujo comando traz o perfil do robô: o navegador do staff nunca é tocado. Fora do Windows não faz nada.
"""
from __future__ import annotations

import os
import threading

_liberada = threading.Event()        # ligado = o staff precisa ver a janela (login, 2 etapas, print)
_vigia: threading.Thread | None = None
_parar = threading.Event()
_perfis: set[str] = set()
_cache_pid: dict[int, bool] = {}
_trava = threading.Lock()
INTERVALO_S = 0.04


def _norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p)).rstrip("\\/")


def _cmdline(pid: int) -> str:
    """Linha de comando de um processo do mesmo usuário (PEB via ctypes); texto vazio se não der para ler."""
    import ctypes
    from ctypes import wintypes as w

    k32, nt = ctypes.windll.kernel32, ctypes.windll.ntdll
    h = k32.OpenProcess(0x0400 | 0x0010, False, pid)        # QUERY_INFORMATION | VM_READ
    if not h:
        return ""
    try:
        class PBI(ctypes.Structure):
            _fields_ = [("Reserved1", ctypes.c_void_p), ("PebBaseAddress", ctypes.c_void_p), ("Reserved2", ctypes.c_void_p * 2),
                        ("UniquePid", ctypes.c_void_p), ("Reserved3", ctypes.c_void_p)]

        class US(ctypes.Structure):
            _fields_ = [("Length", ctypes.c_ushort), ("Max", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]

        pbi = PBI()
        if nt.NtQueryInformationProcess(h, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), None) != 0 or not pbi.PebBaseAddress:
            return ""

        def ler(endereco, tamanho):
            buf = ctypes.create_string_buffer(tamanho)
            lidos = ctypes.c_size_t(0)
            if not k32.ReadProcessMemory(h, ctypes.c_void_p(endereco), buf, tamanho, ctypes.byref(lidos)):
                return None
            return buf.raw[:lidos.value]

        ptr = ler(pbi.PebBaseAddress + 0x20, 8)               # PEB.ProcessParameters (64 bits)
        if not ptr:
            return ""
        params = int.from_bytes(ptr, "little")
        bruto = ler(params + 0x70, ctypes.sizeof(US))         # RTL_USER_PROCESS_PARAMETERS.CommandLine
        if not bruto:
            return ""
        us = US.from_buffer_copy(bruto)
        if not us.Length or not us.Buffer:
            return ""
        texto = ler(us.Buffer, us.Length)
        return texto.decode("utf-16-le", "ignore") if texto else ""
    finally:
        k32.CloseHandle(h)


def _e_do_robo(pid: int) -> bool:
    if pid in _cache_pid:
        return _cache_pid[pid]
    linha = _cmdline(pid).lower().replace("/", "\\")
    # só vira "do robô escondido" quem traz o perfil do robô E foi aberto em modo fantasma (a marca -32000 do `_args_navegador`):
    # o navegador do staff e o do robô aberto VISÍVEL (login, punição à vista) nunca são escondidos
    sim = ("--user-data-dir" in linha and "--window-position=-32000" in linha and any(p.lower() in linha for p in _perfis))
    if linha:                       # comando ilegível não é guardado: tenta de novo na próxima volta
        _cache_pid[pid] = sim
    return sim


def _esconder_uma_volta() -> int:
    import ctypes
    from ctypes import wintypes as w

    u32 = ctypes.windll.user32
    escondidas = []
    fn = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def ver(hwnd, _):
        if not u32.IsWindowVisible(hwnd):
            return True
        classe = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(hwnd, classe, 64)
        if classe.value != "Chrome_WidgetWin_1":
            return True
        pid = w.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if _e_do_robo(pid.value):
            escondidas.append(hwnd)
        return True

    u32.EnumWindows(fn(ver), 0)
    for hwnd in escondidas:
        u32.ShowWindow(hwnd, 0)                              # SW_HIDE: some da tela e da barra de tarefas
    return len(escondidas)


def _laco():
    while not _parar.wait(INTERVALO_S):
        if _liberada.is_set():
            continue
        try:
            _esconder_uma_volta()
        except Exception:
            pass                                             # o vigia nunca derruba o app


def iniciar(perfil: str) -> bool:
    """Liga o vigia (uma vez) para o perfil informado. Idempotente."""
    global _vigia
    if os.name != "nt":
        return False
    with _trava:
        _perfis.add(_norm(perfil))
        if _vigia and _vigia.is_alive():
            return True
        _parar.clear()
        _vigia = threading.Thread(target=_laco, name="janela-fantasma", daemon=True)
        _vigia.start()
        return True


def liberar():
    """O staff precisa ver a janela agora (login, código de 2 etapas, print). O vigia para de esconder."""
    _liberada.set()
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes as w

    u32 = ctypes.windll.user32
    fn = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def mostrar(hwnd, _):
        classe = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(hwnd, classe, 64)
        if classe.value == "Chrome_WidgetWin_1":
            pid = w.DWORD(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if _cache_pid.get(pid.value) or _e_do_robo(pid.value):
                u32.ShowWindow(hwnd, 5)                      # SW_SHOW
        return True

    u32.EnumWindows(fn(mostrar), 0)


def prender():
    """Terminou o login: volta a esconder tudo (o vigia assume em até 40 ms)."""
    _liberada.clear()


def parar():
    _parar.set()
