"""
Versões antigas das extensões do VS Code

Quando uma extensão se atualiza, o VS Code marca a versão anterior no ficheiro `.obsolete` e nem
sempre a apaga. Só se apaga o que está lá marcado e que nenhum perfil tem instalado. Uma versão com
um executável ou uma biblioteca em uso fica inteira.
"""

import json
import os
import shutil
from pathlib import Path

from caduceus.maintenance.actions import Outcome, Report, Row, Step
from caduceus.maintenance.free_space.cleaner import folder_size
from caduceus.maintenance.log import record_deleted

_LOADABLE = (".exe", ".dll", ".node")


def _extensions_folder() -> Path:
    return Path.home() / ".vscode" / "extensions"


def _installed() -> set[str]:
    profiles = Path(os.environ.get("APPDATA", ""), "Code", "User", "profiles")
    manifests = [_extensions_folder() / "extensions.json", *profiles.glob("*/extensions.json")]
    names = set()
    for manifest in manifests:
        for extension in json.loads(manifest.read_text(encoding="utf-8")):
            location = extension.get("relativeLocation")
            if location:
                names.add(str(location).casefold())
    return names


def _old_versions() -> list[Path]:
    folder = _extensions_folder()
    try:
        marked = json.loads((folder / ".obsolete").read_text(encoding="utf-8"))
        installed = _installed()
    except (OSError, ValueError, AttributeError, TypeError):
        return []  # sem saber ao certo o que está instalado, não se apaga nada
    if not isinstance(marked, dict):
        return []
    return [
        path
        for name, obsolete in marked.items()
        if obsolete is True
        and name.casefold() not in installed
        and Path(name).name == name
        and (path := folder / name).is_dir()
        and not path.is_symlink()
        and not path.is_junction()
    ]


def _is_in_use(folder: Path) -> bool:
    # O Windows não deixa abrir para escrita um executável ou uma biblioteca que está carregada
    for current, _folders, files in os.walk(folder):
        for name in files:
            if name.lower().endswith(_LOADABLE):
                try:
                    with open(os.path.join(current, name), "rb+"):
                        pass
                except OSError:
                    return True
    return False


def estimate_old_extensions() -> int:
    return sum(folder_size(path) for path in _old_versions())


def clean_old_extensions(report: Report) -> Outcome:
    versions = _old_versions()
    removed = freed = 0
    failures: list[str] = []
    for done, path in enumerate(versions):
        report(Step("cleanup.cleaning.step", done, len(versions), {"path": str(path)}))
        if _is_in_use(path):
            failures.append(str(path))
            continue
        size = folder_size(path)
        shutil.rmtree(f"\\\\?\\{path}", ignore_errors=True)
        if path.exists():
            failures.append(str(path))
            freed += size - folder_size(path)
        else:
            record_deleted(path, size)
            removed += 1
            freed += size
    rows = (Row("category.vscode_old_extensions", removed, freed),) if versions else ()
    return Outcome(removed, freed, tuple(failures), rows=rows)
