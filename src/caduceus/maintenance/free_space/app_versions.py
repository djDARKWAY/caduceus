"""
Versões antigas de aplicações

As aplicações instaladas com o Squirrel e o Opera guardam uma pasta por versão, e o Ubisoft Connect
uma por cada atualização que descarregou. Fica a mais recente (no Opera, a que está instalada e as
que sejam mais novas; no Ubisoft Connect, as duas mais recentes: a instalada e a que ainda possa
estar por aplicar), e cada uma das anteriores apaga-se inteira ou nada. No Squirrel saem também os
pacotes de atualização já aplicados: sem eles, a atualização seguinte descarrega a aplicação toda.
"""

import json
import os
import re
from pathlib import Path

from caduceus.maintenance.free_space.cleaner import Location, subfolders

_CATEGORY = "category.app_old_versions"
_SQUIRREL_VERSION = re.compile(r"app-(\d+(?:\.\d+)*)", re.IGNORECASE)
_SQUIRREL_TOOLS = ("update.exe", "squirrel.exe")
_PACKAGES_CATEGORY = "category.app_update_leftovers"
_OPERA_INSTALLS = (r"%LOCALAPPDATA%\Programs\Opera", r"%LOCALAPPDATA%\Programs\Opera GX")
_OPERA_VERSION = re.compile(r"\d+(?:\.\d+)+")
_OPERA_PROCESSES = ("opera", "installer", "opera_autoupdate")
_UBISOFT_PATCHES = r"%PROGRAMDATA%\Ubisoft\Ubisoft Game Launcher\patch"
_UBISOFT_PROCESSES = ("upc", "UbisoftConnect", "UplayWebCore")


def _old_version(folder: Path, processes: tuple[str, ...], needs_admin: bool = False) -> Location:
    return Location(
        str(folder.parent),
        _CATEGORY,
        pattern=folder.name,
        needs_admin=needs_admin,
        processes=processes,
        whole=True,
    )


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _squirrel(app: Path) -> list[Location]:
    if not all(os.path.isfile(app / mark) for mark in ("Update.exe", r"packages\RELEASES")):
        return []
    versions = sorted(
        (_version(match[1]), folder)
        for folder in subfolders(app)
        if (match := _SQUIRREL_VERSION.fullmatch(folder.name))
    )
    if not versions:
        return []
    *older, (_, newest) = versions
    # O executável da raiz abre a versão mais recente: se ela não o tem, a atualização ficou a meio
    stubs = [exe.name for exe in app.glob("*.exe") if exe.name.casefold() not in _SQUIRREL_TOOLS]
    if not stubs or not all(os.path.isfile(newest / name) for name in stubs):
        return []
    processes = ("Update", "Squirrel", *(Path(name).stem for name in stubs))
    packages = Location(
        str(app / "packages"),
        _PACKAGES_CATEGORY,
        pattern="*.nupkg",
        min_age_hours=24,
        files_only=True,
        processes=processes,
    )
    return [packages, *(_old_version(folder, processes) for _, folder in older)]


def _opera(install: Path) -> list[Location]:
    try:
        status = json.loads((install / "installation_status.json").read_bytes())
    except (OSError, ValueError):
        return []
    current = str(status.get("_subfolder", "")) if isinstance(status, dict) else ""
    # Sem a biblioteca principal, a versão indicada não está completa e nada se apaga
    if (
        not _OPERA_VERSION.fullmatch(current)
        or not (install / current / "opera_browser.dll").is_file()
    ):
        return []
    return [
        _old_version(folder, _OPERA_PROCESSES)
        for folder in subfolders(install)
        if _OPERA_VERSION.fullmatch(folder.name) and _version(folder.name) < _version(current)
    ]


def _ubisoft() -> list[Location]:
    patches = subfolders(Path(os.path.expandvars(_UBISOFT_PATCHES)))
    numbered = sorted(
        (folder for folder in patches if folder.name.isdecimal()),
        key=lambda folder: int(folder.name),
    )
    return [_old_version(folder, _UBISOFT_PROCESSES, needs_admin=True) for folder in numbered[:-2]]


def old_version_locations() -> tuple[Location, ...]:
    """Um local por cada versão antiga que há agora, e os pacotes de atualização do Squirrel."""
    apps = subfolders(Path(os.path.expandvars("%LOCALAPPDATA%")))
    operas = (Path(os.path.expandvars(install)) for install in _OPERA_INSTALLS)
    return (
        *(location for app in apps for location in _squirrel(app)),
        *(location for install in operas for location in _opera(install)),
        *_ubisoft(),
    )
