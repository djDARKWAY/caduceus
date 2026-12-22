"""Regressões: o que as limpezas apagavam e é do utilizador."""

import os
import time
from collections.abc import Sequence
from pathlib import Path

import pytest

from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.free_space import (
    app_caches,
    cleaner,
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


_APP_CACHES = {
    "category.app_google_earth": r"Profile\AppData\LocalLow\Google\GoogleEarth\Cache\db\a.ldb",
    "category.app_office": r"Microsoft\Office\16.0\Wef\webview2\id\2\EBWebView\Default\Cache\a",
    "category.app_clipchamp": r"Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState\EBWebView"
    r"\Default\Cache\a",
    "category.app_outlook": r"Microsoft\Olk\EBWebView\Default\Cache\a",
    "category.asus_logs": r"ProgramData\ASUS\ARMOURY CRATE Diagnosis\Service\Service.log.1",
    "category.expo_cache": r"Profile\.expo\expo-go\body.bin",
    "category.gradle_jdk_archives": r"Profile\.gradle\jdks\jdk-17.zip",
}
_USER_DATA_BESIDE_THE_CACHES = (
    r"Profile\AppData\LocalLow\Google\GoogleEarth\myplaces.kml",
    r"Profile\AppData\LocalLow\Google\GoogleEarth\Cache\pro_cookies.dat",
    r"Microsoft\Office\16.0\Wef\sideloaded\manifest.xml",
    r"Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState\EBWebView\Default\IndexedDB\project",
    r"Microsoft\Olk\Attachments\contract.docx",
    r"ProgramData\ASUS\ARMOURY CRATE Diagnosis\Service\settings.ini",
    r"Profile\.expo\state.json",
    r"Profile\.gradle\jdks\jdk-17\bin\java.exe",
)


def test_the_new_caches_are_removed_and_the_user_data_beside_them_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Profile"))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "ProgramData"))
    monkeypatch.setattr(cleaner, "is_admin", lambda: True)
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    caches = [make_old_file(tmp_path, name) for name in _APP_CACHES.values()]
    kept = [make_old_file(tmp_path, name) for name in _USER_DATA_BESIDE_THE_CACHES]
    locations = [
        location
        for module in (app_caches, system_caches, developer_caches)
        for location in module.LOCATIONS
        if location.label_key in _APP_CACHES
    ]
    # Só se corre o que aponta para a pasta do teste: o resto apagaria no PC a sério
    assert all(
        location.path.startswith(("%LOCALAPPDATA%", "%USERPROFILE%", "%PROGRAMDATA%"))
        for location in locations
    )

    clean_locations(locations, lambda _: None)

    assert [path for path in caches if path.exists()] == []
    assert [path for path in kept if not path.exists()] == []
