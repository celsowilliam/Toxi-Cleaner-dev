"""Win+V (histórico da Área de Transferência do Windows) funcionando nos campos do app.

O painel do Win+V cola mandando um Ctrl+V "injetado" para a janela, e o Flutter não o aproveita: nada é colado. Aqui,
um gancho de teclado do Windows percebe esse caso (Win+V apertado e, depois, um Ctrl+V injetado com a janela do app à
frente), lê o texto da Área de Transferência e o digita no campo que está em foco (entrada Unicode, sem tecla V).
O Ctrl+V comum (do teclado) não passa por aqui: segue como sempre. Só Windows; qualquer falha é silenciosa.
"""
from __future__ import annotations

import sys
import threading
import time

LIMITE_TEXTO = 20000          # colar algo gigante digitando seria lento: corta aqui
PAINEL_ABERTO_SEG = 60        # quanto tempo depois do Win+V um Ctrl+V injetado ainda conta como "do painel"
_MARCA = 0x54584943           # "TXIC": identifica as teclas que o próprio app injeta (o gancho as ignora)
_TITULO = "ToxiCleaner + Garga Intel"
_CLASSE = "FLUTTER_RUNNER_WIN32_WINDOW"

_instalado = False

VK_CTRL, VK_LCTRL, VK_RCTRL = 0x11, 0xA2, 0xA3
VK_LWIN, VK_RWIN, VK_V, VK_RETURN, VK_SHIFT, VK_ESC = 0x5B, 0x5C, 0x56, 0x0D, 0x10, 0x1B


def eventos_de_texto(texto: str):
    """Texto -> lista de ('u', unidade UTF-16) e ('enter',). Quebra de linha vira Shift+Enter (nova linha no campo
    de várias linhas); caracteres de controle são descartados."""
    saida = []
    texto = (texto or "")[:LIMITE_TEXTO].replace("\r\n", "\n").replace("\r", "\n")
    for ch in texto:
        if ch == "\n":
            saida.append(("enter",))
        elif ch == "\t" or ord(ch) >= 32:
            dados = ch.encode("utf-16-le")
            for i in range(0, len(dados), 2):
                saida.append(("u", int.from_bytes(dados[i:i + 2], "little")))
    return saida


class _Estado:
    """Decide quando um Ctrl+V injetado é do painel do Win+V (puro, testável)."""

    def __init__(self, agora=time.monotonic):
        self.agora = agora
        self.win = False
        self.painel_desde = None

    def tecla(self, vk, descendo, injetada, janela_do_app):
        """Devolve True quando é hora de colar o histórico por conta própria."""
        if vk in (VK_LWIN, VK_RWIN):
            self.win = descendo
            return False
        if not descendo:
            return False
        if vk == VK_V and not injetada:
            if self.win:
                self.painel_desde = self.agora()      # Win+V: o painel abriu
            else:
                self.painel_desde = None              # Ctrl+V do teclado: o Flutter cola sozinho
            return False
        if vk == VK_ESC:
            self.painel_desde = None
            return False
        if vk == VK_V and injetada and self.painel_desde is not None:
            aberto = self.agora() - self.painel_desde <= PAINEL_ABERTO_SEG
            self.painel_desde = None
            return bool(aberto and janela_do_app)
        return False


def ler_texto_da_area():
    """Texto da Área de Transferência (CF_UNICODETEXT) ou ''."""
    import ctypes

    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.OpenClipboard.argtypes = [ctypes.c_void_p]
    u.GetClipboardData.argtypes = [ctypes.c_uint]
    u.GetClipboardData.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return ""
    try:
        h = u.GetClipboardData(13)
        if not h:
            return ""
        p = k.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def digitar(eventos):
    """Envia os eventos ao campo em foco (entrada Unicode; teclas marcadas para o gancho as ignorar)."""
    import ctypes
    import ctypes.wintypes as wt

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wt.DWORD), ("u", _U)]

    def tecla(vk=0, scan=0, flags=0):
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(vk, scan, flags, 0, _MARCA)
        return i

    seq = []
    for ev in eventos:
        if ev[0] == "u":
            seq += [tecla(0, ev[1], 4), tecla(0, ev[1], 4 | 2)]
        else:
            seq += [tecla(VK_SHIFT), tecla(VK_RETURN), tecla(VK_RETURN, 0, 2), tecla(VK_SHIFT, 0, 2)]
    u = ctypes.windll.user32
    u.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int]
    for ini in range(0, len(seq), 200):
        if not janela_do_app_na_frente():     # o foco saiu no meio da colagem: o resto não vai para a outra janela
            return
        lote = seq[ini:ini + 200]
        u.SendInput(len(lote), (INPUT * len(lote))(*lote), ctypes.sizeof(INPUT))
        time.sleep(0.005)


def colar_do_historico():
    time.sleep(0.12)      # o painel do Windows ainda está acertando a Área de Transferência e soltando o Ctrl
    texto = ler_texto_da_area()
    if texto and janela_do_app_na_frente():     # o foco pode ter mudado: nunca digitar o texto em outra janela
        digitar(eventos_de_texto(texto))


def eh_janela_do_app(titulo, classe):
    """Só a janela do app: uma pasta ou aba do navegador com 'ToxiCleaner' no nome não conta."""
    return classe == _CLASSE and (titulo or "").startswith(_TITULO)


def janela_do_app_na_frente():
    import ctypes

    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    u.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    h = u.GetForegroundWindow()
    titulo, classe = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
    u.GetWindowTextW(h, titulo, 200)
    u.GetClassNameW(h, classe, 200)
    return eh_janela_do_app(titulo.value, classe.value)


def instalar():
    """Liga o gancho em uma thread própria. Não faz nada fora do Windows e nunca levanta erro."""
    global _instalado
    if sys.platform != "win32" or _instalado:
        return
    _instalado = True     # dois ganchos colariam tudo em dobro
    threading.Thread(target=_gancho, daemon=True, name="colar-historico").start()


def _gancho():
    try:
        import ctypes
        import ctypes.wintypes as wt

        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        proc_t = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)

        class KB(ctypes.Structure):
            _fields_ = [("vk", wt.DWORD), ("sc", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                        ("extra", ctypes.c_size_t)]

        k.GetModuleHandleW.restype = ctypes.c_void_p
        u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
        u.CallNextHookEx.restype = ctypes.c_ssize_t
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_t, wt.HINSTANCE, wt.DWORD]
        u.SetWindowsHookExW.restype = ctypes.c_void_p
        estado = _Estado()

        def proc(n, w, l):
            try:
                if n >= 0:
                    t = ctypes.cast(l, ctypes.POINTER(KB)).contents
                    if t.extra != _MARCA and t.vk in (VK_LWIN, VK_RWIN, VK_V, VK_ESC):
                        descendo = w in (0x100, 0x104)
                        injetada = bool(t.flags & 0x10)
                        no_app = descendo and t.vk == VK_V and injetada and janela_do_app_na_frente()
                        if estado.tecla(t.vk, descendo, injetada, no_app):
                            threading.Thread(target=colar_do_historico, daemon=True).start()
            except Exception:
                pass
            return u.CallNextHookEx(None, n, w, l)

        cb = proc_t(proc)
        if not u.SetWindowsHookExW(13, cb, k.GetModuleHandleW(None), 0):
            return
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
    except Exception:
        pass
