"""Diz se tem vídeo ou jogo ocupando o monitor inteiro.

Olha a janela com foco e também a que está de fato no meio da tela: jogo às vezes
continua desenhando por cima mesmo depois que o foco escapa para a área de trabalho.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

# A área de trabalho e a barra de tarefas também cobrem a tela, mas não são filme nem jogo.
FUNDO = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _user32():
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    return user32


def tela_cheia() -> bool:
    if sys.platform != "win32":
        return True
    user32 = _user32()
    if _cobre_o_monitor(user32, user32.GetForegroundWindow()):
        return True
    meio = wintypes.POINT(user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2)
    no_meio = user32.WindowFromPoint(meio)
    return bool(no_meio) and _cobre_o_monitor(user32, user32.GetAncestor(no_meio, 2))


def _cobre_o_monitor(user32, janela) -> bool:
    if not janela:
        return False
    classe = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(janela, classe, 256)
    if classe.value in FUNDO:
        return False
    caixa = wintypes.RECT()
    if not user32.GetWindowRect(janela, ctypes.byref(caixa)):
        return False
    monitor = user32.MonitorFromWindow(janela, 2)
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    tela = info.rcMonitor
    return (
        caixa.left <= tela.left
        and caixa.top <= tela.top
        and caixa.right >= tela.right
        and caixa.bottom >= tela.bottom
    )


def ja_aberto(nome: str = "AdonLuz") -> bool:
    """Segura um mutex com nome. Se já existe, outro Adon Luz está rodando."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _mutex.append(kernel32.CreateMutexW(None, False, f"Local\\{nome}"))
    return kernel32.GetLastError() == 183


_mutex: list = []
