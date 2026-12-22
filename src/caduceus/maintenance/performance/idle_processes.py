"""
Processos parados e em segundo plano

Lista os programas do utilizador que estão bloqueados (a janela deixou de responder) ou a correr em
segundo plano, sem janela, e fecha os que o utilizador escolher. Nunca entram os processos do
Windows e dos serviços, o explorador, as consolas, o software de segurança, o próprio Caduceus, nem
os programas com janela aberta e o que eles lançaram. A lista é sugestão: fechar perde o que não
estiver guardado, por isso nada vem marcado e a ação pede confirmação.
"""

import ctypes
import os
import re
import time
from collections.abc import Sequence
from ctypes import wintypes
from dataclasses import dataclass

from caduceus.config import IDLE_PROCESS_MIN_MB, PROCESS_SAMPLE_SECONDS
from caduceus.maintenance.actions import Action, Outcome, Report, Row, Step
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.performance.free_standby import free_standby_memory
from caduceus.maintenance.performance.process_memory import running_processes
from caduceus.maintenance.powershell import json_records, run_powershell

_BYTES_PER_MB = 1024 * 1024
_FILETIME_PER_SECOND = 10_000_000
_QUERY_LIMITED_INFORMATION = 0x1000
_TERMINATE = 0x1
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x80
_MAX_PATH_CHARS = 32768
_ROW_KEY = "performance.processes.result"
_FREED_KEY = "performance.processes.gain"
_PROTECTED_NAMES = frozenset(
    {
        "explorer.exe",
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "conhost.exe",
        "openconsole.exe",
        "windowsterminal.exe",
    }
)
_SECURITY_FOLDERS = (
    "\\windows defender",
    "\\norton",
    "\\avast",
    "\\avg\\",
    "\\mcafee",
    "\\kaspersky",
    "\\bitdefender",
    "\\eset\\",
    "\\fortinet\\",
    "\\malwarebytes",
)
_GPU_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; ConvertTo-Json -InputObject "
    "@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine "
    "-Filter 'UtilizationPercentage > 0' | Select-Object Name, UtilizationPercentage) -Compress"
)
_GPU_INSTANCE = re.compile(r"^pid_(\d+)_")


@dataclass(frozen=True)
class Process:
    process_id: int
    parent_id: int
    name: str
    path: str  # vazio quando o Windows não deixa inspecionar
    session_id: int
    memory_bytes: int = 0
    cpu_percent: int = 0
    gpu_percent: int = 0


@dataclass(frozen=True)
class BackgroundProcess:
    """Um programa que se pode fechar, com todos os seus processos somados."""

    path: str
    process_ids: tuple[int, ...]
    memory_bytes: int
    cpu_percent: int
    gpu_percent: int
    frozen: bool


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_open_process = _kernel32.OpenProcess
_open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_open_process.restype = wintypes.HANDLE
_close_handle = _kernel32.CloseHandle
_close_handle.argtypes = [wintypes.HANDLE]
_image_name = _kernel32.QueryFullProcessImageNameW
_image_name.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
_process_times = _kernel32.GetProcessTimes
_process_times.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
_session_id = _kernel32.ProcessIdToSessionId
_session_id.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_terminate = _kernel32.TerminateProcess
_terminate.argtypes = [wintypes.HANDLE, wintypes.UINT]
_memory_info = _kernel32.K32GetProcessMemoryInfo

_user32 = ctypes.WinDLL("user32")
_WindowCallback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_enum_windows = _user32.EnumWindows
_enum_windows.argtypes = [_WindowCallback, wintypes.LPARAM]
_is_visible = _user32.IsWindowVisible
_is_visible.argtypes = [wintypes.HWND]
_is_hung = _user32.IsHungAppWindow
_is_hung.argtypes = [wintypes.HWND]
_title_length = _user32.GetWindowTextLengthW
_title_length.argtypes = [wintypes.HWND]
_window_style = _user32.GetWindowLongW
_window_style.argtypes = [wintypes.HWND, ctypes.c_int]
_window_process = _user32.GetWindowThreadProcessId
_window_process.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


class _MemoryCounters(ctypes.Structure):
    _fields_ = (
        ("cb", wintypes.DWORD),
        ("page_fault_count", wintypes.DWORD),
        ("peak_working_set_size", ctypes.c_size_t),
        ("working_set_size", ctypes.c_size_t),
        ("quota_peak_paged_pool_usage", ctypes.c_size_t),
        ("quota_paged_pool_usage", ctypes.c_size_t),
        ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
        ("quota_non_paged_pool_usage", ctypes.c_size_t),
        ("pagefile_usage", ctypes.c_size_t),
        ("peak_pagefile_usage", ctypes.c_size_t),
    )


_memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemoryCounters), wintypes.DWORD]


def _path_of(handle: int) -> str:
    path = ctypes.create_unicode_buffer(_MAX_PATH_CHARS)
    length = wintypes.DWORD(_MAX_PATH_CHARS)
    return path.value if _image_name(handle, 0, path, ctypes.byref(length)) else ""


def _cpu_and_memory(process_id: int) -> tuple[str, float, int] | None:
    """O executável, os segundos de CPU gastos até agora e a memória em uso."""
    handle = _open_process(_QUERY_LIMITED_INFORMATION, False, process_id)
    if not handle:
        return None
    try:
        created, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
        counters = _MemoryCounters(cb=ctypes.sizeof(_MemoryCounters))
        if not _process_times(
            handle,
            ctypes.byref(created),
            ctypes.byref(ended),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ) or not _memory_info(handle, ctypes.byref(counters), counters.cb):
            return None
        busy = sum((t.dwHighDateTime << 32) + t.dwLowDateTime for t in (kernel, user))
        return _path_of(handle), busy / _FILETIME_PER_SECOND, counters.working_set_size
    finally:
        _close_handle(handle)


def _session_of(process_id: int) -> int:
    session = wintypes.DWORD()
    return session.value if _session_id(process_id, ctypes.byref(session)) else -1


def _app_windows() -> tuple[set[int], set[int]]:
    """Os processos com uma janela de aplicação visível e, desses, os que não respondem."""
    with_window: set[int] = set()
    hung: set[int] = set()

    def visit(window: int, _parameter: int) -> bool:
        if (
            _is_visible(window)
            and _title_length(window)
            and not _window_style(window, _GWL_EXSTYLE) & _WS_EX_TOOLWINDOW
        ):
            process_id = wintypes.DWORD()
            _window_process(window, ctypes.byref(process_id))
            with_window.add(process_id.value)
            if _is_hung(window):
                hung.add(process_id.value)
        return True

    _enum_windows(_WindowCallback(visit), 0)
    return with_window, hung


def _gpu_percentages() -> dict[int, int]:
    """A percentagem de GPU de cada processo; vazio se o Windows não a der."""
    usage: dict[int, int] = {}
    for record in json_records(run_powershell(_GPU_SCRIPT)) or []:
        match = _GPU_INSTANCE.match(str(record.get("Name", "")))
        value = record.get("UtilizationPercentage")
        if match and isinstance(value, int):
            process_id = int(match.group(1))
            usage[process_id] = min(usage.get(process_id, 0) + value, 100)
    return usage


def _snapshot() -> list[Process]:
    """Os processos em execução, com o CPU medido durante `PROCESS_SAMPLE_SECONDS`."""
    listed = running_processes()
    before = {pid: _cpu_and_memory(pid) for pid, _parent, _name in listed}
    started = time.monotonic()
    gpu = _gpu_percentages()
    while time.monotonic() - started < PROCESS_SAMPLE_SECONDS:
        checkpoint()
        time.sleep(0.05)
    elapsed = time.monotonic() - started
    processors = os.cpu_count() or 1
    found: list[Process] = []
    for process_id, parent_id, name in listed:
        first, last = before[process_id], _cpu_and_memory(process_id)
        path, memory, cpu = "", 0, 0
        if first is not None and last is not None and first[0] == last[0]:
            path, memory = last[0], last[2]
            cpu = round(max(0.0, last[1] - first[1]) * 100 / (elapsed * processors))
        found.append(
            Process(
                process_id,
                parent_id,
                name,
                path,
                _session_of(process_id),
                memory,
                cpu,
                gpu.get(process_id, 0),
            )
        )
    return found


def _ancestors(process_id: int, parents: dict[int, int]) -> list[int]:
    found: list[int] = []
    current = parents.get(process_id)
    # Um identificador reutilizado pode fechar um ciclo
    while current and current != process_id and current not in found:
        found.append(current)
        current = parents.get(current)
    return found


def _is_protected(process: Process, windows_folder: str) -> bool:
    path = process.path.casefold()
    return (
        not path
        or process.name.casefold() in _PROTECTED_NAMES
        or path.startswith(windows_folder.casefold().rstrip("\\") + "\\")
        or any(folder in path for folder in _SECURITY_FOLDERS)
    )


def select_background(
    processes: Sequence[Process],
    with_window: set[int],
    hung: set[int],
    own_id: int,
    windows_folder: str,
) -> list[BackgroundProcess]:
    """A regra do que se pode fechar, do que mais memória usa para o que menos usa."""
    parents = {p.process_id: p.parent_id for p in processes}
    names = {p.process_id: p.name.casefold() for p in processes}
    own_session = next((p.session_id for p in processes if p.process_id == own_id), None)
    own_tree = {own_id, *_ancestors(own_id, parents)}

    def launched_by_window(process_id: int) -> bool:
        for ancestor in _ancestors(process_id, parents):
            # O explorador lança quase tudo: as janelas dele não protegem o que abriu
            if names.get(ancestor) == "explorer.exe":
                return False
            if ancestor in with_window:
                return True
        return False

    groups: dict[str, list[Process]] = {}
    for process in processes:
        if (
            process.session_id != own_session
            or process.process_id in own_tree
            or own_id in _ancestors(process.process_id, parents)
            or _is_protected(process, windows_folder)
        ):
            continue
        groups.setdefault(process.path.casefold(), []).append(process)

    found: list[BackgroundProcess] = []
    for group in groups.values():
        frozen = [p for p in group if p.process_id in hung]
        in_use = any(p.process_id in with_window or launched_by_window(p.process_id) for p in group)
        if in_use and not frozen:
            continue
        chosen = frozen or group
        memory = sum(p.memory_bytes for p in chosen)
        cpu = min(sum(p.cpu_percent for p in chosen), 100)
        gpu = min(sum(p.gpu_percent for p in chosen), 100)
        if frozen or memory >= IDLE_PROCESS_MIN_MB * _BYTES_PER_MB or cpu or gpu:
            ids = tuple(p.process_id for p in chosen)
            found.append(BackgroundProcess(chosen[0].path, ids, memory, cpu, gpu, bool(frozen)))
    return sorted(found, key=lambda p: (not p.frozen, -p.memory_bytes))


def find_background_processes() -> list[BackgroundProcess]:
    with_window, hung = _app_windows()
    return select_background(
        _snapshot(), with_window, hung, os.getpid(), os.environ.get("WINDIR", r"C:\Windows")
    )


def _close(process_id: int, path: str) -> bool:
    """Termina o processo, se ainda for o mesmo executável. Um que já saiu conta como fechado."""
    handle = _open_process(_TERMINATE | _QUERY_LIMITED_INFORMATION, False, process_id)
    if not handle:
        return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER: o processo já não existe
    try:
        if _path_of(handle).casefold() != path.casefold():
            return True  # o identificador já é de outro programa, que não se toca
        return bool(_terminate(handle, 1))
    finally:
        _close_handle(handle)


def free_resources(processes: Sequence[BackgroundProcess], *, standby: bool) -> Action:
    """Fecha os programas escolhidos e, se pedido, esvazia depois a memória em standby."""

    def run(report: Report) -> Outcome:
        closed: list[BackgroundProcess] = []
        failures: list[str] = []
        for index, process in enumerate(processes):
            step = {"path": process.path}
            report(Step("performance.processes.step", index, len(processes), step))
            results = [_close(process_id, process.path) for process_id in process.process_ids]
            if all(results):
                closed.append(process)
            else:
                failures.append(process.path)
        freed = sum(process.memory_bytes for process in closed)
        rows: tuple[Row, ...] = (Row(_ROW_KEY, len(closed), freed),) if processes else ()
        admin_required: tuple[str, ...] = ()
        if standby:
            purged = free_standby_memory(report)
            rows += purged.rows
            freed += purged.bytes_freed
            failures += purged.failures
            admin_required = purged.admin_required
        return Outcome(
            len(closed), freed, tuple(failures), admin_required, rows, freed_key=_FREED_KEY
        )

    return run
