"""
Relatórios guardados

Escreve os relatórios da Análise do PC em `%LOCALAPPDATA%/Caduceus/reports`, um ficheiro HTML por
análise. Ficam só no PC, e o Caduceus nunca os apaga.
"""

import os
from datetime import datetime
from pathlib import Path

from caduceus.config import REPORTS_FOLDER, SETTINGS_FOLDER
from caduceus.maintenance.actions import Outcome, Report


def reports_folder() -> Path:
    app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(app_data) / SETTINGS_FOLDER / REPORTS_FOLDER


def save_report(analysis_key: str, taken: datetime, html: str) -> Path | None:
    """O ficheiro onde o relatório ficou, ou None se não foi possível guardá-lo."""
    path = reports_folder() / f"{analysis_key.replace('.', '-')}-{taken:%Y-%m-%d-%H%M%S}.html"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    except OSError:
        return None
    return path


def open_reports(_report: Report) -> Outcome:
    folder = reports_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)
    except OSError:
        return Outcome(0, 0, notice="notice.reports_not_opened")
    return Outcome(0, 0)
