"""
Disco e limpeza

Lê o espaço livre de cada unidade fixa, a saúde que o Windows dá a cada disco físico
(`Get-PhysicalDisk`), quanto as limpezas da Manutenção manual libertariam agora (pelas mesmas
estimativas, só de leitura) e o espaço que o ficheiro da hibernação ocupa.
"""

import os
from collections.abc import Sequence

from caduceus.analysis.findings import Analysis, Finding, Status, needs_attention
from caduceus.config import (
    CLEANUP_GAIN_ATTENTION_MB,
    DISK_FREE_ATTENTION_PERCENT,
    DISK_FREE_PROBLEM_PERCENT,
)
from caduceus.maintenance.actions import Action, Estimator, Outcome, Report, Step
from caduceus.maintenance.free_space.hibernation import is_hibernation_on
from caduceus.maintenance.performance.optimize_drives import Drive, list_drives
from caduceus.maintenance.powershell import json_records, run_powershell
from caduceus.maintenance.system_tool import system_drive

_BYTES_PER_MB = 1024 * 1024
_TOP_CLEANUPS = 3
_UNREADABLE = "analysis.unreadable"
_APPROXIMATE = "analysis.size.approximate"
_HEALTH_SCRIPT = """
$disks = Get-PhysicalDisk | ForEach-Object {
  [pscustomobject]@{ Name = "$($_.FriendlyName)"; Health = "$($_.HealthStatus)" }
}
ConvertTo-Json -InputObject @($disks) -Compress
"""
# O nome do estado de saúde que o Windows dá (não muda com o idioma): o texto e o estado
_HEALTH = {
    "Healthy": ("analysis.disk.health.healthy", Status.OK),
    "Warning": ("analysis.disk.health.warning", Status.ATTENTION),
    "Unhealthy": ("analysis.disk.health.unhealthy", Status.PROBLEM),
}
_UNKNOWN_HEALTH = ("analysis.disk.health.unknown", Status.UNCHECKED)


def free_space_status(percent: int) -> Status:
    if percent < DISK_FREE_PROBLEM_PERCENT:
        return Status.PROBLEM
    if percent < DISK_FREE_ATTENTION_PERCENT:
        return Status.ATTENTION
    return Status.OK


def drive_finding(drive: Drive) -> Finding:
    percent = drive.free_bytes * 100 // drive.size_bytes if drive.size_bytes else 0
    return Finding(
        "analysis.disk.free",
        "analysis.disk.free.result",
        free_space_status(percent),
        {
            "drive": f"{drive.letter}:",
            "free": drive.free_bytes,
            "size": drive.size_bytes,
            "percent": str(percent),
        },
    )


def drive_findings(drives: list[Drive] | None) -> list[Finding]:
    if drives is None:
        return [Finding("analysis.disk.drives", _UNREADABLE, Status.UNCHECKED)]
    return [drive_finding(drive) for drive in drives]


def health_findings(output: str | None) -> list[Finding]:
    """A saúde de cada disco físico; sem lista legível, uma só linha «não verificado»."""
    unreadable = [Finding("analysis.disk.health.label", _UNREADABLE, Status.UNCHECKED)]
    findings: list[Finding] = []
    for record in json_records(output) or ():
        result_key, status = _HEALTH.get(str(record.get("Health", "")), _UNKNOWN_HEALTH)
        name = str(record.get("Name", "")) or "-"
        findings.append(Finding("analysis.disk.health", result_key, status, {"name": name}))
    return findings or unreadable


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
            {"size": total},
        ),
        *(
            Finding(label_key, _APPROXIMATE, values={"size": gain})
            for label_key, gain in largest[:_TOP_CLEANUPS]
        ),
    ]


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
    if not is_hibernation_on():
        return Finding(label_key, "setting.off")
    size = _hibernation_file_size()
    if size is None:
        return Finding(label_key, "setting.on")
    return Finding(label_key, "analysis.size", values={"size": size})


def disk_suggestions(
    drives: list[Finding], health: list[Finding], gains: list[Finding]
) -> tuple[str, ...]:
    suggestions: list[str] = []
    if needs_attention(health):
        suggestions.append("analysis.disk.suggestion.backup")
    if needs_attention(gains):
        suggestions.append("analysis.disk.suggestion.cleanup")
    elif needs_attention(drives):
        suggestions.append("analysis.disk.suggestion.space")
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
        drives = drive_findings(list_drives())
        health = health_findings(run_powershell(_HEALTH_SCRIPT))
        gains = _estimate_gains(estimators, report)
        findings = (*drives, *health, *gains, _hibernation_finding())
        suggestions = disk_suggestions(drives, health, gains)
        return Outcome(0, 0, analysis=Analysis(findings, suggestions))

    return analyze
