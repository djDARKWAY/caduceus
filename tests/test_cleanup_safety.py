"""Regressões: o que as limpezas apagavam e é do utilizador."""

import os
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.free_space import (
    cleaner,
    developer_caches,
    recent_history,
    system_caches,
)
from caduceus.maintenance.free_space.catalog import apps, developer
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


def test_poetry_environments_survive(tmp_path: Path) -> None:
    cache = tmp_path / "pypoetry" / "Cache"
    environment = make_old_file(cache, r"virtualenvs\app-py3.12\Scripts\python.exe")
    download = make_old_file(cache, r"artifacts\package.whl")

    clean(developer.LOCATIONS, r"%LOCALAPPDATA%\pypoetry\Cache")

    assert environment.exists()
    assert not download.exists()


def test_corepack_in_use_is_not_left_half_deleted(
    tmp_path: Path, start_program: Callable[[Path], subprocess.Popen[bytes]]
) -> None:
    version = tmp_path / "node" / "corepack" / "v1" / "pnpm" / "12.21.0"
    script = make_old_file(version, r"dist\pnpm.mjs")
    start_program(version / "pnpm-native.exe")

    clean(developer.LOCATIONS, r"%LOCALAPPDATA%\node\corepack\v1")

    assert script.exists()


def test_corepack_recent_marker_does_not_outlive_its_files(tmp_path: Path) -> None:
    # O Corepack extrai os ficheiros com a data de 1985 e escreve o `.corepack` na hora
    version = tmp_path / "node" / "corepack" / "v1" / "pnpm" / "12.21.0"
    make_old_file(version, r"dist\pnpm.mjs")
    (version / ".corepack").write_text("{}")

    clean(developer.LOCATIONS, r"%LOCALAPPDATA%\node\corepack\v1")

    assert not (version / ".corepack").exists()


def test_outlook_attachments_survive(tmp_path: Path) -> None:
    cache = tmp_path / "Microsoft" / "Windows" / "INetCache"
    attachment = make_old_file(cache, r"Content.Outlook\A1B2\contract.docx")
    cached = make_old_file(cache, r"IE\page.htm")

    clean(system_caches.LOCATIONS, r"%LOCALAPPDATA%\Microsoft\Windows\INetCache")

    assert attachment.exists()
    assert not cached.exists()


def test_inkscape_autosaves_survive_the_internet_cache(tmp_path: Path) -> None:
    cache = tmp_path / "Microsoft" / "Windows" / "INetCache"
    autosave = make_old_file(cache, r"inkscape\drawing-autosave.svg")

    clean(system_caches.LOCATIONS, r"%LOCALAPPDATA%\Microsoft\Windows\INetCache")

    assert autosave.exists()


@pytest.fixture
def only_dart(monkeypatch: pytest.MonkeyPatch) -> None:
    dart = tuple(loc for loc in developer.LOCATIONS if loc.label_key == "category.dart_cache")
    monkeypatch.setattr(developer, "LOCATIONS", dart)
    monkeypatch.setattr(developer_caches, "clean_old_extensions", lambda _: Outcome(0, 0))
    monkeypatch.setattr(developer_caches, "estimate_old_extensions", lambda: 0)


@pytest.mark.usefixtures("only_dart")
def test_dart_cache_stays_with_global_tools(tmp_path: Path) -> None:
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
def test_dart_cache_goes_without_global_tools(tmp_path: Path) -> None:
    package = make_old_file(tmp_path / "Pub" / "Cache", r"hosted\pub.dev\dependency\lib.dart")

    developer_caches.clean_developer_caches(lambda _: None)

    assert not package.exists()


@pytest.mark.parametrize("name", ["word.automaticDestinations-ms", "app.customDestinations-ms"])
def test_jump_lists_are_never_touched(tmp_path: Path, name: str) -> None:
    recent = tmp_path / "Microsoft" / "Windows" / "Recent"
    jump_list = make_old_file(recent, rf"AutomaticDestinations\{name}")
    shortcut = make_old_file(recent, "report.lnk")

    clean_locations(recent_history.LOCATIONS, lambda _: None)

    assert jump_list.exists()
    assert not shortcut.exists()


_APP_CACHES = {
    "category.app_jellyfin": r"ProgramData\Jellyfin\Server\cache\images\a.jpg",
    "category.app_emby": r"Roaming\Emby-Server\programdata\cache\images\a.jpg",
    "category.app_calibre": r"calibre-cache\ev2\f\book\a.html",
    "category.app_bridge": r"Roaming\Adobe\Bridge 2026\Logs\a.log",
    "category.app_substance_painter": r"Adobe\Adobe Substance 3D Painter\log.txt",
    "category.app_itunes_artwork": r"Profile\Music\iTunes\Album Artwork\Cache\01\a.itc2",
    "category.app_kdenlive": r"kdenlive\cache\1700\videothumbs\a.jpg",
    "category.app_stream_deck": r"Roaming\Elgato\StreamDeck\logs\StreamDeck0.log",
    "category.app_sharex": r"Profile\Documents\ShareX\Logs\ShareX-Log-2026-01.txt",
    "category.app_powertoys": r"Microsoft\PowerToys\FancyZones\Logs\v0.90\log.log",
    "category.app_icue": r"ProgramData\Corsair\CUE\Service logs\Service_Trace1.log",
    "category.app_steelseries": r"ProgramData\SteelSeries\SteelSeries Engine 3\Logs\a.log",
    "category.app_nextcloud": r"Roaming\Nextcloud\logs\20260101_1200_nextcloud.log.0.gz",
    "category.app_libreoffice": r"Roaming\LibreOffice\4\crash\a.dmp",
    "category.app_sumatra": r"SumatraPDF\sumatrapdfcache\a.png",
    "category.app_virtualbox": r"Profile\VirtualBox VMs\Linux\Logs\VBox.log.1",
    "category.app_google_earth": r"Profile\AppData\LocalLow\Google\GoogleEarth\Cache\db\a.ldb",
    "category.app_office": r"Microsoft\Office\16.0\Wef\webview2\id\2\EBWebView\Default\Cache\a",
    "category.app_clipchamp": r"Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState\EBWebView"
    r"\Default\Cache\a",
    "category.app_outlook": r"Microsoft\Olk\EBWebView\Default\Cache\a",
    "category.asus_logs": r"ProgramData\ASUS\ARMOURY CRATE Diagnosis\Service\Service.log.1",
    "category.expo_cache": r"Profile\.expo\expo-go\body.bin",
    "category.gradle_jdk_archives": r"Profile\.gradle\jdks\jdk-17.zip",
    "category.thumbnail_cache": r"Microsoft\Windows\Explorer\thumbcache_256.db",
    "category.razer_logs": r"ProgramData\Razer\Synapse3\Log\Synapse3.log",
    "category.app_dropbox": r"Profile\Dropbox\.dropbox.cache\old\a.tmp",
    "category.app_qbittorrent": r"qBittorrent\cache\a",
    "category.app_itunes": r"Roaming\Apple Computer\iTunes\iPhone Software Updates\iPhone.ipsw",
    "category.app_gimp": r"GIMP\3.0\gegl-swap-123-1.dat",
    "category.app_cemu": r"Roaming\Cemu\shaderCache\precompiled\a.bin",
    "category.rubygems_cache": r"Profile\.gem\ruby\3.4.0\cache\rake.gem",
    "category.bazel_cache": r"Profile\_bazel_me\cache\repos\v1\content_addressable\sha256\a\file",
    "category.ccache": r"ccache\0\a",
    "category.app_fivem": r"FiveM\FiveM.app\data\server-cache\cache_a",
    "category.app_hoyoplay": r"Roaming\Cognosphere\HYP\1_0\fedata\Cache\a",
    "category.app_wargaming": r"ProgramData\Wargaming.net\GameCenter\cache\a",
    "category.app_filmora": r"Profile\Documents\Wondershare\Wondershare Filmora\Render\a.mp4",
    "category.app_vegas": r"VEGAS Pro\22.0\vegas.log",
    "category.selenium_cache": r"Profile\.cache\selenium\chromedriver\win64\1\driver",
    "category.webdriver_manager_cache": r"Profile\.wdm\drivers\chromedriver\driver",
    "category.app_tlauncher": r"Roaming\.tlauncher\cache\https_piston\a.json",
    "category.app_duckstation": r"DuckStation\cache\gamelist.cache",
    "category.app_ppsspp": r"Profile\Documents\PPSSPP\PSP\SYSTEM\CACHE\ID.vkshadercache",
    "category.app_ryujinx": r"Roaming\Ryujinx\games\0100\cache\cpu\0\a.cache",
    "category.app_inkscape": r"Roaming\inkscape\extension-errors.log",
    "category.app_freecad": r"Roaming\FreeCAD\v1-1\FreeCAD.log",
    "category.app_unity_hub": r"Roaming\UnityHub\logs\info-log.json",
    "category.app_cinema4d": r"Roaming\Maxon\Cinema 4D 2026\_BugReports\crash.dmp",
    "category.app_shotcut": r"Meltytech\Shotcut\thumbnails\a.png",
    "category.app_fl_studio": r"Profile\Documents\Image-Line\FL Studio\Support\Logs\Crash\a.txt",
    "category.app_modrinth": r"Roaming\ModrinthApp\profiles\p\logs\latest.log",
    "category.app_curseforge": r"Profile\curseforge\minecraft\Instances\p\logs\latest.log",
    "category.app_lunar_client": r"Profile\.lunarclient\offline\1.21\logs\latest.log",
    "category.app_geforce_now": r"NVIDIA Corporation\GeForceNOW\geronimo.log.bak",
    "category.app_bluestacks": r"ProgramData\BlueStacks_nxt\Logs\Player.log",
    "category.nvidia_shader_cache": r"Profile\AppData\LocalLow\NVIDIA\DXCache\a.nvph",
}
_USER_DATA_BESIDE_THE_CACHES = (
    r"ProgramData\Jellyfin\Server\data\jellyfin.db",
    r"ProgramData\Jellyfin\Server\cache\.jellyfin-cache",
    r"Roaming\Emby-Server\programdata\data\library.db",
    r"calibre-cache\srv-last-read.sqlite",
    r"calibre-cache\editor-cache.json",
    r"Roaming\Adobe\Bridge 2026\Cache\data\store",
    r"Adobe\Adobe Substance 3D Painter\settings.json",
    r"Profile\Music\iTunes\Album Artwork\Download\01\a.itc2",
    r"Profile\Music\iTunes\iTunes Library.itl",
    r"kdenlive\cache\1700\masks\a.mkv",
    r"kdenlive\cache\1700\sequences\a.mlt",
    r"kdenlive\cache\proxy\a.mkv",
    r"Roaming\Elgato\StreamDeck\ProfilesV2\a.json",
    r"Profile\Documents\ShareX\History.json",
    r"Profile\Documents\ShareX\Screenshots\2026-01\a.png",
    r"Microsoft\PowerToys\FancyZones\custom-layouts.json",
    r"Microsoft\PowerToys\NewPlus\Templates\Logs\template.log",
    r"ProgramData\SteelSeries\SteelSeries Engine 3\db\database.db",
    r"Roaming\Nextcloud\logs\20260101_1200_permanent_delete.log.0",
    r"Roaming\Nextcloud\nextcloud.cfg",
    r"Roaming\LibreOffice\4\user\backup\report.odt",
    r"Roaming\LibreOffice\4\user\uno_packages\cache\extension.oxt",
    r"SumatraPDF\SumatraPDF-settings.txt",
    r"Profile\.VirtualBox\VirtualBox.xml",
    r"Profile\VirtualBox VMs\Linux\Linux.vdi",
    r"Profile\AppData\LocalLow\Google\GoogleEarth\myplaces.kml",
    r"Profile\AppData\LocalLow\Google\GoogleEarth\Cache\pro_cookies.dat",
    r"Microsoft\Office\16.0\Wef\sideloaded\manifest.xml",
    r"Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState\EBWebView\Default\IndexedDB\project",
    r"Microsoft\Olk\Attachments\contract.docx",
    r"ProgramData\ASUS\ARMOURY CRATE Diagnosis\Service\settings.ini",
    r"Profile\.expo\state.json",
    r"Profile\.gradle\jdks\jdk-17\bin\java.exe",
    r"Microsoft\Windows\Explorer\iconcache_256.db",
    r"ProgramData\Razer\Synapse3\Accounts\profile.json",
    r"Profile\Dropbox\report.docx",
    r"qBittorrent\BT_backup\a.fastresume",
    r"Roaming\Apple Computer\MobileSync\Backup\id\Manifest.db",
    r"Roaming\Apple Computer\iTunes\iTunesPrefs.xml",
    r"GIMP\3.0\session.xml",
    r"Roaming\Cemu\shaderCache\transferable\a_shaders.bin",
    r"Profile\.gem\ruby\3.4.0\gems\rake\rake.rb",
    r"Profile\_bazel_me\cache\repos\v1\contents\a\file",
    r"ccache\ccache.conf",
    r"FiveM\FiveM.app\data\server-cache\game\dlc.rpf",
    r"FiveM\FiveM.app\data\nui-storage\Default\Local Storage\a.ldb",
    r"FiveM\FiveM.app\data\game-storage\common.rpf",
    r"Roaming\Cognosphere\HYP\1_0\fedata\settings.json",
    r"ProgramData\Wargaming.net\GameCenter\preferences.xml",
    r"Profile\Documents\Wondershare\Wondershare Filmora\Projects\film.wfp",
    r"VEGAS Pro\22.0\recovery.veg.bak",
    r"Profile\.cache\selenium\se-config.toml",
    r"Roaming\.tlauncher\tlauncher-2.0.properties",
    r"Roaming\.tlauncher\starter\launcher.jar",
    r"DuckStation\cache\achievements.db",
    r"DuckStation\memcards\a.mcd",
    r"Profile\Documents\PPSSPP\PSP\SAVEDATA\ID\a.bin",
    r"Roaming\Ryujinx\games\0100\cache\shader\guest.toc",
    r"Roaming\Ryujinx\bis\user\save\1\a",
    r"Roaming\inkscape\preferences.xml",
    r"Roaming\FreeCAD\v1-1\user.cfg",
    r"Roaming\FreeCAD\v1-1\Macro\notes.log",
    r"Roaming\Maxon\Cinema 4D 2026\_BugReports\scene_recovery.c4d",
    r"Meltytech\Shotcut\proxies\a.mp4",
    r"Profile\Documents\Image-Line\FL Studio\Projects\a.flp",
    r"Roaming\ModrinthApp\profiles\p\saves\world\level.dat",
    r"Profile\curseforge\minecraft\Instances\p\saves\world\level.dat",
    r"Profile\.lunarclient\settings\game\options.json",
    r"NVIDIA Corporation\GeForceNOW\sharedstorage.json",
    r"ProgramData\BlueStacks_nxt\Engine\Pie64\Data.vhdx",
)


def test_new_caches_go_and_user_data_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Profile"))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "ProgramData"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setattr(cleaner, "is_admin", lambda: True)
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    caches = [make_old_file(tmp_path, name) for name in _APP_CACHES.values()]
    kept = [make_old_file(tmp_path, name) for name in _USER_DATA_BESIDE_THE_CACHES]
    locations = [
        location
        for module in (apps, system_caches, developer)
        for location in module.LOCATIONS
        if location.label_key in _APP_CACHES
    ]
    # Só se corre o que aponta para a pasta do teste: o resto apagaria no PC a sério
    assert all(
        location.path.startswith(("%LOCALAPPDATA%", "%APPDATA%", "%USERPROFILE%", "%PROGRAMDATA%"))
        for location in locations
    )

    clean_locations(locations, lambda _: None)

    assert [path for path in caches if path.exists()] == []
    assert [path for path in kept if not path.exists()] == []


def test_clipchamp_graphics_caches_go_and_projects_stay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    root = r"Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState\EBWebView"
    caches = [
        make_old_file(tmp_path, rf"{root}\{folder}\a")
        for folder in ("GrShaderCache", "ShaderCache", "GPUPersistentCache", "component_crx_cache")
    ]
    kept = [
        make_old_file(tmp_path, rf"{root}\Default\{folder}\a")
        for folder in ("IndexedDB", "File System", "Local Storage", "Network")
    ]
    locations = [item for item in apps.LOCATIONS if item.label_key == "category.app_clipchamp"]

    clean_locations(locations, lambda _: None)

    assert not any(path.exists() for path in caches)
    assert all(path.exists() for path in kept)
