"""
Reciclagem

Move uma pasta para a reciclagem, e esvazia a de todas as unidades fixas (C:\\, D:\\, ...), uma a
uma, em definitivo, indicando quantos elementos e que espaço libertou. Usa a API do Windows.
"""

import ctypes
import os
import string
from ctypes import wintypes
from pathlib import Path

from caduceus.maintenance.actions import Outcome, Report, Row, Step

_DRIVE_FIXED = 3
_NO_CONFIRMATION_NO_PROGRESS_NO_SOUND = 0x1 | 0x2 | 0x4
_DELETE = 0x3
# Sem janelas, com «anular» (vai para a reciclagem) e, se não couber nela, o Windows pergunta antes
# de apagar em definitivo: FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI e
# FOF_WANTNUKEWARNING
_TO_RECYCLE_BIN = 0x4 | 0x10 | 0x40 | 0x400 | 0x4000


class _BinInfo(ctypes.Structure):
    _fields_ = (
        ("size_of_struct", wintypes.DWORD),
        ("size", ctypes.c_int64),
        ("items", ctypes.c_int64),
    )


class _FileOperation(ctypes.Structure):
    _fields_ = (
        ("window", wintypes.HWND),
        ("function", wintypes.UINT),
        ("source", ctypes.c_void_p),
        ("target", ctypes.c_void_p),
        ("flags", wintypes.WORD),
        ("aborted", wintypes.BOOL),
        ("name_mappings", ctypes.c_void_p),
        ("progress_title", wintypes.LPCWSTR),
    )


_shell32 = ctypes.WinDLL("shell32")
_file_operation = _shell32.SHFileOperationW
_file_operation.argtypes = [ctypes.POINTER(_FileOperation)]
_file_operation.restype = ctypes.c_int
_query_bin = _shell32.SHQueryRecycleBinW
_query_bin.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_BinInfo)]
_query_bin.restype = ctypes.HRESULT
_empty_bin = _shell32.SHEmptyRecycleBinW
_empty_bin.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.DWORD]
_empty_bin.restype = ctypes.HRESULT


def fixed_drives() -> list[str]:
    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    roots = [
        f"{letter}:\\" for index, letter in enumerate(string.ascii_uppercase) if mask >> index & 1
    ]
    return [root for root in roots if kernel32.GetDriveTypeW(root) == _DRIVE_FIXED]


def _query(drive: str) -> tuple[int, int]:
    info = _BinInfo(size_of_struct=ctypes.sizeof(_BinInfo))
    _query_bin(drive, ctypes.byref(info))
    return info.items, info.size


def _empty(drive: str) -> None:
    _empty_bin(None, drive, _NO_CONFIRMATION_NO_PROGRESS_NO_SOUND)


def move_to_recycle_bin(path: Path) -> bool:
    """Se a pasta (ou o ficheiro) foi para a reciclagem."""
    if not path.is_absolute():
        return False
    source = ctypes.create_unicode_buffer(f"{path}\0")  # a lista de caminhos acaba em dois nulos
    operation = _FileOperation(
        function=_DELETE, source=ctypes.addressof(source), flags=_TO_RECYCLE_BIN
    )
    failed = _file_operation(ctypes.byref(operation))
    return not failed and not operation.aborted and not os.path.lexists(path)


def estimate_recycle_bin() -> int:
    total = 0
    for drive in fixed_drives():
        try:
            total += _query(drive)[1]
        except OSError:
            continue  # uma unidade que não responde não entra na estimativa
    return total


def empty_recycle_bin(report: Report) -> Outcome:
    drives = fixed_drives()
    items = 0
    bytes_freed = 0
    failures: list[str] = []
    rows: list[Row] = []
    for done, drive in enumerate(drives):
        report(Step("cleanup.recycle_bin.step", done, len(drives), {"drive": drive}))
        try:
            drive_items, drive_bytes = _query(drive)
            if drive_items:
                _empty(drive)
        except OSError:
            failures.append(drive)
            continue
        rows.append(Row("category.recycle_bin", drive_items, drive_bytes, {"drive": drive}))
        items += drive_items
        bytes_freed += drive_bytes
    return Outcome(items, bytes_freed, tuple(failures), rows=tuple(rows))
