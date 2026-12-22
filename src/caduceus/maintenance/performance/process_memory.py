"""
Processos

Lê, só em leitura, os processos em execução e a memória que cada programa está a usar (o conjunto de
trabalho, em bytes), somada por ficheiro executável: um programa com vários processos (um navegador,
o Discord) conta como um só. Na memória, os processos que o Windows não deixa inspecionar ficam de
fora.
"""

import ctypes
import os
from ctypes import wintypes

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_MAX_PROCESSES = 4096
_MAX_PATH_CHARS = 32768
_TH32CS_SNAPPROCESS = 0x2
_INVALID_HANDLE = ctypes.c_void_p(-1).value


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


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_enum_processes = _kernel32.K32EnumProcesses
_enum_processes.argtypes = [
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
_enum_processes.restype = wintypes.BOOL
_open_process = _kernel32.OpenProcess
_open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_open_process.restype = wintypes.HANDLE
_close_handle = _kernel32.CloseHandle
_close_handle.argtypes = [wintypes.HANDLE]
_close_handle.restype = wintypes.BOOL
_image_name = _kernel32.QueryFullProcessImageNameW
_image_name.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
_image_name.restype = wintypes.BOOL
_memory_info = _kernel32.K32GetProcessMemoryInfo
_memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemoryCounters), wintypes.DWORD]
_memory_info.restype = wintypes.BOOL


class _ProcessEntry(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.DWORD),
        ("usage", wintypes.DWORD),
        ("process_id", wintypes.DWORD),
        ("default_heap_id", ctypes.c_size_t),
        ("module_id", wintypes.DWORD),
        ("threads", wintypes.DWORD),
        ("parent_process_id", wintypes.DWORD),
        ("priority", ctypes.c_long),
        ("flags", wintypes.DWORD),
        ("exe_file", ctypes.c_wchar * 260),
    )


_snapshot_processes = _kernel32.CreateToolhelp32Snapshot
_snapshot_processes.argtypes = [wintypes.DWORD, wintypes.DWORD]
_snapshot_processes.restype = wintypes.HANDLE
_first_process = _kernel32.Process32FirstW
_first_process.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
_next_process = _kernel32.Process32NextW
_next_process.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]


def running_processes() -> list[tuple[int, int, str]]:
    """Os processos em execução, como (identificador, identificador do pai, nome do executável)."""
    snapshot = _snapshot_processes(_TH32CS_SNAPPROCESS, 0)
    if snapshot == _INVALID_HANDLE:
        return []
    processes: list[tuple[int, int, str]] = []
    entry = _ProcessEntry(size=ctypes.sizeof(_ProcessEntry))
    found = _first_process(snapshot, ctypes.byref(entry))
    while found:
        processes.append((entry.process_id, entry.parent_process_id, entry.exe_file.lower()))
        found = _next_process(snapshot, ctypes.byref(entry))
    _close_handle(snapshot)
    return processes


def _process_ids() -> list[int]:
    ids = (wintypes.DWORD * _MAX_PROCESSES)()
    returned = wintypes.DWORD()
    if not _enum_processes(ids, ctypes.sizeof(ids), ctypes.byref(returned)):
        return []
    return list(ids[: returned.value // ctypes.sizeof(wintypes.DWORD)])


def _executable_and_memory(process_id: int) -> tuple[str, int] | None:
    handle = _open_process(_PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    if not handle:
        return None
    try:
        path = ctypes.create_unicode_buffer(_MAX_PATH_CHARS)
        length = wintypes.DWORD(_MAX_PATH_CHARS)
        counters = _MemoryCounters(cb=ctypes.sizeof(_MemoryCounters))
        if not _image_name(handle, 0, path, ctypes.byref(length)):
            return None
        if not _memory_info(handle, ctypes.byref(counters), counters.cb):
            return None
        return os.path.normcase(path.value), counters.working_set_size
    finally:
        _close_handle(handle)


def memory_by_executable() -> dict[str, int]:
    """Bytes de memória em uso, por caminho do executável (em minúsculas e com `\\`)."""
    totals: dict[str, int] = {}
    for process_id in _process_ids():
        found = _executable_and_memory(process_id)
        if found is not None:
            path, size = found
            totals[path] = totals.get(path, 0) + size
    return totals
