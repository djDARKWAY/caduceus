r"""
Caches reconhecidas pela estrutura

Sem lista de nomes. Uma pasta com a `GPUCache` ou a `Cache\Cache_Data` do Chromium é um perfil de
uma aplicação Chromium, Electron ou WebView2: saem as caches (cada uma inteira ou nada), os
registos e os relatórios de falhas. Uma pasta `Saved\Config\Windows*` é a de um jogo Unreal: saem
os registos, os despejos e as caches de shaders, nunca os jogos gravados nem as definições. Os jogos
Unity deixam o `Player.log` no LocalLow. Os pacotes da Microsoft e o que as outras listas já limpam
ficam de fora.
"""

import os
from collections.abc import Iterator, Sequence
from pathlib import Path

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.free_space.cleaner import Location, cleaned_folders, subfolders

_WEB = "category.app_other_web"
_GAMES = "category.game_logs"
_WEB_ROOTS = (r"%APPDATA%", r"%LOCALAPPDATA%", r"%USERPROFILE%\AppData\LocalLow")
_WEB_DEPTH = 6
_WEB_CACHES = (
    "Cache",
    "Code Cache",
    "GPUCache",
    "DawnCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "GrShaderCache",
    "ShaderCache",
    "GraphiteDawnCache",
    "component_crx_cache",
)
_WEB_CACHE_NAMES = frozenset(name.casefold() for name in _WEB_CACHES)
_UNITY_LOGS = Location(
    r"%USERPROFILE%\AppData\LocalLow\*\*",
    _GAMES,
    pattern="Player*.log",
    min_age_hours=LOG_MIN_AGE_HOURS,
    files_only=True,
)


def _is_chromium_cache(folder: Path) -> bool:
    return (folder / "Cache_Data").is_dir() or (folder / "index").is_file()


def _web_profiles(folder: Path, depth: int) -> Iterator[tuple[Path, dict[str, Path]]]:
    """Os perfis Chromium dentro de `folder`, cada um com as suas subpastas."""
    checkpoint()
    folders = {path.name.casefold(): path for path in subfolders(folder)}
    if any(name in folders and _is_chromium_cache(folders[name]) for name in ("cache", "gpucache")):
        yield folder, folders
    if not depth:
        return
    for name, path in folders.items():
        windows_package = folder.name.casefold() == "packages" and name.startswith("microsoft")
        if name not in _WEB_CACHE_NAMES and not windows_package:
            yield from _web_profiles(path, depth - 1)


def _web_locations(covered: tuple[str, ...]) -> Iterator[Location]:
    def new(folder: Path) -> bool:
        return not f"{folder}{os.sep}".casefold().startswith(covered)

    for root in _WEB_ROOTS:
        for profile, folders in _web_profiles(Path(os.path.expandvars(root)), _WEB_DEPTH):
            for name in _WEB_CACHES:
                folder = folders.get(name.casefold())
                # Uma `Cache` sem o formato do Chromium pode ser de outra coisa
                if folder and new(folder) and (name != "Cache" or _is_chromium_cache(folder)):
                    yield Location(str(profile), _WEB, pattern=name, whole=True)
            if new(profile / "logs"):
                yield Location(
                    str(profile / "logs"),
                    _WEB,
                    pattern="*.log",
                    min_age_hours=LOG_MIN_AGE_HOURS,
                    files_only=True,
                )
            if new(profile / "Crashpad" / "reports"):
                reports = str(profile / "Crashpad" / "reports")
                yield Location(reports, _WEB, min_age_hours=LOG_MIN_AGE_HOURS)


def _unreal_locations(covered: tuple[str, ...]) -> Iterator[Location]:
    for app in subfolders(Path(os.path.expandvars("%LOCALAPPDATA%"))):
        checkpoint()
        for game in (app, *subfolders(app)):
            saved = game / "Saved"
            if not any(path.name.startswith("Windows") for path in subfolders(saved / "Config")):
                continue
            for name in ("Logs", "Crashes"):
                if not f"{saved / name}{os.sep}".casefold().startswith(covered):
                    yield Location(str(saved / name), _GAMES, min_age_hours=LOG_MIN_AGE_HOURS)
            for pattern in ("*.ushaderprecache", "*.upipelinecache"):
                yield Location(str(saved), _GAMES, pattern=pattern, files_only=True)


def structural_cache_locations(known: Sequence[Location]) -> tuple[Location, ...]:
    """Os locais de cache que há agora e que os locais `known` ainda não limpam."""
    covered = cleaned_folders(known)
    return (*_web_locations(covered), *_unreal_locations(covered), _UNITY_LOGS)
