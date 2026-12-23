import os
import time
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import cleaner
from caduceus.maintenance.free_space.catalog import apps


def test_running_apps_and_user_data_are_kept(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: {"eadesktop"})
    root = tmp_path / "EADesktop"
    cache = root / "cache" / "asset.bin"
    project = root / "user-data" / "save.dat"
    for file in (cache, project):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"keep")
        old = time.time() - 172800
        os.utime(file, (old, old))
    locations = tuple(loc for loc in apps.LOCATIONS if loc.label_key == "category.app_ea")
    monkeypatch.setattr(apps, "LOCATIONS", locations)
    assert cleaner.estimate_locations(locations) == 0
    outcome = cleaner.clean_locations(apps.LOCATIONS, lambda _: None)
    assert outcome.items == 0 and outcome.failures
    assert cache.exists() and project.exists()

    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    assert cleaner.estimate_locations(locations) == 4
    outcome = cleaner.clean_locations(apps.LOCATIONS, lambda _: None)
    assert outcome.items == 1
    assert not cache.exists() and project.exists()


def test_unknown_processes_skip_guarded_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cleaner, "running_process_names", lambda: None)
    guarded = tuple(location for location in apps.LOCATIONS if location.processes)
    assert guarded
    assert cleaner.idle_locations(guarded) == ()


def test_tlauncher_backups_spare_the_worlds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    backup = tmp_path / ".minecraft" / "backup" / "worlds" / "copy.zip"
    world = tmp_path / ".minecraft" / "saves" / "world" / "level.dat"
    for file in (backup, world):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"data")
        os.utime(file, (0, 0))
    locations = tuple(
        location
        for location in apps.LOCATIONS
        if location.label_key == "category.app_minecraft_backups"
    )

    cleaner.clean_locations(locations, lambda _: None)

    assert not backup.exists() and world.exists()


def test_lightroom_smart_previews_survive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    catalog = tmp_path / "Pictures" / "Lightroom"
    previews = catalog / "Lightroom Catalog Previews.lrdata"
    smart = catalog / "Lightroom Catalog Smart Previews.lrdata"
    for folder in (previews, smart):
        folder.mkdir(parents=True)
        (folder / "data.bin").write_bytes(b"data")
    locations = tuple(
        location for location in apps.LOCATIONS if location.label_key == "category.app_lightroom"
    )

    cleaner.clean_locations(locations, lambda _: None)

    assert not previews.exists() and smart.exists()


def test_files_just_deleted_from_dropbox_stay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    deleted = tmp_path / "Dropbox" / ".dropbox.cache" / "report.docx"
    deleted.parent.mkdir(parents=True)
    deleted.write_bytes(b"data")
    two_days_ago = time.time() - 2 * 86400
    os.utime(deleted, (two_days_ago, two_days_ago))
    locations = tuple(
        location for location in apps.LOCATIONS if location.label_key == "category.app_dropbox"
    )

    cleaner.clean_locations(locations, lambda _: None)

    assert deleted.exists()
