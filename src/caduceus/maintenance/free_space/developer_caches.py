r"""
Limpar as caches de programação

Apaga as caches do catálogo de programação (`catalog/developer.py`) e as versões antigas das
extensões do VS Code. Os pacotes voltam a ser descarregados na próxima compilação ou instalação
(sem rede, essa falha). Não mexe nos projetos, nos `node_modules` nem na pasta `.nuget\packages`,
e não mexe na cache do Dart enquanto houver ferramentas instaladas globalmente, que dependem
dela. O que não está instalado é ignorado.
"""

import os
from pathlib import Path

from caduceus.maintenance.actions import Outcome, Report
from caduceus.maintenance.free_space.catalog import developer
from caduceus.maintenance.free_space.cleaner import (
    Location,
    clean_locations,
    estimate_locations,
    folder_size,
    preview_locations,
)
from caduceus.maintenance.free_space.vscode_extensions import (
    clean_old_extensions,
    estimate_old_extensions,
    old_versions,
)


def _has_global_dart_tools() -> bool:
    tools = Path(os.path.expandvars(r"%LOCALAPPDATA%\Pub\Cache\global_packages"))
    try:
        return any(tools.iterdir())
    except FileNotFoundError:
        return False
    except OSError:
        return True  # sem conseguir ver, a cache fica


def _locations() -> tuple[Location, ...]:
    if not _has_global_dart_tools():
        return developer.LOCATIONS
    return tuple(loc for loc in developer.LOCATIONS if loc.label_key != "category.dart_cache")


def clean_developer_caches(report: Report) -> Outcome:
    caches = clean_locations(_locations(), report)
    extensions = clean_old_extensions(report)
    return Outcome(
        caches.items + extensions.items,
        caches.bytes_freed + extensions.bytes_freed,
        caches.failures + extensions.failures,
        caches.admin_required,
        caches.rows + extensions.rows,
    )


def estimate_developer_caches() -> int:
    return estimate_locations(_locations()) + estimate_old_extensions()


def preview_developer_caches() -> list[tuple[Path, int]]:
    extensions = [(path, folder_size(path)) for path in old_versions()]
    found = [*preview_locations(_locations()), *extensions]
    return sorted(found, key=lambda pair: pair[1], reverse=True)
