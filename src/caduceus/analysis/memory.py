"""
Memória

Lê a memória física em uso (`GlobalMemoryStatusEx`), a memória em standby (a cache que o Windows
guarda, como na ação de a libertar), os módulos instalados (quantos, a geração e a velocidade a que
trabalham, pela `Win32_PhysicalMemory`), o uso do ficheiro de paginação e os programas que mais
memória usam agora, somando as instâncias de cada executável.
"""

import ctypes
import os
from ctypes import wintypes

from caduceus.analysis.findings import Analysis, Finding, Status, needs_administrator
from caduceus.config import MEMORY_USE_ATTENTION_PERCENT, MEMORY_USE_PROBLEM_PERCENT
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.performance.free_standby import standby_memory_bytes
from caduceus.maintenance.performance.process_memory import memory_by_executable
from caduceus.maintenance.powershell import json_records, run_powershell

_TOP_PROGRAMS = 5
_UNREADABLE = "analysis.unreadable"
_STANDBY_LABEL = "analysis.memory.standby"
_MODULES_SCRIPT = """
$records = @(Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
  [pscustomobject]@{
    Kind = 'module'; Size = [int64]$_.Capacity; Rated = [int]$_.Speed
    Configured = [int]$_.ConfiguredClockSpeed; Type = [int]$_.SMBIOSMemoryType
  }
})
$records += @(Get-CimInstance Win32_PageFileUsage | ForEach-Object {
  [pscustomobject]@{ Kind = 'pagefile'; Size = [int64]$_.AllocatedBaseSize * 1MB
    Used = [int64]$_.CurrentUsage * 1MB }
})
ConvertTo-Json -InputObject $records -Compress
"""
# O código que a BIOS dá ao tipo de memória (`SMBIOSMemoryType`)
_MEMORY_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 34: "DDR5"}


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
        return Finding("analysis.memory.used", _UNREADABLE, Status.UNCHECKED)
    total, available = physical
    used = total - available
    percent = used * 100 // total
    status = memory_use_status(percent)
    limit = MEMORY_USE_PROBLEM_PERCENT if status is Status.PROBLEM else MEMORY_USE_ATTENTION_PERCENT
    return Finding(
        "analysis.memory.used",
        "analysis.memory.used.result",
        status,
        {"used": used, "total": total, "percent": str(percent), "limit": str(limit)},
        reason_key="analysis.reason.memory_use",
    )


def _standby_finding(standby: int | None, administrator: bool) -> Finding:
    if standby is not None:
        return Finding(_STANDBY_LABEL, "analysis.size", values={"size": standby}, needs_admin=True)
    if administrator:
        return Finding(_STANDBY_LABEL, _UNREADABLE, Status.UNCHECKED, needs_admin=True)
    return needs_administrator(_STANDBY_LABEL)


def _int(record: dict[str, object], key: str) -> int:
    value = record.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def modules_finding(records: list[dict[str, object]]) -> Finding | None:
    """Os módulos de memória (quantos, geração e velocidade). Trabalhar abaixo da velocidade que
    os módulos indicam costuma ser o perfil XMP ou EXPO desligado na BIOS. None se não há dados."""
    modules = [record for record in records if record.get("Kind") == "module"]
    if not modules:
        return None
    configured = min(_int(module, "Configured") for module in modules)
    rated = max(_int(module, "Rated") for module in modules)
    generation = _MEMORY_TYPES.get(_int(modules[0], "Type"), "RAM")
    slower = 0 < configured < rated
    values: dict[str, int | str] = {
        "count": str(len(modules)),
        "size": _int(modules[0], "Size"),
        "generation": generation,
        "speed": str(configured or rated),
        "rated": str(rated),
        "limit": str(rated),
    }
    return Finding(
        "analysis.memory.modules",
        "analysis.memory.modules.slower" if slower else "analysis.memory.modules.result",
        Status.ATTENTION if slower else None,
        values,
        reason_key="analysis.reason.memory_speed",
    )


def pagefile_finding(records: list[dict[str, object]]) -> Finding:
    pagefiles = [record for record in records if record.get("Kind") == "pagefile"]
    if not pagefiles:
        return Finding("analysis.memory.pagefile", "analysis.none")
    size = sum(_int(pagefile, "Size") for pagefile in pagefiles)
    used = sum(_int(pagefile, "Used") for pagefile in pagefiles)
    return Finding(
        "analysis.memory.pagefile",
        "analysis.memory.pagefile.result",
        values={"used": used, "size": size},
    )


def memory_analysis(
    physical: tuple[int, int] | None,
    standby: int | None,
    by_program: dict[str, int],
    administrator: bool,
    hardware: list[dict[str, object]] | None = None,
) -> Analysis:
    """O relatório da memória; `by_program` é a memória em uso por caminho do executável e
    `hardware` os módulos e o ficheiro de paginação (None se não se leram)."""
    use = _use_finding(physical)
    largest = sorted(by_program.items(), key=lambda pair: -pair[1])[:_TOP_PROGRAMS]
    modules = modules_finding(hardware or [])
    if hardware is None:
        hardware_findings = [Finding("analysis.memory.modules", _UNREADABLE, Status.UNCHECKED)]
    else:
        hardware_findings = [*([modules] if modules else []), pagefile_finding(hardware)]
    findings = (
        use,
        _standby_finding(standby, administrator),
        *hardware_findings,
        *(
            Finding(
                "analysis.memory.program",
                "analysis.size",
                values={"name": os.path.basename(path), "size": size},
            )
            for path, size in largest
        ),
    )
    suggestions = (
        *(("analysis.memory.suggestion",) if use.needs_action else ()),
        *(("analysis.memory.suggestion.speed",) if modules and modules.needs_action else ()),
    )
    return Analysis(findings, suggestions)


def analyze_memory(report: Report) -> Outcome:
    report(Step("analysis.memory.step", 0, 0))
    analysis = memory_analysis(
        _physical_memory(),
        standby_memory_bytes(),
        memory_by_executable(),
        is_admin(),
        json_records(run_powershell(_MODULES_SCRIPT)),
    )
    return Outcome(0, 0, analysis=analysis)
