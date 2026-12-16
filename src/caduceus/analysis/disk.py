r"""
Disco e limpeza

Lê o espaço livre de cada unidade fixa, o modelo, o tipo e a saúde que o Windows dá a cada disco
físico (`Get-PhysicalDisk`), se o TRIM está ativo nos SSD (`fsutil`), quanto as limpezas da
Manutenção manual libertariam agora (pelas mesmas estimativas, só de leitura) e o espaço que o
ficheiro da hibernação ocupa. Como administrador, lê ainda os contadores de fiabilidade de cada
disco (`Get-StorageReliabilityCounter`): temperatura, desgaste, e erros.
"""

import os
import re
import winreg
from collections.abc import Sequence

from caduceus.analysis.findings import (
    Analysis,
    Finding,
    Status,
    as_children,
    grouped,
    needs_administrator,
    needs_attention,
)
from caduceus.config import (
    CLEANUP_GAIN_ATTENTION_MB,
    DISK_FREE_ATTENTION_PERCENT,
    DISK_FREE_PROBLEM_PERCENT,
    DISK_TEMPERATURE_ATTENTION_C,
    DISK_TEMPERATURE_PROBLEM_C,
    DISK_WEAR_ATTENTION_PERCENT,
    DISK_WEAR_PROBLEM_PERCENT,
)
from caduceus.maintenance.actions import Action, Estimator, Outcome, Report, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.performance.optimize_drives import Drive, list_drives
from caduceus.maintenance.powershell import json_records, run_powershell
from caduceus.maintenance.system_tool import system_drive

_BYTES_PER_MB = 1024 * 1024
_TOP_CLEANUPS = 3
_UNREADABLE = "analysis.unreadable"
_APPROXIMATE = "analysis.size.approximate"
_HEALTH_LABEL = "analysis.disk.health"
_SMART_LABEL = "analysis.disk.smart"
_TRIM_LABEL = "analysis.disk.trim"
_TEMPERATURE_LABEL = "analysis.disk.temperature"
_WEAR_LABEL = "analysis.disk.wear"
_ERRORS_LABEL = "analysis.disk.errors"
_DISKS_SCRIPT = """
$disks = Get-PhysicalDisk | ForEach-Object {
  [pscustomobject]@{
    Name = "$($_.FriendlyName)"; Health = "$($_.HealthStatus)"; Media = "$($_.MediaType)"
    Bus = "$($_.BusType)"; Size = [int64]$_.Size
  }
}
ConvertTo-Json -InputObject @($disks) -Compress
"""
_RELIABILITY_SCRIPT = """
$counters = Get-PhysicalDisk | ForEach-Object {
  $r = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue
  [pscustomobject]@{
    Name = "$($_.FriendlyName)"; Temperature = $r.Temperature; Wear = $r.Wear
    ReadErrors = $r.ReadErrorsTotal; WriteErrors = $r.WriteErrorsTotal
  }
}
ConvertTo-Json -InputObject @($counters) -Compress
"""
_TRIM_SCRIPT = "fsutil behavior query DisableDeleteNotify"
_TRIM_NTFS = re.compile(r"NTFS\s+DisableDeleteNotify\s*=\s*(\d)")
# O nome do estado de saúde que o Windows dá (não muda com o idioma): o texto e o estado
_HEALTH = {
    "Healthy": ("analysis.disk.health.healthy", Status.OK),
    "Warning": ("analysis.disk.health.warning", Status.ATTENTION),
    "Unhealthy": ("analysis.disk.health.unhealthy", Status.PROBLEM),
}
_UNKNOWN_HEALTH = ("analysis.disk.health.unknown", Status.UNCHECKED)
_POWER_KEY = r"SYSTEM\CurrentControlSet\Control\Power"


def free_space_status(percent: int) -> Status:
    if percent < DISK_FREE_PROBLEM_PERCENT:
        return Status.PROBLEM
    if percent < DISK_FREE_ATTENTION_PERCENT:
        return Status.ATTENTION
    return Status.OK


def drive_finding(drive: Drive) -> Finding:
    percent = drive.free_bytes * 100 // drive.size_bytes if drive.size_bytes else 0
    status = free_space_status(percent)
    limit = DISK_FREE_PROBLEM_PERCENT if status is Status.PROBLEM else DISK_FREE_ATTENTION_PERCENT
    return Finding(
        "analysis.disk.free",
        "analysis.disk.free.result",
        status,
        {
            "drive": f"{drive.letter}:",
            "free": drive.free_bytes,
            "size": drive.size_bytes,
            "percent": str(percent),
            "limit": str(limit),
        },
        reason_key="analysis.reason.disk_free",
    )


def drive_findings(drives: list[Drive] | None) -> list[Finding]:
    if drives is None:
        return [Finding("analysis.disk.drives", _UNREADABLE, Status.UNCHECKED)]
    return [drive_finding(drive) for drive in drives]


def _disk_name(record: dict[str, object]) -> str:
    return str(record.get("Name", "")) or "-"


def health_findings(records: list[dict[str, object]] | None) -> list[Finding]:
    """A saúde de cada disco físico; sem lista legível, uma só linha «não verificado»."""
    findings = [
        Finding(
            _HEALTH_LABEL,
            *_HEALTH.get(str(record.get("Health", "")), _UNKNOWN_HEALTH),
            {"name": _disk_name(record)},
        )
        for record in records or ()
    ]
    return findings or [Finding("analysis.disk.health.label", _UNREADABLE, Status.UNCHECKED)]


def model_findings(records: list[dict[str, object]] | None) -> list[Finding]:
    """O modelo, o tipo, o barramento e o tamanho de cada disco físico (só informa)."""
    findings: list[Finding] = []
    for record in records or ():
        size = record.get("Size")
        media = str(record.get("Media", ""))
        findings.append(
            Finding(
                "analysis.disk.model",
                "analysis.disk.model.result",
                values={
                    "name": _disk_name(record),
                    "media": media if media not in ("", "Unspecified") else "-",
                    "bus": str(record.get("Bus", "")) or "-",
                    "size": size if isinstance(size, int) else 0,
                },
            )
        )
    return findings


def has_ssd(records: list[dict[str, object]] | None) -> bool:
    return any(record.get("Media") == "SSD" for record in records or ())


def trim_finding(output: str | None) -> Finding:
    """O TRIM nos volumes NTFS; `DisableDeleteNotify = 0` quer dizer que está ativo."""
    match = _TRIM_NTFS.search(output) if output is not None else None
    if match is None:
        return Finding(_TRIM_LABEL, _UNREADABLE, Status.UNCHECKED)
    if match.group(1) == "0":
        return Finding(_TRIM_LABEL, "setting.on", Status.OK)
    return Finding(_TRIM_LABEL, "setting.off", Status.ATTENTION, reason_key="analysis.reason.trim")


def _number(record: dict[str, object], key: str) -> int | None:
    value = record.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _level(value: int, attention: int, problem: int) -> Status:
    if value >= problem:
        return Status.PROBLEM
    return Status.ATTENTION if value >= attention else Status.OK


def _counter_findings(record: dict[str, object]) -> list[Finding]:
    """As linhas de fiabilidade de um disco; o que o disco não indica não aparece."""
    name = {"name": _disk_name(record)}
    findings: list[Finding] = []
    temperature = _number(record, "Temperature")
    if temperature:
        status = _level(temperature, DISK_TEMPERATURE_ATTENTION_C, DISK_TEMPERATURE_PROBLEM_C)
        limit = (
            DISK_TEMPERATURE_PROBLEM_C if status is Status.PROBLEM else DISK_TEMPERATURE_ATTENTION_C
        )
        values = {**name, "degrees": str(temperature), "limit": str(limit)}
        findings.append(
            Finding(
                _TEMPERATURE_LABEL,
                "analysis.disk.temperature.result",
                status,
                values,
                needs_admin=True,
                reason_key="analysis.reason.disk_temperature",
            )
        )
    wear = _number(record, "Wear")
    if wear is not None:
        status = _level(wear, DISK_WEAR_ATTENTION_PERCENT, DISK_WEAR_PROBLEM_PERCENT)
        limit = (
            DISK_WEAR_PROBLEM_PERCENT if status is Status.PROBLEM else DISK_WEAR_ATTENTION_PERCENT
        )
        findings.append(
            Finding(
                _WEAR_LABEL,
                "analysis.disk.wear.result",
                status,
                {**name, "percent": str(wear), "limit": str(limit)},
                needs_admin=True,
                reason_key="analysis.reason.disk_wear",
            )
        )
    errors = (_number(record, "ReadErrors") or 0) + (_number(record, "WriteErrors") or 0)
    if errors:
        findings.append(
            Finding(
                _ERRORS_LABEL,
                "analysis.count",
                Status.ATTENTION,
                {**name, "count": str(errors)},
                needs_admin=True,
                reason_key="analysis.reason.disk_errors",
            )
        )
    return findings


def reliability_findings(
    records: list[dict[str, object]] | None, administrator: bool
) -> list[Finding]:
    """Os contadores de fiabilidade dos discos, que só se leem como administrador."""
    if not administrator:
        return [needs_administrator(_SMART_LABEL)]
    if records is None:
        return [Finding(_SMART_LABEL, _UNREADABLE, Status.UNCHECKED, needs_admin=True)]
    findings = [finding for record in records for finding in _counter_findings(record)]
    if not findings:
        return [
            Finding(_SMART_LABEL, "analysis.disk.smart.none", Status.UNCHECKED, needs_admin=True)
        ]
    return findings


def gain_findings(gains: Sequence[tuple[str, int]]) -> list[Finding]:
    """O ganho total das limpezas e as que mais libertariam (pela chave do nome de cada uma)."""
    total = sum(gain for _key, gain in gains)
    worth_it = total >= CLEANUP_GAIN_ATTENTION_MB * _BYTES_PER_MB
    largest = sorted((pair for pair in gains if pair[1] > 0), key=lambda pair: -pair[1])
    return [
        Finding(
            "analysis.disk.gain",
            _APPROXIMATE,
            Status.ATTENTION if worth_it else Status.OK,
            {"size": total, "limit": str(CLEANUP_GAIN_ATTENTION_MB // 1024)},
            reason_key="analysis.reason.cleanup_gain",
        ),
        *as_children(
            [
                Finding(label_key, _APPROXIMATE, values={"size": gain})
                for label_key, gain in largest[:_TOP_CLEANUPS]
            ]
        ),
    ]


def _is_hibernation_on() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _POWER_KEY) as key:
            return bool(winreg.QueryValueEx(key, "HibernateEnabled")[0])
    except OSError:
        return False  # sem o valor, o Windows não tem a hibernação ligada


def _hibernation_file_size() -> int | None:
    """O tamanho do `hiberfil.sys`, lido da listagem da raiz (o ficheiro está sempre em uso)."""
    try:
        with os.scandir(system_drive() + "\\") as entries:
            for entry in entries:
                if entry.name.lower() == "hiberfil.sys":
                    return entry.stat(follow_symlinks=False).st_size
    except OSError:
        return None
    return None


def _hibernation_finding() -> Finding:
    label_key = "analysis.disk.hibernation"
    if not _is_hibernation_on():
        return Finding(label_key, "setting.off")
    size = _hibernation_file_size()
    if size is None:
        return Finding(label_key, "setting.on")
    return Finding(label_key, "analysis.size", values={"size": size})


def disk_suggestions(
    drives: list[Finding], health: list[Finding], gains: list[Finding], extra: list[Finding]
) -> tuple[str, ...]:
    """As sugestões: cópias de segurança se um disco falha (saúde, desgaste ou erros), limpar se o
    ganho é grande, e libertar espaço de outra forma se o disco enche e a limpeza pouco dá."""

    def flagged(*label_keys: str) -> bool:
        return any(f.needs_action and f.label_key in label_keys for f in extra)

    suggestions: list[str] = []
    if needs_attention(health) or flagged(_WEAR_LABEL, _ERRORS_LABEL):
        suggestions.append("analysis.disk.suggestion.backup")
    if needs_attention(gains):
        suggestions.append("analysis.disk.suggestion.cleanup")
    elif needs_attention(drives):
        suggestions.append("analysis.disk.suggestion.space")
    if flagged(_TEMPERATURE_LABEL):
        suggestions.append("analysis.disk.suggestion.temperature")
    if flagged(_TRIM_LABEL):
        suggestions.append("analysis.disk.suggestion.trim")
    return tuple(suggestions)


def _estimate_gains(estimators: Sequence[tuple[str, Estimator]], report: Report) -> list[Finding]:
    gains: list[tuple[str, int]] = []
    for done, (label_key, estimate) in enumerate(estimators):
        report(Step("analysis.disk.estimate.step", done, len(estimators)))
        gain = estimate()
        if gain is not None:
            gains.append((label_key, gain))
    return gain_findings(gains)


def analyze_disk(estimators: Sequence[tuple[str, Estimator]]) -> Action:
    """A análise do disco, com as estimativas das limpezas dadas (chave do nome e estimativa)."""

    def analyze(report: Report) -> Outcome:
        report(Step("analysis.disk.step", 0, 0))
        administrator = is_admin()
        disks = json_records(run_powershell(_DISKS_SCRIPT))
        drives = drive_findings(list_drives())
        health = health_findings(disks)
        models = [
            *model_findings(disks),
            *([trim_finding(run_powershell(_TRIM_SCRIPT))] if has_ssd(disks) else []),
        ]
        counters = reliability_findings(
            json_records(run_powershell(_RELIABILITY_SCRIPT)) if administrator else None,
            administrator,
        )
        extra = [*models, *counters]
        gains = _estimate_gains(estimators, report)
        findings = grouped(drives, [*health, *models], counters, gains, [_hibernation_finding()])
        suggestions = disk_suggestions(drives, health, gains, extra)
        return Outcome(0, 0, analysis=Analysis(findings, suggestions))

    return analyze
