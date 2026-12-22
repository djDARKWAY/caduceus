import os
import time
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import app_caches, cleaner


def test_running_apps_are_skipped_and_user_data_is_preserved(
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
    locations = tuple(loc for loc in app_caches.LOCATIONS if loc.label_key == "category.app_ea")
    monkeypatch.setattr(app_caches, "LOCATIONS", locations)
    assert cleaner.estimate_locations(locations) == 0
    outcome = cleaner.clean_locations(app_caches.LOCATIONS, lambda _: None)
    assert outcome.items == 0 and outcome.failures
    assert cache.exists() and project.exists()

    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    assert cleaner.estimate_locations(locations) == 4
    outcome = cleaner.clean_locations(app_caches.LOCATIONS, lambda _: None)
    assert outcome.items == 1
    assert not cache.exists() and project.exists()


def test_guarded_locations_are_skipped_when_running_processes_cannot_be_verified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cleaner, "running_process_names", lambda: None)
    guarded = tuple(location for location in app_caches.LOCATIONS if location.processes)
    assert guarded
    assert cleaner.idle_locations(guarded) == ()
