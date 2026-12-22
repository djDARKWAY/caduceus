"""
Uso do disco

Mede quanto ocupa cada pasta dos discos fixos, de uma vez e com o progresso no ecrã, para depois se
poder descer pelas pastas sem esperar. Só lê: não apaga nada. Não segue atalhos nem junções, e o
que não se consegue ler não conta.
"""

import os
import subprocess
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

from caduceus.config import EXPLORER_EXE
from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.free_space.recycle_bin import fixed_drives

_WORKERS = 8
_REPORT_SECONDS = 0.2


@dataclass(frozen=True)
class Entry:
    path: Path
    size_bytes: int
    is_folder: bool


def _long(path: Path | str) -> str:
    text = str(path)
    return text if text.startswith("\\\\") else f"\\\\?\\{text}"


def _key(path: Path | str) -> str:
    return str(path).removeprefix("\\\\?\\").rstrip("\\").casefold()


class DiskUsage:
    """As medições dos discos: `scan` mede, e `children` responde com o que já mediu."""

    def __init__(self) -> None:
        self._sizes: dict[str, int] = {}
        self._files = 0
        self._lock = threading.Lock()

    def _measure(self, path: str, sizes: dict[str, int]) -> int:
        checkpoint()
        total = files = 0
        folders: list[str] = []
        try:
            with os.scandir(path) as listing:
                for entry in listing:
                    try:
                        if entry.is_symlink() or entry.is_junction():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            folders.append(entry.path)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                            files += 1
                    except OSError:
                        continue
        except OSError:
            return 0
        with self._lock:
            self._files += files
        total += sum(self._measure(folder, sizes) for folder in folders)
        sizes[_key(path)] = total
        return total

    def _measure_tree(self, path: str) -> dict[str, int]:
        sizes: dict[str, int] = {}
        self._measure(path, sizes)
        return sizes

    def scan(self, roots: Sequence[Path]) -> Action:
        def run(report: Report) -> Outcome:
            self._sizes = {}
            self._files = 0
            tops: list[tuple[Path, list[str]]] = []
            for root in roots:
                try:
                    with os.scandir(_long(root)) as listing:
                        folders = [
                            e.path
                            for e in listing
                            if e.is_dir(follow_symlinks=False) and not e.is_junction()
                        ]
                except OSError:
                    continue
                tops.append((root, folders))
            with ThreadPoolExecutor(_WORKERS) as pool:
                running = [
                    pool.submit(self._measure_tree, folder)
                    for _root, folders in tops
                    for folder in folders
                ]
                pending = set(running)
                while pending:
                    _done, pending = wait(pending, timeout=_REPORT_SECONDS)
                    checkpoint()
                    values = {"files": f"{self._files:,}".replace(",", " ")}
                    finished = len(running) - len(pending)
                    report(Step("disk_usage.step", finished, len(running), values))
                for future in running:
                    self._sizes.update(future.result())
            for root, folders in tops:
                loose = sum(entry.size_bytes for entry in _files_in(root))
                inside = sum(self._sizes.get(_key(folder), 0) for folder in folders)
                self._sizes[_key(root)] = loose + inside
            return Outcome(0, 0)

        return run

    def scan_fixed_drives(self, report: Report) -> Outcome:
        return self.scan([Path(drive) for drive in fixed_drives()])(report)

    def size_of(self, path: Path) -> int:
        return self._sizes.get(_key(path), 0)

    def children(self, folder: Path) -> list[Entry]:
        """As pastas e os ficheiros de `folder`, do que mais ocupa para o que menos ocupa."""
        entries = _files_in(folder)
        try:
            with os.scandir(_long(folder)) as listing:
                entries += [
                    Entry(folder / e.name, self.size_of(folder / e.name), is_folder=True)
                    for e in listing
                    if e.is_dir(follow_symlinks=False) and not e.is_junction()
                ]
        except OSError:
            return []
        return sorted(entries, key=lambda entry: entry.size_bytes, reverse=True)


def _files_in(folder: Path) -> list[Entry]:
    files: list[Entry] = []
    try:
        with os.scandir(_long(folder)) as listing:
            for entry in listing:
                try:
                    if entry.is_file(follow_symlinks=False):
                        size = entry.stat(follow_symlinks=False).st_size
                        files.append(Entry(folder / entry.name, size, is_folder=False))
                except OSError:
                    continue
    except OSError:
        return []
    return files


def show_in_explorer(path: Path) -> Action:
    def run(_report: Report) -> Outcome:
        explorer = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), EXPLORER_EXE)
        try:
            # O Explorer só entende o `/select` com as aspas à volta do caminho, e não do argumento
            subprocess.Popen(f'"{explorer}" /select,"{path}"')
        except OSError:
            return Outcome(0, 0, notice="notice.explorer_not_opened")
        return Outcome(0, 0)

    return run
