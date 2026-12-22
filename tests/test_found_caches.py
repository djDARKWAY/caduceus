import os
import time
from pathlib import Path

from caduceus.maintenance.free_space import cleaner, found_caches


def make_old_file(root: Path, name: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"data")
    old = time.time() - 48 * 3600
    os.utime(path, (old, old))
    return path


def clean_found(*known: cleaner.Location) -> None:
    cleaner.clean_locations(found_caches.structural_cache_locations(known), lambda _: None)


def test_a_chromium_app_loses_its_caches_and_logs_but_keeps_its_data() -> None:
    roaming, local = Path(os.environ["APPDATA"]), Path(os.environ["LOCALAPPDATA"])
    app = roaming / "Any App"
    disposable = [
        make_old_file(app, name)
        for name in (
            r"Cache\Cache_Data\data_0",
            r"GPUCache\index",
            r"Code Cache\js\code",
            r"logs\main.log",
            r"Crashpad\reports\crash.dmp",
        )
    ]
    kept = [
        make_old_file(app, r"Network\Cookies"),
        make_old_file(app, "settings.json"),
        make_old_file(app, r"logs\notes.txt"),
        make_old_file(roaming / "Not Chromium", r"Cache\project.dat"),
        make_old_file(local, r"Packages\Microsoft.Component\LocalState\GPUCache\index"),
    ]

    clean_found()

    assert not any(file.exists() for file in disposable)
    assert all(file.exists() for file in kept)


def test_folders_another_cleanup_already_covers_are_not_listed_again() -> None:
    app = Path(os.environ["APPDATA"]) / "Listed App"
    make_old_file(app, r"GPUCache\index")

    listed = found_caches.structural_cache_locations(
        (cleaner.Location(str(app / "GPUCache"), "category.listed"),)
    )

    assert not [location for location in listed if location.pattern == "GPUCache"]


def test_an_unreal_game_keeps_its_saves_and_settings() -> None:
    local = Path(os.environ["LOCALAPPDATA"])
    saved = local / "Game" / "Saved"
    disposable = [make_old_file(saved, name) for name in (r"Logs\game.log", "pso.ushaderprecache")]
    kept = [
        make_old_file(saved, r"SaveGames\slot.sav"),
        make_old_file(saved, r"Config\Windows\Game.ini"),
        make_old_file(local / "Other program" / "Saved", r"Logs\history.log"),
    ]

    clean_found()

    assert not any(file.exists() for file in disposable)
    assert all(file.exists() for file in kept)
