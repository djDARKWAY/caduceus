"""
Workspaces do VS Code de pastas apagadas

O VS Code guarda, por cada pasta que abriu, o histórico de chat, os separadores e outro estado, e
não o apaga quando a pasta desaparece. Só conta como apagada uma pasta de um disco fixo presente que
já não existe: as remotas, as de rede e as de discos amovíveis ficam de fora. Antes de apagar, cada
workspace é verificado outra vez, e o que o VS Code tiver aberto fica inteiro.
"""

import json
import os
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

from caduceus.maintenance.actions import Action, Outcome, Report, Row, Step
from caduceus.maintenance.free_space.cleaner import folder_size
from caduceus.maintenance.free_space.recycle_bin import fixed_drives
from caduceus.maintenance.log import record_deleted

_LOCAL_PATH = re.compile(r"^/([a-zA-Z]:/.+)")


@dataclass(frozen=True)
class Workspace:
    storage: Path
    project: Path
    size_bytes: int
    last_used: date


def _deleted_project(storage: Path) -> Path | None:
    """A pasta ou o ficheiro a que o workspace pertence, se já não existe; None em qualquer outro
    caso, incluindo não se conseguir saber."""
    try:
        data = json.loads((storage / "workspace.json").read_text(encoding="utf-8"))
        uri = urlparse(data.get("folder") or data.get("workspace") or "")
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    local = _LOCAL_PATH.match(unquote(uri.path))
    if uri.scheme != "file" or uri.netloc or local is None:
        return None
    project = Path(local[1])
    if f"{project.drive.upper()}\\" not in fixed_drives():
        return None
    try:
        os.stat(project)
    except FileNotFoundError:
        return project
    except OSError:
        return None
    return None


def find_deleted_workspaces() -> list[Workspace]:
    """Os workspaces de pastas que já não existem, do que mais ocupa para o que menos ocupa."""
    root = Path(os.environ.get("APPDATA", ""), "Code", "User", "workspaceStorage")
    if not root.is_absolute() or not root.is_dir():
        return []
    found = []
    for storage in root.iterdir():
        if storage.is_symlink() or storage.is_junction() or not storage.is_dir():
            continue
        project = _deleted_project(storage)
        if project is not None:
            last_used = date.fromtimestamp(storage.stat().st_mtime)
            found.append(Workspace(storage, project, folder_size(storage), last_used))
    return sorted(found, key=lambda workspace: workspace.size_bytes, reverse=True)


def _delete_workspace(workspace: Workspace) -> tuple[Row, list[str]]:
    values = {"name": workspace.project.name}
    if _deleted_project(workspace.storage) != workspace.project:
        return Row("category.vscode_workspace.changed", 0, 0, values), []
    # Com um ficheiro aberto lá dentro o Windows recusa mudar o nome, e nada se apaga
    aside = workspace.storage.with_name(f"{workspace.storage.name}.caduceus-delete")
    try:
        os.rename(workspace.storage, aside)
    except OSError:
        return Row("category.vscode_workspace.in_use", 0, 0, values), []
    size = folder_size(aside)
    shutil.rmtree(f"\\\\?\\{aside}", ignore_errors=True)
    if aside.exists():
        return Row("category.vscode_workspace", 0, size - folder_size(aside), values), [str(aside)]
    record_deleted(f"{workspace.storage}  (VS Code data for {workspace.project})", size)
    return Row("category.vscode_workspace", 1, size, values), []


def delete_workspaces(workspaces: Sequence[Workspace]) -> Action:
    def run(report: Report) -> Outcome:
        rows: list[Row] = []
        failures: list[str] = []
        for done, workspace in enumerate(workspaces):
            step = {"path": str(workspace.project)}
            report(Step("cleanup.cleaning.step", done, len(workspaces), step))
            row, workspace_failures = _delete_workspace(workspace)
            rows.append(row)
            failures += workspace_failures
        return Outcome(
            sum(row.items or 0 for row in rows),
            sum(row.bytes_freed for row in rows),
            tuple(failures),
            rows=tuple(rows),
        )

    return run
