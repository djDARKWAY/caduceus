"""
Avisos ignorados

Os avisos da Análise do PC que o utilizador marcou para não contarem, guardados em
`%LOCALAPPDATA%/Caduceus/ignored-warnings.json`. Um ficheiro em falta ou inválido é nenhum aviso
ignorado.
"""

import json
import os
from pathlib import Path

from caduceus.config import IGNORED_WARNINGS_FILE, SETTINGS_FOLDER


def _path() -> Path:
    app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(app_data) / SETTINGS_FOLDER / IGNORED_WARNINGS_FILE


def load_ignored() -> frozenset[str]:
    try:
        stored = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    if not isinstance(stored, list):
        return frozenset()
    return frozenset(value for value in stored if isinstance(value, str))


def save_ignored(ignored: frozenset[str]) -> bool:
    """Guarda os avisos ignorados; devolve False se não foi possível."""
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sorted(ignored), indent=2), encoding="utf-8")
    except OSError:
        return False
    return True
