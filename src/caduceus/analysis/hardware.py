"""
Hardware

Mostra do que o PC é feito: o processador, a placa gráfica (com o controlador), os módulos de
memória (em que ranhura estão, de que tamanho e marca são e a que velocidade trabalham, e quantas
ranhuras há) e os monitores ligados (qual é, a resolução, a frequência e qual é o principal). Só
informa. Os monitores vêm do Windows (`EnumDisplayDevices`: a posição, a resolução e a frequência
de cada um) e os nomes do EDID que cada monitor dá (`WmiMonitorID`), ligados pelo código do
monitor (por exemplo, `SAM7489`).
"""

import ctypes
import re
from ctypes import wintypes
from dataclasses import dataclass

from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_UNREADABLE = "analysis.unreadable"
_BYTES_PER_KB = 1024
_ATTACHED_TO_DESKTOP = 0x1
_PRIMARY_DEVICE = 0x4
_CURRENT_SETTINGS = 0xFFFFFFFF  # `ENUM_CURRENT_SETTINGS`, que é -1 sem sinal
_DEVICE_NUMBER = re.compile(r"(\d+)$")
_MEMORY_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 34: "DDR5"}
_SCRIPT = """
$records = @()
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$records += [pscustomobject]@{
  Kind = 'cpu'; Name = "$($cpu.Name)".Trim(); Cores = [int]$cpu.NumberOfCores
  Threads = [int]$cpu.NumberOfLogicalProcessors
}
$records += @(Get-CimInstance Win32_VideoController | ForEach-Object {
  [pscustomobject]@{
    Kind = 'gpu'; Name = "$($_.Name)"; Driver = "$($_.DriverVersion)"
    Date = if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { '' }
  }
})
$records += @(Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
  [pscustomobject]@{
    Kind = 'module'; Slot = "$($_.DeviceLocator)"; Size = [int64]$_.Capacity
    Maker = "$($_.Manufacturer)".Trim(); Part = "$($_.PartNumber)".Trim()
    Speed = [int]$_.Speed; Type = [int]$_.SMBIOSMemoryType
  }
})
$records += @(Get-CimInstance Win32_PhysicalMemoryArray | ForEach-Object {
  [pscustomobject]@{ Kind = 'array'; Slots = [int]$_.MemoryDevices; MaxKb = [int64]$_.MaxCapacity }
})
$monitors = Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID `
  -ErrorAction SilentlyContinue
$records += @($monitors | ForEach-Object {
  $letters = [byte[]]($_.UserFriendlyName | Where-Object { $_ })
  [pscustomobject]@{
    Kind = 'monitor'; Code = $_.InstanceName.Split('\\')[1]
    Name = [System.Text.Encoding]::ASCII.GetString($letters)
  }
})
$board = Get-CimInstance Win32_BaseBoard | Select-Object -First 1
$records += [pscustomobject]@{
  Kind = 'board'; Name = "$($board.Manufacturer)"; Model = "$($board.Product)"
}
$bios = Get-CimInstance Win32_BIOS
$records += [pscustomobject]@{
  Kind = 'bios'; Name = "$($bios.Manufacturer)"; Version = "$($bios.SMBIOSBIOSVersion)"
  Date = if ($bios.ReleaseDate) { $bios.ReleaseDate.ToString('yyyy-MM-dd') } else { '' }
}
$records += @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object {
  [pscustomobject]@{
    Kind = 'network'; Name = "$($_.InterfaceDescription)"; State = "$($_.Status)"
    Speed = "$($_.LinkSpeed)"
  }
})
ConvertTo-Json -InputObject $records -Compress
"""


class _DisplayDevice(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("name", wintypes.WCHAR * 32),
        ("description", wintypes.WCHAR * 128),
        ("flags", wintypes.DWORD),
        ("device_id", wintypes.WCHAR * 128),
        ("registry_key", wintypes.WCHAR * 128),
    ]


class _DeviceMode(ctypes.Structure):
    _fields_ = [
        ("device_name", wintypes.WCHAR * 32),
        ("spec_version", wintypes.WORD),
        ("driver_version", wintypes.WORD),
        ("size", wintypes.WORD),
        ("driver_extra", wintypes.WORD),
        ("fields", wintypes.DWORD),
        ("position_x", wintypes.LONG),
        ("position_y", wintypes.LONG),
        ("orientation", wintypes.DWORD),
        ("fixed_output", wintypes.DWORD),
        ("color", ctypes.c_short),
        ("duplex", ctypes.c_short),
        ("y_resolution", ctypes.c_short),
        ("tt_option", ctypes.c_short),
        ("collate", ctypes.c_short),
        ("form_name", wintypes.WCHAR * 32),
        ("log_pixels", wintypes.WORD),
        ("bits_per_pixel", wintypes.DWORD),
        ("width", wintypes.DWORD),
        ("height", wintypes.DWORD),
        ("display_flags", wintypes.DWORD),
        ("frequency", wintypes.DWORD),
        ("icm_method", wintypes.DWORD),
        ("icm_intent", wintypes.DWORD),
        ("media_type", wintypes.DWORD),
        ("dither_type", wintypes.DWORD),
        ("reserved1", wintypes.DWORD),
        ("reserved2", wintypes.DWORD),
        ("panning_width", wintypes.DWORD),
        ("panning_height", wintypes.DWORD),
    ]


_user32 = ctypes.WinDLL("user32")
_enum_display_devices = _user32.EnumDisplayDevicesW
_enum_display_devices.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(_DisplayDevice),
    wintypes.DWORD,
]
_enum_display_devices.restype = wintypes.BOOL
_enum_display_settings = _user32.EnumDisplaySettingsW
_enum_display_settings.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DeviceMode)]
_enum_display_settings.restype = wintypes.BOOL


@dataclass(frozen=True)
class Display:
    number: int  # o número em `\\.\DISPLAYn`
    width: int
    height: int
    hertz: int
    primary: bool
    monitor_code: str  # o código do monitor no Windows (por exemplo, `SAM7489`)
    fallback_name: str  # o nome genérico que o Windows dá, se o monitor não dá o seu


def _new_device() -> _DisplayDevice:
    return _DisplayDevice(size=ctypes.sizeof(_DisplayDevice))


def _display_of(adapter: _DisplayDevice) -> Display | None:
    """O monitor ligado a uma placa que esteja a ser usada no ambiente de trabalho."""
    if not adapter.flags & _ATTACHED_TO_DESKTOP:
        return None
    monitor = _new_device()
    mode = _DeviceMode(size=ctypes.sizeof(_DeviceMode))
    if not _enum_display_devices(adapter.name, 0, ctypes.byref(monitor), 0):
        return None
    if not _enum_display_settings(adapter.name, _CURRENT_SETTINGS, ctypes.byref(mode)):
        return None
    number = _DEVICE_NUMBER.search(adapter.name)
    parts = monitor.device_id.split("\\")
    return Display(
        int(number.group(1)) if number else 0,
        int(mode.width),
        int(mode.height),
        int(mode.frequency),
        bool(adapter.flags & _PRIMARY_DEVICE),
        parts[1] if len(parts) > 1 else "",
        monitor.description,
    )


def read_displays() -> list[Display]:
    """Os monitores que estão a ser usados, pela ordem do número que o Windows lhes dá."""
    displays: list[Display] = []
    index = 0
    adapter = _new_device()
    while _enum_display_devices(None, index, ctypes.byref(adapter), 0):
        display = _display_of(adapter)
        if display is not None:
            displays.append(display)
        index += 1
        adapter = _new_device()
    return sorted(displays, key=lambda display: display.number)


def _text(record: dict[str, object], key: str) -> str:
    return str(record.get(key, "")).strip() or "-"


def _int(record: dict[str, object], key: str) -> int:
    value = record.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _processor_findings(records: list[dict[str, object]]) -> list[Finding]:
    return [
        Finding(
            "analysis.hardware.cpu",
            "analysis.hardware.cpu.result",
            values={
                "name": _text(record, "Name"),
                "cores": str(_int(record, "Cores")),
                "threads": str(_int(record, "Threads")),
            },
        )
        for record in records
        if record.get("Kind") == "cpu"
    ]


def _graphics_findings(records: list[dict[str, object]]) -> list[Finding]:
    return [
        Finding(
            "analysis.hardware.gpu",
            "analysis.hardware.gpu.result",
            values={
                "name": _text(record, "Name"),
                "driver": _text(record, "Driver"),
                "date": _text(record, "Date"),
            },
        )
        for record in records
        if record.get("Kind") == "gpu"
    ]


def _module_finding(record: dict[str, object]) -> Finding:
    maker = _text(record, "Maker")
    part = _text(record, "Part")
    return Finding(
        "analysis.hardware.module",
        "analysis.hardware.module.result",
        values={
            "slot": _text(record, "Slot"),
            "size": _int(record, "Size"),
            "maker": maker,
            "part": part,
            "speed": str(_int(record, "Speed") or "-"),
            "generation": _MEMORY_TYPES.get(_int(record, "Type"), "RAM"),
        },
    )


def memory_findings(records: list[dict[str, object]]) -> list[Finding]:
    """Quantos módulos há (e quantas ranhuras), a memória instalada e uma linha por módulo."""
    modules = [record for record in records if record.get("Kind") == "module"]
    if not modules:
        return [Finding("analysis.hardware.memory", _UNREADABLE, Status.UNCHECKED)]
    arrays = [record for record in records if record.get("Kind") == "array"]
    slots = sum(_int(array, "Slots") for array in arrays)
    maximum = sum(_int(array, "MaxKb") for array in arrays) * _BYTES_PER_KB
    values: dict[str, int | str] = {
        "used": str(len(modules)),
        "slots": str(slots),
        "size": sum(_int(module, "Size") for module in modules),
        "max": maximum if maximum else "-",
    }
    summary_key = "analysis.hardware.memory.result" if slots else "analysis.hardware.memory.modules"
    summary = Finding("analysis.hardware.memory", summary_key, values=values)
    return [summary, *as_children([_module_finding(module) for module in modules])]


def display_findings(displays: list[Display], names: dict[str, str]) -> list[Finding]:
    """Quantos monitores há e uma linha por monitor; `names` dá o nome de cada código de monitor."""
    if not displays:
        return [Finding("analysis.hardware.displays", _UNREADABLE, Status.UNCHECKED)]
    summary = Finding(
        "analysis.hardware.displays", "analysis.count", values={"count": str(len(displays))}
    )
    rows = [
        Finding(
            "analysis.hardware.display",
            "analysis.hardware.display.primary"
            if display.primary
            else "analysis.hardware.display.result",
            values={
                "number": str(display.number),
                "name": names.get(display.monitor_code) or display.fallback_name or "-",
                "width": str(display.width),
                "height": str(display.height),
                "hertz": str(display.hertz),
            },
        )
        for display in displays
    ]
    return [summary, *as_children(rows)]


def machine_findings(records: list[dict[str, object]]) -> list[Finding]:
    """A placa-mãe, o firmware e os adaptadores físicos pertencem ao inventário de hardware."""
    findings: list[Finding] = []
    for record in records:
        name = _text(record, "Name")
        kind = record.get("Kind")
        if kind == "board":
            findings.append(
                Finding(
                    "analysis.system.board",
                    "analysis.system.board.result",
                    values={"name": name, "model": _text(record, "Model")},
                )
            )
        elif kind == "bios":
            findings.append(
                Finding(
                    "analysis.system.bios",
                    "analysis.system.bios.result",
                    values={
                        "name": name,
                        "version": _text(record, "Version"),
                        "date": _text(record, "Date"),
                    },
                )
            )
        elif kind == "network":
            findings.append(
                Finding(
                    "analysis.system.network",
                    "analysis.system.network.result",
                    values={
                        "name": name,
                        "state": _text(record, "State"),
                        "speed": _text(record, "Speed") if record.get("State") == "Up" else "-",
                    },
                )
            )
    return findings


def hardware_analysis(records: list[dict[str, object]] | None, displays: list[Display]) -> Analysis:
    """O relatório do hardware; `records` é None quando o Windows não deu os dados."""
    if not records:
        return Analysis((Finding("analysis.hardware.cpu", _UNREADABLE, Status.UNCHECKED),))
    names = {
        _text(record, "Code"): _text(record, "Name")
        for record in records
        if record.get("Kind") == "monitor"
    }
    return Analysis(
        grouped(
            [*_processor_findings(records), *_graphics_findings(records)],
            memory_findings(records),
            display_findings(displays, names),
            machine_findings(records),
        )
    )


def analyze_hardware(report: Report) -> Outcome:
    report(Step("analysis.hardware.step", 0, 0))
    records = json_records(run_powershell(_SCRIPT))
    return Outcome(0, 0, analysis=hardware_analysis(records, read_displays()))
