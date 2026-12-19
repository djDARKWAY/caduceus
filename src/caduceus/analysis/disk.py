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
    Name = "$($_.FriendlyName)"; Id = "$($_.DeviceId)"
    Health = "$($_.HealthStatus)"; Media = "$($_.MediaType)"
    Bus = "$($_.BusType)"; Size = [int64]$_.Size
  }
}
ConvertTo-Json -InputObject @($disks) -Compress
"""
_RELIABILITY_SCRIPT = """
$counters = Get-PhysicalDisk | ForEach-Object {
  $r = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue
  [pscustomobject]@{
    Name = "$($_.FriendlyName)"; Id = "$($_.DeviceId)"; Temperature = $r.Temperature; Wear = $r.Wear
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


def free_space_status(percent: float) -> Status:
    if percent < DISK_FREE_PROBLEM_PERCENT:
        return Status.PROBLEM
    if percent < DISK_FREE_ATTENTION_PERCENT:
        return Status.ATTENTION
    return Status.OK


def drive_finding(drive: Drive) -> Finding:
    if drive.size_bytes <= 0:
        return Finding(
            "analysis.disk.free", _UNREADABLE, Status.UNCHECKED, {"drive": f"{drive.letter}:"}
        )
    percent = (drive.free_bytes * 1000 // drive.size_bytes) / 10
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
            "percent": f"{percent:g}",
            "limit": str(limit),
            "attention": str(DISK_FREE_ATTENTION_PERCENT),
            "problem": str(DISK_FREE_PROBLEM_PERCENT),
        },
        reason_key="analysis.reason.disk_free",
        reference_key="analysis.reference.low_percent",
    )


def drive_findings(drives: list[Drive] | None) -> list[Finding]:
    if drives is None:
        return [Finding("analysis.disk.drives", _UNREADABLE, Status.UNCHECKED)]
    return [drive_finding(drive) for drive in drives]


def _disk_name(record: dict[str, object]) -> str:
    return str(record.get("Name", "")) or "-"


def _disk_values(record: dict[str, object]) -> dict[str, str]:
    return {"name": _disk_name(record), "disk_id": str(record.get("Id") or "")}


def health_findings(records: list[dict[str, object]] | None) -> list[Finding]:
    """A saúde de cada disco físico; sem lista legível, uma só linha «não verificado»."""
    findings = [
        Finding(
            _HEALTH_LABEL,
            *_HEALTH.get(str(record.get("Health", "")), _UNKNOWN_HEALTH),
            _disk_values(record),
            reference_key="analysis.reference.healthy",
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
                    **_disk_values(record),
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
        return Finding(_TRIM_LABEL, "setting.on", Status.OK, reference_key="setting.on")
    return Finding(
        _TRIM_LABEL,
        "setting.off",
        Status.ATTENTION,
        reason_key="analysis.reason.trim",
        reference_key="setting.on",
    )


def _number(record: dict[str, object], key: str) -> int | None:
    value = record.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _level(value: int, attention: int, problem: int) -> Status:
    if value >= problem:
        return Status.PROBLEM
    return Status.ATTENTION if value >= attention else Status.OK


def _counter_findings(record: dict[str, object]) -> list[Finding]:
    """As linhas de fiabilidade de um disco; o que o disco não indica não aparece."""
    name = _disk_values(record)
    findings: list[Finding] = []
    temperature = _number(record, "Temperature")
    if temperature:
        status = _level(temperature, DISK_TEMPERATURE_ATTENTION_C, DISK_TEMPERATURE_PROBLEM_C)
        limit = (
            DISK_TEMPERATURE_PROBLEM_C if status is Status.PROBLEM else DISK_TEMPERATURE_ATTENTION_C
        )
        values = {
            **name,
            "degrees": str(temperature),
            "limit": str(limit),
            "attention": str(DISK_TEMPERATURE_ATTENTION_C),
            "problem": str(DISK_TEMPERATURE_PROBLEM_C),
        }
        findings.append(
            Finding(
                _TEMPERATURE_LABEL,
                "analysis.disk.temperature.result",
                status,
                values,
                needs_admin=True,
                reason_key="analysis.reason.disk_temperature",
                reference_key="analysis.reference.temperature",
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
                {
                    **name,
                    "percent": str(wear),
                    "limit": str(limit),
                    "attention": str(DISK_WEAR_ATTENTION_PERCENT),
                    "problem": str(DISK_WEAR_PROBLEM_PERCENT),
                },
                needs_admin=True,
                reason_key="analysis.reason.disk_wear",
                reference_key="analysis.reference.high_percent",
            )
        )
    read, write = _number(record, "ReadErrors"), _number(record, "WriteErrors")
    errors = (read or 0) + (write or 0)
    if read is not None or write is not None:
        status = (
            Status.ATTENTION
            if errors
            else (Status.OK if read is not None and write is not None else Status.UNCHECKED)
        )
        findings.append(
            Finding(
                _ERRORS_LABEL,
                "analysis.disk.errors.result",
                status,
                {
                    **name,
                    "count": str(errors),
                    "read": str(read) if read is not None else "-",
                    "write": str(write) if write is not None else "-",
                },
                needs_admin=True,
                reason_key="analysis.reason.disk_errors",
                reference_key="analysis.reference.zero",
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


def gain_findings(gains: Sequence[tuple[str, int]], attempted: int | None = None) -> list[Finding]:
    """Apresenta um total, sem repetir o detalhe que pertence ao menu das limpezas."""
    total = sum(gain for _key, gain in gains)
    threshold = CLEANUP_GAIN_ATTENTION_MB * _BYTES_PER_MB
    attempted = len(gains) if attempted is None else attempted
    partial = len(gains) < attempted or not gains
    status = (
        Status.ATTENTION if total >= threshold else (Status.UNCHECKED if partial else Status.OK)
    )
    result = (
        _APPROXIMATE if not partial else ("analysis.disk.gain.partial" if gains else _UNREADABLE)
    )
    return [
        Finding(
            "analysis.disk.gain",
            result,
            status,
            {
                "size": total,
                "limit": str(CLEANUP_GAIN_ATTENTION_MB // 1024),
                "threshold": threshold,
                "checked": str(len(gains)),
                "attempted": str(attempted),
            },
            reason_key="analysis.reason.cleanup_gain",
            reference_key="analysis.reference.size_attention",
        ),
    ]


def _is_hibernation_on() -> bool | None:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _POWER_KEY) as key:
            return bool(winreg.QueryValueEx(key, "HibernateEnabled")[0])
    except FileNotFoundError:
        return False  # sem o valor, o Windows não tem a hibernação ligada
    except OSError:
        return None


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
    enabled = _is_hibernation_on()
    if enabled is None:
        return Finding(label_key, _UNREADABLE, Status.UNCHECKED)
    if not enabled:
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
    return gain_findings(gains, len(estimators))


def disk_groups(
    health: list[Finding], details: list[Finding]
) -> tuple[list[Finding], list[Finding]]:
    """Associa os dados e os contadores pelo identificador físico, ou por um nome inequívoco."""

    def key(finding: Finding) -> tuple[str, str] | None:
        disk_id = finding.values.get("disk_id")
        if isinstance(disk_id, str) and disk_id:
            return ("id", disk_id)
        name = finding.values.get("name")
        return ("name", name) if isinstance(name, str) and name and name != "-" else None

    keys = [key(finding) for finding in health]
    by_disk: dict[tuple[str, str], list[Finding]] = {}
    remaining: list[Finding] = []
    for finding in details:
        identifier = key(finding)
        if identifier is not None and keys.count(identifier) == 1:
            by_disk.setdefault(identifier, []).append(finding)
        else:
            remaining.append(finding)
    disks: list[Finding] = []
    for finding, identifier in zip(health, keys, strict=True):
        children = by_disk.get(identifier, []) if identifier is not None else []
        model = next(
            (child for child in children if child.label_key == "analysis.disk.model"), None
        )
        if model is not None:
            disks.extend(
                (
                    model,
                    *as_children([finding, *(child for child in children if child is not model)]),
                )
            )
        else:
            disks.extend((finding, *as_children(children)))
    return disks, remaining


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
        disk_details, remaining = disk_groups(health, extra)
        findings = grouped(drives, disk_details, remaining, gains, [_hibernation_finding()])
        suggestions = disk_suggestions(drives, health, gains, extra)
        return Outcome(0, 0, analysis=Analysis(findings, suggestions))

    return analyze
