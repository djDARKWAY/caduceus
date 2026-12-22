"""
Pastas de software desinstalado

Procura as pastas que software conhecido deixa para trás (lançadores de jogos, utilitários de
periféricos, antivírus, ferramentas de programação e outras aplicações). Só se olha para os
fabricantes da lista abaixo, porque uma pasta desconhecida sem programa registado não prova nada.
A pasta só é proposta quando nada indica que o software está instalado: nem um programa registado
com o nome dele, nem um executável que exista dentro das suas pastas e que um programa, um serviço
ou um processo use. Se o Windows não deixar verificar, não se propõe nada. Volta a verificar-se
tudo antes de apagar.
"""

import os
import re
import winreg
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from caduceus.maintenance.actions import Action, Outcome, Report
from caduceus.maintenance.apps.installed_programs import split_command
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.free_space.cleaner import Location, clean_locations, folder_size
from caduceus.maintenance.free_space.recycle_bin import fixed_drives
from caduceus.maintenance.performance.process_memory import memory_by_executable

_RESULT_KEY = "cleanup.leftover.result"
_UNINSTALL_KEYS = (
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
)
_SERVICES_KEY = r"SYSTEM\CurrentControlSet\Services"
_STORE_PACKAGES_KEY = (
    r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
    r"\AppModel\Repository\Packages"
)
# Onde as pastas dos fabricantes costumam ficar. Os documentos ficam de fora: têm jogos gravados
_LOCATION_VARIABLES = (
    "ProgramFiles",
    "ProgramFiles(x86)",
    "ProgramData",
    "LOCALAPPDATA",
    "APPDATA",
)


@dataclass(frozen=True)
class Vendor:
    folders: tuple[str, ...]  # os nomes das pastas que deixa
    names: tuple[str, ...]  # como aparece nos programas instalados


VENDORS = (
    Vendor(
        ("Epic", "Epic Games", "EpicGamesLauncher", "EpicInstallerTemp"),
        ("Epic Games", "Epic Online Services"),
    ),
    Vendor(
        ("Electronic Arts", "EA Games", "EA Desktop", "Origin"),
        ("Electronic Arts", "EA app", "Origin"),
    ),
    Vendor(("Rockstar Games",), ("Rockstar",)),
    Vendor(
        ("Piriform", "CCleaner", "Recuva", "Defraggler", "Speccy"),
        ("Piriform", "CCleaner", "Recuva", "Defraggler", "Speccy"),
    ),
    Vendor(("Razer", "Razer Chroma SDK"), ("Razer",)),
    Vendor(("Ubisoft", "Ubisoft Game Launcher"), ("Ubisoft",)),
    Vendor(("Battle.net", "Blizzard Entertainment"), ("Battle.net", "Blizzard")),
    Vendor(("GOG.com", "GOG Galaxy"), ("GOG", "GOG.com")),
    Vendor(("Riot Games",), ("Riot Games", "VALORANT", "League of Legends")),
    Vendor(("Corsair",), ("Corsair", "iCUE")),
    Vendor(("SteelSeries",), ("SteelSeries",)),
    Vendor(("Logitech", "Logi", "LGHUB", "Logishrd"), ("Logitech", "Logi", "LGHUB")),
    Vendor(("AVAST Software", "avast! sandbox"), ("Avast",)),
    Vendor(("McAfee",), ("McAfee",)),
    Vendor(("Norton", "NortonInstaller", "Norton sandbox"), ("Norton",)),
    Vendor(("IObit",), ("IObit",)),
    Vendor(("Wondershare",), ("Wondershare",)),
    Vendor(("BlueStacks", "BlueStacks_nxt"), ("BlueStacks",)),
    Vendor(("Adobe",), ("Adobe",)),
    Vendor(("Autodesk",), ("Autodesk", "AutoCAD")),
    # O instalador do TikTok LIVE Studio fica numa pasta com o número da aplicação
    Vendor(("TikTok LIVE Studio", "app_shell_cache_8311"), ("TikTok LIVE Studio",)),
    Vendor(("JetBrains",), ("JetBrains",)),
    Vendor(
        ("hydralauncher", "gg.hydralauncher.installer", "hydralauncher-updater"),
        ("Hydra", "hydralauncher"),
    ),
    Vendor(("ClickUp",), ("ClickUp",)),
    Vendor(("Antigravity", "Antigravity IDE", "antigravity-updater"), ("Antigravity",)),
    Vendor(("Thunderstore Mod Manager",), ("Thunderstore", "Overwolf")),
    Vendor(("Overwolf",), ("Overwolf",)),
    Vendor(("AmazonGameStudios", "Amazon Games"), ("Amazon Games", "Amazon Game Studios")),
    Vendor(("com.oxygenxml",), ("Oxygen XML", "SyncRO Soft")),
    Vendor(("discord",), ("Discord",)),
    Vendor(("Slack",), ("Slack",)),
    Vendor(("Zoom",), ("Zoom",)),
    Vendor(("Spotify",), ("Spotify",)),
    Vendor(("Telegram Desktop",), ("Telegram",)),
    Vendor(("Notion",), ("Notion",)),
    Vendor(("Figma",), ("Figma",)),
    Vendor(("obsidian",), ("Obsidian",)),
    Vendor(("Postman",), ("Postman",)),
    Vendor(("Insomnia",), ("Insomnia",)),
    Vendor(("GitKraken",), ("GitKraken",)),
    Vendor(("obs-studio",), ("OBS Studio",)),
    Vendor(("vlc",), ("VLC",)),
    Vendor(("uTorrent", "uTorrent Web"), ("uTorrent", "µTorrent")),
    Vendor(("BitTorrent",), ("BitTorrent",)),
    Vendor(("qBittorrent",), ("qBittorrent",)),
    Vendor(("CurseForge",), ("CurseForge",)),
    Vendor(("Medal",), ("Medal",)),
    Vendor(("Mendeley Desktop", "Mendeley Reference Manager"), ("Mendeley",)),
)
_VENDOR_BY_FOLDER = {name.casefold(): vendor for vendor in VENDORS for name in vendor.folders}


@dataclass(frozen=True)
class Leftover:
    path: Path
    size: int


def is_known_folder(name: str) -> bool:
    """Se a pasta é de um fabricante da lista, que se trata aqui."""
    return name.casefold() in _VENDOR_BY_FOLDER


@dataclass(frozen=True)
class Installed:
    names: tuple[str, ...]  # o nome e o editor de cada programa registado e aplicação da Store
    executables: tuple[str, ...]  # caminhos que existem, em minúsculas


def _subkeys(hive: int, path: str) -> Iterator[str]:
    try:
        with winreg.OpenKey(hive, path) as key:
            names = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
    except FileNotFoundError:
        return
    yield from (f"{path}\\{name}" for name in names)


def _value(hive: int, path: str, name: str) -> str:
    try:
        with winreg.OpenKey(hive, path) as key:
            value = winreg.QueryValueEx(key, name)[0]
    except OSError:
        return ""
    return value if isinstance(value, str) else ""


def _existing_path(command: str) -> str | None:
    """O caminho que o comando (ou o caminho) refere, se existir, em minúsculas."""
    parts = split_command(command.removeprefix("\\??\\"))
    if parts is None:
        return None
    path = parts[0].rsplit(",", 1)[0]  # o DisplayIcon junta o número do ícone
    return path.casefold() if os.path.isabs(path) and os.path.exists(path) else None


def _registered_programs() -> tuple[list[str], list[str]]:
    names: list[str] = []
    paths: list[str] = []
    for hive, root in _UNINSTALL_KEYS:
        for key in _subkeys(hive, root):
            location = os.path.expandvars(_value(hive, key, "InstallLocation")).strip('" ')
            if location and not os.path.exists(location):
                continue  # o registo ficou, mas a instalação já não está lá
            names.append(f"{_value(hive, key, 'DisplayName')} {_value(hive, key, 'Publisher')}")
            if location:
                paths.append(location.casefold())
            for value_name in ("UninstallString", "DisplayIcon"):
                if found := _existing_path(_value(hive, key, value_name)):
                    paths.append(found)
    return names, paths


def _store_packages() -> Iterator[str]:
    for key in _subkeys(winreg.HKEY_CURRENT_USER, _STORE_PACKAGES_KEY):
        package = key.rsplit("\\", 1)[1].split("_")[0]
        # «SpotifyAB.SpotifyMusic» só se compara com «Spotify» depois de separadas as palavras
        yield " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", package))


def installed_software() -> Installed | None:
    """O que prova que há software instalado, ou None se não se conseguiu verificar."""
    try:
        names, paths = _registered_programs()
        names += _store_packages()
        for key in _subkeys(winreg.HKEY_LOCAL_MACHINE, _SERVICES_KEY):
            command = _value(winreg.HKEY_LOCAL_MACHINE, key, "ImagePath")
            if found := _existing_path(command):
                paths.append(found)
    except OSError:
        return None
    running = memory_by_executable()
    if not running:
        return None
    return Installed(tuple(names), (*paths, *(path.casefold() for path in running)))


def _is_installed(vendor: Vendor, folders: Sequence[Path], installed: Installed) -> bool:
    words = "|".join(re.escape(name) for name in vendor.names)
    pattern = re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE)
    if any(pattern.search(name) for name in installed.names):
        return True
    prefixes = tuple(str(folder).casefold() + "\\" for folder in folders)
    return any(f"{path}\\".startswith(prefixes) for path in installed.executables)


def _locations_to_search() -> list[Path]:
    values = (os.environ.get(name) for name in _LOCATION_VARIABLES)
    return [
        *(Path(drive) for drive in fixed_drives()),
        *(Path(value) for value in values if value),
    ]


def _vendor_folders() -> dict[Vendor, list[Path]]:
    found: dict[Vendor, list[Path]] = {}
    for location in _locations_to_search():
        checkpoint()
        try:
            with os.scandir(location) as listing:
                entries = list(listing)
        except OSError:
            continue
        for entry in entries:
            vendor = _VENDOR_BY_FOLDER.get(entry.name.casefold())
            if vendor and entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                found.setdefault(vendor, []).append(Path(entry.path))
    return found


def _orphan_folders() -> list[Path]:
    candidates = _vendor_folders()
    if not candidates or (installed := installed_software()) is None:
        return []
    return [
        folder
        for vendor, folders in candidates.items()
        if not _is_installed(vendor, folders, installed)
        for folder in folders
    ]


def find_leftover_folders() -> list[Leftover]:
    """As pastas de software desinstalado, da que mais ocupa para a que menos ocupa."""
    found = [Leftover(path, folder_size(path)) for path in _orphan_folders()]
    return sorted(found, key=lambda leftover: -leftover.size)


def _location(folder: Path) -> Location:
    profile = os.environ.get("USERPROFILE")
    return Location(
        str(folder.parent),
        _RESULT_KEY,
        pattern=folder.name,
        min_age_hours=0,
        needs_admin=not (profile and Path(profile) in folder.parents),
    )


def delete_leftover_folders(leftovers: Sequence[Leftover]) -> Action:
    def run(report: Report) -> Outcome:
        orphans = set(_orphan_folders())
        verified = [leftover.path for leftover in leftovers if leftover.path in orphans]
        outcome = clean_locations([_location(path) for path in verified], report)
        kept = [str(leftover.path) for leftover in leftovers if leftover.path not in orphans]
        kept += [str(path) for path in verified if path.exists()]
        failures = tuple(dict.fromkeys((*outcome.failures, *kept)))
        return Outcome(
            outcome.items,
            outcome.bytes_freed,
            failures,
            outcome.admin_required,
            outcome.rows,
        )

    return run
