"""
Fechar e reabrir o Explorer

Fecha a shell da sessão atual pelo comando «Sair do Explorer», para o Windows não a relançar
antes de a cache de ícones poder ser limpa. Volta a abrir o Explorer com o token da shell que
fechou, para não ficar com os privilégios de administrador do Caduceus, e espera pela barra de
tarefas. Usado pela limpeza da cache de ícones.
"""

import ctypes
import os
import time
from ctypes import wintypes

from caduceus.config import EXPLORER_EXE

_EXIT_EXPLORER = 0x05B4  # mensagem usada por «Sair do Explorer» na barra de tarefas
_SYNCHRONIZE = 0x00100000
_PROCESS_TERMINATE = 0x0001
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_TOKEN_DUPLICATE = 0x0002
# Consultar, duplicar, atribuir a um processo e ajustar a sessão e as permissões por omissão
_TOKEN_RIGHTS_TO_START_PROCESS = 0x018B
_SECURITY_IMPERSONATION = 2
_TOKEN_PRIMARY = 1
_CREATE_UNICODE_ENVIRONMENT = 0x00000400
_WAIT_SECONDS = 5

_user32 = ctypes.WinDLL("user32")
_find_window = _user32.FindWindowW
_find_window.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_find_window.restype = wintypes.HWND
_find_next_window = _user32.FindWindowExW
_find_next_window.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
_find_next_window.restype = wintypes.HWND
_is_window_visible = _user32.IsWindowVisible
_is_window_visible.argtypes = [wintypes.HWND]
_is_window_visible.restype = wintypes.BOOL
_get_shell_window = _user32.GetShellWindow
_get_shell_window.restype = wintypes.HWND
_window_process = _user32.GetWindowThreadProcessId
_window_process.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_window_process.restype = wintypes.DWORD
_post_message = _user32.PostMessageW
_post_message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_post_message.restype = wintypes.BOOL

_kernel32 = ctypes.WinDLL("kernel32")
_open_process = _kernel32.OpenProcess
_open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_open_process.restype = wintypes.HANDLE
_wait = _kernel32.WaitForSingleObject
_wait.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_wait.restype = wintypes.DWORD
_terminate = _kernel32.TerminateProcess
_terminate.argtypes = [wintypes.HANDLE, wintypes.UINT]
_terminate.restype = wintypes.BOOL
_close_handle = _kernel32.CloseHandle
_close_handle.argtypes = [wintypes.HANDLE]


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


_advapi32 = ctypes.WinDLL("advapi32")
_open_token = _advapi32.OpenProcessToken
_open_token.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_open_token.restype = wintypes.BOOL
_duplicate_token = _advapi32.DuplicateTokenEx
_duplicate_token.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.POINTER(wintypes.HANDLE),
]
_duplicate_token.restype = wintypes.BOOL
_create_process_with_token = _advapi32.CreateProcessWithTokenW
_create_process_with_token.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(_StartupInfo),
    ctypes.POINTER(_ProcessInformation),
]
_create_process_with_token.restype = wintypes.BOOL

_userenv = ctypes.WinDLL("userenv")
_create_environment = _userenv.CreateEnvironmentBlock
_create_environment.argtypes = [
    ctypes.POINTER(ctypes.c_void_p),
    wintypes.HANDLE,
    wintypes.BOOL,
]
_create_environment.restype = wintypes.BOOL
_destroy_environment = _userenv.DestroyEnvironmentBlock
_destroy_environment.argtypes = [ctypes.c_void_p]


def shell_token() -> int | None:
    """Copia o token da shell aberta, a entregar depois a `start_explorer`."""
    window = _get_shell_window()
    pid = wintypes.DWORD()
    if not window or not _window_process(window, ctypes.byref(pid)):
        return None
    process = _open_process(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not process:
        return None
    original = wintypes.HANDLE()
    token = wintypes.HANDLE()
    try:
        if not _open_token(process, _TOKEN_DUPLICATE, ctypes.byref(original)):
            return None
        try:
            _duplicate_token(
                original,
                _TOKEN_RIGHTS_TO_START_PROCESS,
                None,
                _SECURITY_IMPERSONATION,
                _TOKEN_PRIMARY,
                ctypes.byref(token),
            )
        finally:
            _close_handle(original)
    finally:
        _close_handle(process)
    return token.value


def stop_explorer() -> bool:
    """Fecha a shell e devolve se o processo saiu.

    Não fecha nada se houver uma cópia de ficheiros à vista. Um processo que fique vivo depois de
    a barra desaparecer é terminado, porque bloqueia a shell seguinte. Quem chama tem de chamar
    sempre `start_explorer`, mesmo quando a resposta é negativa.
    """
    tray = _find_window("Shell_TrayWnd", None)
    if not tray:
        return not _get_shell_window()
    if _copying_files():
        return False
    pid = wintypes.DWORD()
    if not _window_process(tray, ctypes.byref(pid)):
        return False
    process = _open_process(_SYNCHRONIZE | _PROCESS_TERMINATE, False, pid.value)
    if not process:
        return False
    try:
        if not _post_message(tray, _EXIT_EXPLORER, 0, 0):
            return False
        if _wait(process, _WAIT_SECONDS * 1000) == 0:
            return True
        if _find_window("Shell_TrayWnd", None):
            return False  # ignorou o pedido e continua a funcionar
        return bool(_terminate(process, 0)) and _wait(process, _WAIT_SECONDS * 1000) == 0
    finally:
        _close_handle(process)


def _copying_files() -> bool:
    window = None
    while window := _find_next_window(None, window, "OperationStatusWindow", None):
        if _is_window_visible(window):
            return True
    return False


def start_explorer(token: int | None) -> bool:
    """Devolve se a barra de tarefas já está de volta, mesmo que o Windows a tenha relançado.

    Fecha o token recebido.
    """
    try:
        if _find_window("Shell_TrayWnd", None):
            return True
        if not _get_shell_window() and not _launch_explorer(token):
            return False
        deadline = time.monotonic() + _WAIT_SECONDS
        while time.monotonic() < deadline:
            if _find_window("Shell_TrayWnd", None):
                return True
            time.sleep(0.1)
        return False
    finally:
        if token:
            _close_handle(token)


def _launch_explorer(token: int | None) -> bool:
    executable = os.path.join(os.environ.get("WINDIR", ""), EXPLORER_EXE)
    if not os.path.isabs(executable):
        return False
    if token and _launch_with_token(executable, token):
        return True
    # O token só se pode usar como administrador. Sem ele, não há privilégios a retirar
    try:
        os.startfile(executable)
    except OSError:
        return False
    return True


def _launch_with_token(executable: str, token: int) -> bool:
    environment = ctypes.c_void_p()
    if not _create_environment(ctypes.byref(environment), token, False):
        return False
    startup = _StartupInfo(cb=ctypes.sizeof(_StartupInfo))
    process = _ProcessInformation()
    try:
        created = _create_process_with_token(
            token,
            0,
            executable,
            None,
            _CREATE_UNICODE_ENVIRONMENT,
            environment,
            os.path.dirname(executable),
            ctypes.byref(startup),
            ctypes.byref(process),
        )
    finally:
        _destroy_environment(environment)
    if created:
        _close_handle(process.hThread)
        _close_handle(process.hProcess)
    return bool(created)
