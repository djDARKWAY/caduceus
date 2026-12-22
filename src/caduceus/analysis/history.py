"""
Histórico da análise

Guarda o último relatório de cada análise, em `%LOCALAPPDATA%/Caduceus/last-analyses.json`, e diz o
que mudou desde então. Guarda os textos tal como se mostraram, por isso um relatório antigo lê-se
sempre, mesmo que os textos do Caduceus mudem. Um ficheiro em falta ou inválido é não haver
relatório anterior.
"""

import contextlib
import json
import os
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

from caduceus.analysis.findings import Status
from caduceus.config import LAST_ANALYSES_FILE, SETTINGS_FOLDER

# O que muda a cada momento: destas verificações só conta a mudança de estado
VOLATILE_CHECKS = frozenset(
    {
        "analysis.disk.gain",
        "analysis.disk.temperature",
        "analysis.memory.pagefile",
        "analysis.memory.program",
        "analysis.memory.standby",
        "analysis.memory.used",
        "analysis.network.dns",
        "analysis.network.internet",
        "analysis.network.router",
        "analysis.network.signal",
        "analysis.security.uptime",
        "analysis.stability.crash_program",
        "analysis.stability.shutdown",
        "analysis.startup.high",
        "analysis.startup.high_item",
    }
)


# `status` é a chave do texto do estado, ou vazio quando a linha só informa; `unreadable`, a
# verificação que falhou, e por causa da qual podem faltar outras da mesma área
@dataclass(frozen=True)
class ReportRow:
    identity: str
    area: str
    check: str
    result: str
    status: str
    volatile: bool
    needs_admin: bool
    unreadable: bool


@dataclass(frozen=True)
class Change:
    area: str
    check: str
    before: str  # vazio quando a verificação não existia
    after: str  # vazio quando deixou de existir
    status: str


@dataclass(frozen=True)
class Comparison:
    since: datetime
    changes: tuple[Change, ...]


def _changed(before: ReportRow, after: ReportRow) -> bool:
    if Status.UNCHECKED.value in (before.status, after.status):
        return False  # uma leitura que falhou, ou que pede administrador, não é uma mudança do PC
    if before.status != after.status:
        return True
    return before.result != after.result and not after.volatile


def compare(previous: Sequence[ReportRow], current: Sequence[ReportRow]) -> tuple[Change, ...]:
    """O que mudou de um relatório para o outro: o que é diferente, o que é novo e o que saiu."""
    before = {row.identity: row for row in previous}
    after = {row.identity: row for row in current}
    incomplete = {row.area for row in (*previous, *current) if row.unreadable}

    def counts_alone(row: ReportRow) -> bool:
        return not (row.volatile or row.needs_admin or row.area in incomplete)

    changes = []
    for row in current:
        old = before.get(row.identity)
        if old is None and counts_alone(row):
            changes.append(Change(row.area, row.check, "", row.result, row.status))
        elif old is not None and _changed(old, row):
            changes.append(Change(row.area, row.check, old.result, row.result, row.status))
    changes += [
        Change(row.area, row.check, row.result, "", "")
        for row in previous
        if row.identity not in after and counts_alone(row)
    ]
    return tuple(changes)


def _path() -> Path:
    app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(app_data) / SETTINGS_FOLDER / LAST_ANALYSES_FILE


def _load() -> dict[str, object]:
    try:
        stored = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stored if isinstance(stored, dict) else {}


def _row(stored: object) -> ReportRow:
    if not isinstance(stored, dict):
        raise TypeError
    values = {field.name: stored[field.name] for field in fields(ReportRow)}
    if any(type(values[field.name]) is not field.type for field in fields(ReportRow)):
        raise TypeError
    return ReportRow(**values)


def load_last(analysis_key: str) -> tuple[datetime, tuple[ReportRow, ...]] | None:
    """A data e as linhas do último relatório desta análise, ou None se não o há."""
    stored = _load().get(analysis_key)
    try:
        if not isinstance(stored, dict):
            return None
        return datetime.fromisoformat(stored["date"]), tuple(_row(row) for row in stored["rows"])
    except (KeyError, TypeError, ValueError):
        return None


def save_last(analysis_key: str, taken: datetime, rows: Sequence[ReportRow]) -> None:
    stored = _load() | {
        analysis_key: {"date": taken.isoformat(), "rows": [asdict(row) for row in rows]}
    }
    path = _path()
    with contextlib.suppress(OSError):  # sem o guardar, só não há com que comparar da próxima vez
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
