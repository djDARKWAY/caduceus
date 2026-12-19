"""Restos descartáveis de aplicações com evidência positiva de desinstalação."""

import hashlib
import json
import os
import uuid
import winreg
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from caduceus.config import SETTINGS_FOLDER
from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.apps.installed_programs import InstalledProgram, list_installed_programs
from caduceus.maintenance.free_space import app_caches, browser_caches
from caduceus.maintenance.free_space.cleaner import Location, clean_locations, estimate_locations
from caduceus.maintenance.free_space.recycle_bin import fixed_drives
from caduceus.maintenance.powershell import json_records, run_powershell

_FAMILIES = {
    "ea app": "category.app_ea",
    "battle.net": "category.app_battle_net",
    "gog galaxy": "category.app_gog",
    "riot client": "category.app_riot",
    "rockstar games launcher": "category.app_rockstar",
    "davinci resolve": "category.app_resolve",
    "capcut": "category.app_capcut",
    "adobe after effects": "category.app_after_effects",
    "blender": "category.app_blender",
    "autodesk": "category.app_autodesk",
    "sketchup": "category.app_sketchup",
    "affinity": "category.app_affinity",
    "discord": "category.app_discord",
    "slack": "category.app_slack",
    "spotify": "category.app_spotify",
    "notion": "category.app_notion",
    "obsidian": "category.app_obsidian",
    "postman": "category.app_postman",
    "librewolf": "category.browser_librewolf",
    "waterfox": "category.browser_waterfox",
    "arc": "category.browser_arc",
}
_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
_REGISTRY_ROOTS = (
    (winreg.HKEY_LOCAL_MACHINE, _UNINSTALL),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER, _UNINSTALL),
)


@dataclass(frozen=True)
class Evidence:
    name: str
    install_location: str
    hive: int
    key_path: str
    stale: bool = False


@dataclass(frozen=True)
class Orphan:
    category: str
    evidence: Evidence
    size: int


def _family(name: str) -> str | None:
    folded = name.casefold().strip()
    return next(
        (
            category
            for prefix, category in _FAMILIES.items()
            if folded == prefix or folded.startswith(prefix + " ")
        ),
        None,
    )


def _evidence_folder() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / SETTINGS_FOLDER / "uninstalled-apps"


def remember_uninstall(program: InstalledProgram) -> None:
    """Regista apenas uma desinstalação que o chamador já confirmou no registo."""
    if not _family(program.name) or not program.install_location:
        return
    value = Evidence(program.name, program.install_location, program.hive, program.key_path)
    try:
        folder = _evidence_folder()
        folder.mkdir(parents=True, exist_ok=True)
        identity = hashlib.sha256(f"{value.hive}:{value.key_path}".encode()).hexdigest()
        temporary = folder / f"{uuid.uuid4().hex}.tmp"
        temporary.write_text(json.dumps(value.__dict__), encoding="utf-8")
        temporary.replace(folder / f"{identity}.json")
    except (OSError, KeyError):
        return


def _evidence() -> list[Evidence]:
    found = []
    try:
        files = list(_evidence_folder().glob("*.json"))
    except (OSError, KeyError):
        files = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and isinstance(data.get("name"), str)
                and isinstance(data.get("install_location"), str)
                and isinstance(data.get("hive"), int)
                and isinstance(data.get("key_path"), str)
            ):
                found.append(
                    Evidence(data["name"], data["install_location"], data["hive"], data["key_path"])
                )
        except (OSError, ValueError):
            continue
    found.extend(
        Evidence(p.name, p.install_location, p.hive, p.key_path, True)
        for p in list_installed_programs()
        if p.has_missing_uninstaller and _family(p.name)
    )
    return found


def _registered_families(evidence: Evidence) -> set[str] | None:
    families: set[str] = set()
    for hive, root in _REGISTRY_ROOTS:
        try:
            with winreg.OpenKey(hive, root) as registry:
                keys = [
                    winreg.EnumKey(registry, i) for i in range(winreg.QueryInfoKey(registry)[0])
                ]
        except FileNotFoundError:
            continue
        except OSError:
            return None
        for key in keys:
            path = root + "\\" + key
            if (
                evidence.stale
                and hive == evidence.hive
                and path.casefold() == evidence.key_path.casefold()
            ):
                continue
            try:
                with winreg.OpenKey(hive, path) as program:
                    name = winreg.QueryValueEx(program, "DisplayName")[0]
            except FileNotFoundError:
                continue
            except OSError:
                return None
            if isinstance(name, str) and (category := _family(name)):
                families.add(category)
    packages = json_records(
        run_powershell(
            "$ErrorActionPreference = 'Stop'; ConvertTo-Json -InputObject "
            "@(Get-AppxPackage -PackageTypeFilter Main | Select-Object Name) -Compress"
        )
    )
    if packages is None:
        return None
    for package in packages:
        name = package.get("Name")
        if not isinstance(name, str):
            return None
        compact = "".join(character for character in name.casefold() if character.isalnum())
        for prefix, category in _FAMILIES.items():
            if prefix.replace(" ", "").replace(".", "") in compact:
                families.add(category)
    return families


def _verified(evidence: Evidence) -> str | None:
    category = _family(evidence.name)
    path = Path(os.path.expandvars(evidence.install_location))
    if (
        not category
        or not path.is_absolute()
        or path.anchor.casefold() not in {d.casefold() for d in fixed_drives()}
    ):
        return None
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    except OSError:
        return None
    else:
        return None
    if not any(
        evidence.hive == hive and evidence.key_path.casefold().startswith(root.casefold() + "\\")
        for hive, root in _REGISTRY_ROOTS
    ):
        return None
    if evidence.stale:
        # A entrada órfã tem de continuar a provar a falta do desinstalador e da instalação.
        if not any(
            p.hive == evidence.hive
            and p.key_path == evidence.key_path
            and p.has_missing_uninstaller
            for p in list_installed_programs()
        ):
            return None
    else:
        try:
            with winreg.OpenKey(evidence.hive, evidence.key_path):
                return None
        except FileNotFoundError:
            pass
        except OSError:
            return None
    registered = _registered_families(evidence)
    return category if registered is not None and category not in registered else None


def _locations(category: str) -> tuple[Location, ...]:
    return tuple(
        location
        for location in (*app_caches.LOCATIONS, *browser_caches.LOCATIONS)
        if location.label_key == category
        and location.path.upper().startswith(("%LOCALAPPDATA%\\", "%APPDATA%\\", "%USERPROFILE%\\"))
    )


def find_orphans() -> list[Orphan]:
    found: dict[str, Orphan] = {}
    for evidence in _evidence():
        category = _verified(evidence)
        if category and category not in found:
            size = estimate_locations(_locations(category))
            if size:
                found[category] = Orphan(category, evidence, size)
    return sorted(found.values(), key=lambda orphan: -orphan.size)


def delete_orphans(orphans: Sequence[Orphan]) -> Action:
    def run(report: Report) -> Outcome:
        items = freed = 0
        failures: list[str] = []
        for index, orphan in enumerate(orphans):
            report(
                Step("cleanup.cleaning.step", index, len(orphans), {"path": orphan.evidence.name})
            )
            if _verified(orphan.evidence) != orphan.category:
                failures.append(orphan.evidence.name)
                continue
            outcome = clean_locations(_locations(orphan.category), report)
            items += outcome.items
            freed += outcome.bytes_freed
            failures.extend(outcome.failures)
            failures.extend(outcome.admin_required)
        return Outcome(items, freed, tuple(failures))

    return run
