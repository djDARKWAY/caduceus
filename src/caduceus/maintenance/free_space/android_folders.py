"""
Emuladores e NDK do Android

Lista os emuladores (AVD) e as versões do NDK, para o utilizador escolher os que apaga. Cada pasta
apaga-se inteira ou fica: com o emulador aberto ou uma compilação a usar o NDK, o Windows recusa
mudar-lhe o nome e nada se apaga. De um emulador apagado sai também o `.ini` que aponta para ele.
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from caduceus.maintenance.actions import Action, Outcome, Report, Row, Step
from caduceus.maintenance.free_space.cleaner import delete_whole_folder, folder_size
from caduceus.maintenance.log import record_deleted


class AndroidKind(StrEnum):
    EMULATOR = "emulator"
    NDK = "ndk"


@dataclass(frozen=True)
class AndroidFolder:
    kind: AndroidKind
    name: str
    path: Path
    size_bytes: int
    changed: date


def _emulators_folder() -> Path:
    configured = os.environ.get("ANDROID_AVD_HOME")
    return Path(configured) if configured else Path.home() / ".android" / "avd"


def _ndk_folder() -> Path:
    configured = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    default = Path(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
    return Path(configured or default) / "ndk"


def _folders(parent: Path) -> list[Path]:
    if not parent.is_absolute() or not parent.is_dir():
        return []
    return [
        p for p in parent.iterdir() if p.is_dir() and not p.is_symlink() and not p.is_junction()
    ]


def _changed(folder: Path) -> date:
    newest = max((p.lstat().st_mtime for p in folder.iterdir()), default=folder.stat().st_mtime)
    return date.fromtimestamp(newest)


def find_android_folders() -> list[AndroidFolder]:
    """Os emuladores e as versões do NDK, do que mais ocupa para o que menos ocupa."""
    emulators = [p for p in _folders(_emulators_folder()) if ".avd" in p.name]
    candidates = [
        *((AndroidKind.EMULATOR, p.name.split(".avd")[0], p) for p in emulators),
        *((AndroidKind.NDK, p.name, p) for p in _folders(_ndk_folder())),
    ]
    found = [
        AndroidFolder(kind, name, path, folder_size(path), _changed(path))
        for kind, name, path in candidates
    ]
    return sorted(found, key=lambda folder: folder.size_bytes, reverse=True)


def _delete_definitions(emulator: Path) -> list[str]:
    """Apaga os `.ini` que apontam para o emulador e devolve os que não se conseguiu tratar."""
    expected = os.path.normcase(f"path={emulator}")
    failures = []
    for definition in emulator.parent.glob("*.ini"):
        try:
            lines = definition.read_text(encoding="utf-8", errors="replace").splitlines()
            if any(os.path.normcase(line) == expected for line in lines):
                definition.unlink()
        except OSError:
            failures.append(str(definition))
    return failures


def _delete(folder: AndroidFolder) -> tuple[Row, list[str]]:
    label, values = f"category.android_{folder.kind}", {"name": folder.name}
    if not folder.path.is_dir() or folder.path.is_symlink() or folder.path.is_junction():
        return Row("category.android.changed", 0, 0, values), []
    deleted = delete_whole_folder(folder.path)
    if deleted is None:
        return Row("category.android.in_use", 0, 0, values), []
    size, leftover = deleted
    if leftover is not None:
        return Row(label, 0, size, values), [str(leftover)]
    record_deleted(folder.path, size)
    emulator = folder.kind is AndroidKind.EMULATOR
    return Row(label, 1, size, values), _delete_definitions(folder.path) if emulator else []


def delete_android_folders(folders: Sequence[AndroidFolder]) -> Action:
    def run(report: Report) -> Outcome:
        rows: list[Row] = []
        failures: list[str] = []
        for done, folder in enumerate(folders):
            report(Step("cleanup.cleaning.step", done, len(folders), {"path": str(folder.path)}))
            row, folder_failures = _delete(folder)
            rows.append(row)
            failures += folder_failures
        return Outcome(
            sum(row.items or 0 for row in rows),
            sum(row.bytes_freed for row in rows),
            tuple(failures),
            rows=tuple(rows),
        )

    return run
