import os
import time
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import cleaner
from caduceus.maintenance.free_space.catalog import browsers


def make_file(root: Path, name: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"test")
    old = time.time() - 2 * 3600  # o motor deixa em paz o que tem menos de 1 hora
    os.utime(path, (old, old))
    return path


def test_graphics_caches_go_and_user_data_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    root = r"Google\Chrome\User Data"
    caches = [
        make_file(tmp_path, rf"{root}\{folder}\data.bin")
        for folder in (
            "GrShaderCache",
            "GraphiteDawnCache",
            "DawnGraphiteCache",
            "DawnWebGPUCache",
            "GPUPersistentCache",
        )
    ]
    cookies = make_file(tmp_path, rf"{root}\Default\Network\Cookies")
    passwords = make_file(tmp_path, rf"{root}\Default\Login Data")
    offline = make_file(tmp_path, rf"{root}\Default\Service Worker\CacheStorage\data.bin")

    outcome = cleaner.clean_locations(browsers.LOCATIONS, lambda _: None)

    assert not any(file.exists() for file in caches)
    assert cookies.exists() and passwords.exists() and offline.exists()
    assert (outcome.items, outcome.bytes_freed) == (5, 20)
