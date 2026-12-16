"""Regressões: o que as limpezas apagavam e é do utilizador."""

import os
import time
from collections.abc import Sequence
from pathlib import Path

import pytest

from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.free_space import (
    app_caches,
    developer_caches,
    recent_history,
    system_caches,
)
from caduceus.maintenance.free_space.cleaner import Location, clean_locations


@pytest.fixture(autouse=True)
def profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))


def make_old_file(root: Path, name: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    old = time.time() - 5 * 86400
    os.utime(path, (old, old))
    return path


def clean(locations: Sequence[Location], path: str) -> None:
    clean_locations([loc for loc in locations if loc.path == path], lambda _: None)


def test_the_poetry_virtual_environments_survive_the_cache_cleanup(tmp_path: Path) -> None:
    cache = tmp_path / "pypoetry" / "Cache"
    environment = make_old_file(cache, r"virtualenvs\app-py3.12\Scripts\python.exe")
    download = make_old_file(cache, r"artifacts\package.whl")

    clean(developer_caches.LOCATIONS, r"%LOCALAPPDATA%\pypoetry\Cache")

    assert environment.exists()
    assert not download.exists()


def test_outlook_attachments_survive_the_internet_cache_cleanup(tmp_path: Path) -> None:
    cache = tmp_path / "Microsoft" / "Windows" / "INetCache"
    attachment = make_old_file(cache, r"Content.Outlook\A1B2\contract.docx")
    cached = make_old_file(cache, r"IE\page.htm")

    clean(system_caches.LOCATIONS, r"%LOCALAPPDATA%\Microsoft\Windows\INetCache")

    assert attachment.exists()
    assert not cached.exists()


@pytest.fixture
def only_dart(monkeypatch: pytest.MonkeyPatch) -> None:
    dart = tuple(
        loc for loc in developer_caches.LOCATIONS if loc.label_key == "category.dart_cache"
    )
    monkeypatch.setattr(developer_caches, "LOCATIONS", dart)
    monkeypatch.setattr(developer_caches, "clean_old_extensions", lambda _: Outcome(0, 0))
    monkeypatch.setattr(developer_caches, "estimate_old_extensions", lambda: 0)


@pytest.mark.usefixtures("only_dart")
def test_the_dart_cache_is_left_alone_while_there_are_global_tools(tmp_path: Path) -> None:
    cache = tmp_path / "Pub" / "Cache"
    files = [
        make_old_file(cache, r"bin\flutterfire.bat"),
        make_old_file(cache, r"global_packages\flutterfire_cli\pubspec.lock"),
        make_old_file(cache, r"hosted\pub.dev\dependency\lib.dart"),
    ]

    assert developer_caches.estimate_developer_caches() == 0
    developer_caches.clean_developer_caches(lambda _: None)

    assert all(file.exists() for file in files)


@pytest.mark.usefixtures("only_dart")
def test_the_dart_cache_is_cleaned_when_there_are_no_global_tools(tmp_path: Path) -> None:
    package = make_old_file(tmp_path / "Pub" / "Cache", r"hosted\pub.dev\dependency\lib.dart")

    developer_caches.clean_developer_caches(lambda _: None)

    assert not package.exists()


@pytest.mark.parametrize("name", ["word.automaticDestinations-ms", "app.customDestinations-ms"])
def test_no_jump_list_is_touched_because_the_pinned_items_live_in_them(
    tmp_path: Path, name: str
) -> None:
    recent = tmp_path / "Microsoft" / "Windows" / "Recent"
    jump_list = make_old_file(recent, rf"AutomaticDestinations\{name}")
    shortcut = make_old_file(recent, "report.lnk")

    clean_locations(recent_history.LOCATIONS, lambda _: None)

    assert jump_list.exists()
    assert not shortcut.exists()


def test_closing_apps_does_not_kill_the_programs_they_opened(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []

    def fake_tool(_executable: str, arguments: list[str], *_rest: object) -> bool:
        commands.append(arguments)
        return False

    monkeypatch.setattr(app_caches, "run_system_tool", fake_tool)

    app_caches._close_running_apps(lambda _: None)

    assert "/T" not in commands[0]
