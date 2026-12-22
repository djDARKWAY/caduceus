"""
Registo de ações

Escreve em texto simples o que o Caduceus fez e o que apagou, um ficheiro por mês em
`%LOCALAPPDATA%/Caduceus/logs`. Fica só no PC. Não conseguir escrever o registo nunca interrompe a
ação.
"""

import contextlib
import os
from datetime import datetime
from pathlib import Path

from caduceus.config import LOGS_FOLDER, SETTINGS_FOLDER
from caduceus.maintenance.actions import Action, Outcome, Report

_BYTES_PER_MB = 1024 * 1024


def logs_folder() -> Path:
    app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(app_data) / SETTINGS_FOLDER / LOGS_FOLDER


def record(message: str) -> None:
    now = datetime.now()
    folder = logs_folder()
    with contextlib.suppress(OSError):  # sem registo, a ação continua
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{now:%Y-%m}.log").open("a", encoding="utf-8") as file:
            file.write(f"{now:%Y-%m-%d %H:%M:%S}  {message}\n")


def record_deleted(path: Path | str, size: int) -> None:
    shown = str(path).removeprefix("\\\\?\\")
    record(f"  deleted  {shown}  ({size / _BYTES_PER_MB:.1f} MB)")


def _record_outcome(outcome: Outcome) -> None:
    if outcome.notice is not None:
        record(f"  not completed: {outcome.notice}")
        return
    for place in outcome.failures:
        record(f"  failed  {place}")
    for place in outcome.admin_required:
        record(f"  needs administrator  {place}")
    if outcome.analysis is not None:  # as reparações dizem o que resultou, não o que apagaram
        for finding in outcome.analysis.findings:
            record(f"  {finding.label_key}: {finding.result_key}")
        return
    record(f"  done: {outcome.items} items, {outcome.bytes_freed / _BYTES_PER_MB:.1f} MB freed")


def logged(name: str, action: Action) -> Action:
    """A ação, com o início, o resultado e uma eventual interrupção escritos no registo."""

    def run(report: Report) -> Outcome:
        record(name)
        finished = False
        try:
            outcome = action(report)
            finished = True
        finally:
            if not finished:
                record("  interrupted by an error")
        _record_outcome(outcome)
        return outcome

    return run


def open_logs(_report: Report) -> Outcome:
    folder = logs_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)
    except OSError:
        return Outcome(0, 0, notice="notice.logs_not_opened")
    return Outcome(0, 0)
