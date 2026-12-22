"""
Reparar os ficheiros do Windows

Corre os dois comandos oficiais pela ordem que a Microsoft recomenda: `DISM /RestoreHealth`, que
repara a origem dos componentes (com ficheiros do Windows Update), e `sfc /scannow`, que com ela
corrige os ficheiros do sistema. O que o SFC escreve muda com o idioma do Windows, por isso o
resultado lê-se nas linhas `[SR]` do `CBS.log`, que são sempre em inglês. Exige administrador.
"""

import os
import re
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path

from caduceus.analysis.findings import Analysis, Finding, Status
from caduceus.maintenance.actions import Outcome, Report
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.system_tool import run_system_tool

_DISM_SUCCESS_CODES = (0, 3010)  # 3010: concluído, falta reiniciar
_CBS_LOGS = r"%WINDIR%\Logs\CBS"
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_TIME_LENGTH = len("2026-01-01 00:00:00")
_BROKEN = "Cannot repair member file"
_REPAIRED = re.compile(r"Repair(?:ing|ed) (?:corrupted )?file")
_VERIFIED = "Verify complete"


def _scan_lines(started: datetime) -> Iterator[str]:
    """As linhas do registo, incluindo o que o Windows tenha arquivado durante a verificação."""
    folder = Path(os.path.expandvars(_CBS_LOGS))
    for path in (*folder.glob("CbsPersist_*.log"), folder / "CBS.log"):
        try:
            if path.stat().st_mtime < started.timestamp():
                continue
            with path.open(encoding="utf-8", errors="replace") as file:
                yield from file
        except OSError:
            continue  # sem este registo, o resultado sai dos outros ou fica «não verificado»


def files_finding(lines: Iterable[str], started: datetime, succeeded: bool) -> Finding:
    """O resultado do SFC, pelas linhas que escreveu desde que começou."""
    since = started.strftime(_TIME_FORMAT)
    messages = [line for line in lines if "[SR]" in line and line[:_TIME_LENGTH] >= since]
    label_key = "repair.files"
    if any(_BROKEN in message for message in messages):
        return Finding(label_key, "repair.files.broken", Status.PROBLEM)
    if any(_REPAIRED.search(message) for message in messages):
        return Finding(label_key, "repair.files.repaired", Status.OK)
    if not succeeded:
        return Finding(label_key, "repair.files.failed", Status.PROBLEM)
    if any(_VERIFIED in message for message in messages):
        return Finding(label_key, "repair.files.healthy", Status.OK)
    return Finding(label_key, "repair.files.unknown", Status.UNCHECKED)


def _repair_components(report: Report) -> Finding:
    try:
        succeeded = run_system_tool(
            "dism.exe",
            ["/Online", "/Cleanup-Image", "/RestoreHealth"],
            report,
            "repair.components.step",
            _DISM_SUCCESS_CODES,
            reports_percent=True,
        )
    except OSError:
        succeeded = False
    if succeeded:
        return Finding("repair.components", "repair.components.healthy", Status.OK)
    return Finding("repair.components", "repair.components.failed", Status.PROBLEM)


def _repair_files(report: Report) -> Finding:
    started = datetime.now()
    try:
        succeeded = run_system_tool(
            "sfc.exe", ["/scannow"], report, "repair.files.step", reports_percent=True
        )
    except OSError:
        succeeded = False
    return files_finding(_scan_lines(started), started, succeeded)


def repair_windows(report: Report) -> Outcome:
    if not is_admin():
        return Outcome(0, 0, admin_required=("repair.windows",))
    return Outcome(0, 0, analysis=Analysis((_repair_components(report), _repair_files(report))))
