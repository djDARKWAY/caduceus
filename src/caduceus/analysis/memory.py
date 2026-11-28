"""
Memória

Lê a memória física em uso (`GlobalMemoryStatusEx`), a memória em standby (a cache que o Windows
guarda, como na ação de a libertar) e os programas que mais memória usam agora, somando as
instâncias de cada executável.
"""

import ctypes
import os
from ctypes import wintypes

from caduceus.analysis.findings import Analysis, Finding, Status
from caduceus.config import MEMORY_USE_ATTENTION_PERCENT, MEMORY_USE_PROBLEM_PERCENT
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.performance.free_standby import standby_memory_bytes
from caduceus.maintenance.performance.process_memory import memory_by_executable

_TOP_PROGRAMS = 5


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.DWORD),
        ("memory_load", wintypes.DWORD),
        ("total_physical", ctypes.c_ulonglong),
        ("available_physical", ctypes.c_ulonglong),
        ("total_page_file", ctypes.c_ulonglong),
        ("available_page_file", ctypes.c_ulonglong),
        ("total_virtual", ctypes.c_ulonglong),
        ("available_virtual", ctypes.c_ulonglong),
        ("available_extended_virtual", ctypes.c_ulonglong),
    ]


_global_memory_status = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx
_global_memory_status.argtypes = [ctypes.POINTER(_MemoryStatus)]
_global_memory_status.restype = wintypes.BOOL


def _physical_memory() -> tuple[int, int] | None:
    """A memória física total e a disponível, em bytes, ou None se o Windows não a dá."""
    status = _MemoryStatus(length=ctypes.sizeof(_MemoryStatus))
    if not _global_memory_status(ctypes.byref(status)):
        return None
    return int(status.total_physical), int(status.available_physical)


def memory_use_status(percent: int) -> Status:
    if percent >= MEMORY_USE_PROBLEM_PERCENT:
        return Status.PROBLEM
    if percent >= MEMORY_USE_ATTENTION_PERCENT:
        return Status.ATTENTION
    return Status.OK


def _use_finding(physical: tuple[int, int] | None) -> Finding:
    if physical is None or not physical[0]:
        return Finding("analysis.memory.used", "analysis.unreadable", Status.UNCHECKED)
    total, available = physical
    used = total - available
    percent = used * 100 // total
    return Finding(
        "analysis.memory.used",
        "analysis.memory.used.result",
        memory_use_status(percent),
        {"used": used, "total": total, "percent": str(percent)},
    )


def _standby_finding(standby: int | None, administrator: bool) -> Finding:
    if standby is None:
        reason = "analysis.unreadable" if administrator else "analysis.needs_admin"
        return Finding("analysis.memory.standby", reason, Status.UNCHECKED)
    return Finding("analysis.memory.standby", "analysis.size", values={"size": standby})


def memory_analysis(
    physical: tuple[int, int] | None,
    standby: int | None,
    by_program: dict[str, int],
    administrator: bool,
) -> Analysis:
    """O relatório da memória; `by_program` é a memória em uso por caminho do executável."""
    use = _use_finding(physical)
    largest = sorted(by_program.items(), key=lambda pair: -pair[1])[:_TOP_PROGRAMS]
    findings = (
        use,
        _standby_finding(standby, administrator),
        *(
            Finding(
                "analysis.memory.program",
                "analysis.size",
                values={"name": os.path.basename(path), "size": size},
            )
            for path, size in largest
        ),
    )
    busy = use.status in (Status.ATTENTION, Status.PROBLEM)
    return Analysis(findings, ("analysis.memory.suggestion",) if busy else ())


def analyze_memory(report: Report) -> Outcome:
    report(Step("analysis.memory.step", 0, 0))
    analysis = memory_analysis(
        _physical_memory(), standby_memory_bytes(), memory_by_executable(), is_admin()
    )
    return Outcome(0, 0, analysis=analysis)
