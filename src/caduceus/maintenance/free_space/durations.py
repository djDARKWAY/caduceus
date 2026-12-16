"""
Durações das limpezas

Guarda quanto cada limpeza demorou neste PC (as últimas execuções de cada uma) em
`%LOCALAPPDATA%/Caduceus/durations.json`, para o tempo aproximado de FAST CLEANUPS e ALL CLEANUPS
ser o do próprio PC. Usa-se a mediana, para uma execução fora do normal não estragar a estimativa.
"""

import contextlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from statistics import median

from caduceus.config import DURATION_SAMPLES, DURATIONS_FILE, SETTINGS_FOLDER


def _path() -> Path:
    app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(app_data) / SETTINGS_FOLDER / DURATIONS_FILE


def _load_samples() -> dict[str, list[float]]:
    try:
        stored = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(stored, dict):
        return {}
    return {
        key: [float(value) for value in values if isinstance(value, int | float) and value >= 0]
        for key, values in stored.items()
        if isinstance(values, list)
    }


def load_durations() -> dict[str, int]:
    """Os segundos que cada limpeza costuma demorar, pela chave do nome; só as já medidas."""
    return {key: max(1, round(median(values))) for key, values in _load_samples().items() if values}


def save_durations(measured: Mapping[str, float]) -> None:
    if not measured:
        return
    samples = _load_samples()
    for key, seconds in measured.items():
        samples[key] = [*samples.get(key, []), round(seconds, 1)][-DURATION_SAMPLES:]
    path = _path()
    with contextlib.suppress(OSError):  # sem o ficheiro, mostram-se as durações de origem
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(samples, indent=2), encoding="utf-8")
