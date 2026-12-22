"""
Versões antigas de aplicações

As aplicações instaladas com o Squirrel guardam uma pasta por versão, e o Ubisoft Connect uma por
cada atualização que descarregou. Fica a mais recente (no Ubisoft Connect as duas mais recentes: a
instalada e a que ainda possa estar por aplicar), e cada uma das anteriores apaga-se inteira ou
nada.
"""

import os
import re
from pathlib import Path

from caduceus.maintenance.free_space.cleaner import Location

_CATEGORY = "category.app_old_versions"
_SQUIRREL_VERSION = re.compile(r"app-(\d+(?:\.\d+)*)", re.IGNORECASE)
_SQUIRREL_TOOLS = ("update.exe", "squirrel.exe")
_UBISOFT_PATCHES = r"%PROGRAMDATA%\Ubisoft\Ubisoft Game Launcher\patch"
_UBISOFT_PROCESSES = ("upc", "UbisoftConnect", "UplayWebCore")


def _subfolders(folder: Path) -> list[Path]:
    if not folder.is_absolute():
        return []  # uma variável em falta não pode apontar a procura para a pasta atual
    try:
        with os.scandir(folder) as listing:
            return [
                Path(entry.path)
                for entry in listing
                if entry.is_dir(follow_symlinks=False) and not entry.is_junction()
            ]
    except OSError:
        return []


def _old_version(folder: Path, processes: tuple[str, ...], needs_admin: bool = False) -> Location:
    return Location(
        str(folder.parent),
        _CATEGORY,
        pattern=folder.name,
        needs_admin=needs_admin,
        processes=processes,
        whole=True,
    )


def _squirrel(app: Path) -> list[Location]:
    if not all(os.path.isfile(app / mark) for mark in ("Update.exe", r"packages\RELEASES")):
        return []
    versions = sorted(
        (tuple(int(part) for part in match[1].split(".")), folder)
        for folder in _subfolders(app)
        if (match := _SQUIRREL_VERSION.fullmatch(folder.name))
    )
    if len(versions) < 2:
        return []
    *older, (_, newest) = versions
    # O executável da raiz abre a versão mais recente: se ela não o tem, a atualização ficou a meio
    stubs = [exe.name for exe in app.glob("*.exe") if exe.name.casefold() not in _SQUIRREL_TOOLS]
    if not stubs or not all(os.path.isfile(newest / name) for name in stubs):
        return []
    processes = ("Update", "Squirrel", *(Path(name).stem for name in stubs))
    return [_old_version(folder, processes) for _, folder in older]


def _ubisoft() -> list[Location]:
    patches = _subfolders(Path(os.path.expandvars(_UBISOFT_PATCHES)))
    numbered = sorted(
        (folder for folder in patches if folder.name.isdecimal()),
        key=lambda folder: int(folder.name),
    )
    return [_old_version(folder, _UBISOFT_PROCESSES, needs_admin=True) for folder in numbered[:-2]]


def old_version_locations() -> tuple[Location, ...]:
    """Um local por cada versão antiga que há agora."""
    apps = _subfolders(Path(os.path.expandvars("%LOCALAPPDATA%")))
    return (*(location for app in apps for location in _squirrel(app)), *_ubisoft())
