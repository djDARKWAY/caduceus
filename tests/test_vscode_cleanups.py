import json
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from caduceus.controllers import tables
from caduceus.controllers.keys import Key
from caduceus.controllers.menus import CLEANUP_MENU
from caduceus.controllers.navigation import Navigation, press
from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.free_space import app_caches, vscode_workspaces
from caduceus.maintenance.free_space.cleaner import clean_locations
from caduceus.maintenance.free_space.vscode_extensions import clean_old_extensions
from caduceus.maintenance.free_space.vscode_workspaces import (
    delete_workspaces,
    find_deleted_workspaces,
)


def test_only_the_downloaded_installers_of_app_updates_are_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    updater = tmp_path / "some-app-updater"
    (updater / "pending").mkdir(parents=True)
    garbage = [updater / "installer.exe", updater / "package.7z", updater / "pending" / "v2.exe"]
    garbage.append(tmp_path / "SquirrelTemp" / "leftover.nupkg")
    garbage[-1].parent.mkdir()
    kept = [updater / "updater.exe", updater / "config.json", tmp_path / "other" / "installer.exe"]
    kept[-1].parent.mkdir()
    old = time.time() - 3 * 86400
    for path in (*garbage, *kept):
        path.write_text("x")
        os.utime(path, (old, old))

    clean_locations(app_caches.UPDATE_LEFTOVERS, lambda _: None)

    assert not any(path.exists() for path in garbage)
    assert all(path.exists() for path in kept)


@pytest.fixture
def extensions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    folder = tmp_path / ".vscode" / "extensions"
    for name in ("tool-1.0.0", "tool-2.0.0"):
        (folder / name).mkdir(parents=True)
        (folder / name / "tool.exe").write_text("x" * 100)
    installed = [{"relativeLocation": "tool-2.0.0"}]
    (folder / "extensions.json").write_text(json.dumps(installed))
    (folder / ".obsolete").write_text(json.dumps({"tool-1.0.0": True}))
    return folder


def clean_extensions() -> Outcome:
    return clean_old_extensions(lambda _: None)


def test_the_version_vscode_marked_as_obsolete_is_deleted(extensions: Path) -> None:
    outcome = clean_extensions()

    assert (outcome.items, outcome.bytes_freed) == (1, 100)
    assert not (extensions / "tool-1.0.0").exists()
    assert (extensions / "tool-2.0.0").exists()


def test_a_version_that_vscode_did_not_mark_is_kept(extensions: Path) -> None:
    (extensions / ".obsolete").write_text("{}")

    clean_extensions()

    assert (extensions / "tool-1.0.0").exists()


def test_a_marked_version_that_another_profile_still_uses_is_kept(extensions: Path) -> None:
    profile = extensions.parents[1] / "Roaming" / "Code" / "User" / "profiles" / "work"
    profile.mkdir(parents=True)
    (profile / "extensions.json").write_text(json.dumps([{"relativeLocation": "tool-1.0.0"}]))

    clean_extensions()

    assert (extensions / "tool-1.0.0").exists()


@pytest.mark.parametrize("manifest", [".obsolete", "extensions.json"])
def test_nothing_is_deleted_when_vscode_files_cannot_be_read(
    extensions: Path, manifest: str
) -> None:
    (extensions / manifest).write_text("{ broken")

    clean_extensions()

    assert (extensions / "tool-1.0.0").exists()


@pytest.mark.parametrize("name", ["..", "../extensions"])
def test_a_marked_name_that_points_outside_the_extensions_folder_is_ignored(
    extensions: Path, name: str
) -> None:
    (extensions / ".obsolete").write_text(json.dumps({name: True}))

    clean_extensions()

    assert (extensions / "tool-2.0.0").exists()


def test_a_version_with_a_running_executable_is_left_whole(
    extensions: Path, start_program: Callable[[Path], subprocess.Popen[bytes]]
) -> None:
    start_program(extensions / "tool-1.0.0" / "tool.exe")
    (extensions / "tool-1.0.0" / "readme.md").write_text("docs")

    outcome = clean_extensions()

    assert outcome.failures
    assert sorted(os.listdir(extensions / "tool-1.0.0")) == ["readme.md", "tool.exe"]


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(vscode_workspaces, "fixed_drives", lambda: [f"{tmp_path.drive}\\"])
    root = tmp_path / "Code" / "User" / "workspaceStorage"
    root.mkdir(parents=True)
    return root


def add_workspace(storage: Path, name: str, uri: str) -> Path:
    folder = storage / name
    folder.mkdir()
    (folder / "workspace.json").write_text(json.dumps({"folder": uri}))
    return folder


def test_only_the_workspace_of_a_folder_that_no_longer_exists_is_listed(
    storage: Path, tmp_path: Path
) -> None:
    (tmp_path / "alive").mkdir()
    add_workspace(storage, "a", (tmp_path / "alive").as_uri())
    add_workspace(storage, "b", (tmp_path / "gone project").as_uri())

    assert [w.project for w in find_deleted_workspaces()] == [tmp_path / "gone project"]


@pytest.mark.parametrize(
    "uri",
    ["vscode-remote://ssh-remote+server/home/app", "file://server/share/app", "untitled:one", ""],
)
def test_remote_network_and_unknown_workspaces_are_not_listed(storage: Path, uri: str) -> None:
    add_workspace(storage, "a", uri)

    assert find_deleted_workspaces() == []


def test_a_workspace_on_a_drive_that_is_not_connected_is_not_listed(
    storage: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_workspace(storage, "a", (tmp_path / "gone").as_uri())
    monkeypatch.setattr(vscode_workspaces, "fixed_drives", lambda: [])

    assert find_deleted_workspaces() == []


def test_only_the_chosen_workspaces_are_deleted(storage: Path, tmp_path: Path) -> None:
    first = add_workspace(storage, "a", (tmp_path / "one").as_uri())
    second = add_workspace(storage, "b", (tmp_path / "two").as_uri())
    chosen = [w for w in find_deleted_workspaces() if w.storage == first]

    outcome = delete_workspaces(chosen)(lambda _: None)

    assert outcome.items == 1
    assert not first.exists()
    assert second.exists()


def test_a_workspace_whose_folder_came_back_is_kept(storage: Path, tmp_path: Path) -> None:
    folder = add_workspace(storage, "a", (tmp_path / "one").as_uri())
    listed = find_deleted_workspaces()
    (tmp_path / "one").mkdir()

    outcome = delete_workspaces(listed)(lambda _: None)

    assert [row.label_key for row in outcome.rows] == ["category.vscode_workspace.changed"]
    assert folder.exists()


def test_a_workspace_that_vscode_has_open_is_kept(storage: Path, tmp_path: Path) -> None:
    folder = add_workspace(storage, "a", (tmp_path / "one").as_uri())
    (folder / "state.vscdb").write_text("x")
    listed = find_deleted_workspaces()

    with (folder / "state.vscdb").open():
        outcome = delete_workspaces(listed)(lambda _: None)

    assert [row.label_key for row in outcome.rows] == ["category.vscode_workspace.in_use"]
    assert folder.exists()


def test_deleting_workspaces_asks_for_confirmation(storage: Path, tmp_path: Path) -> None:
    add_workspace(storage, "a", (tmp_path / "one").as_uri())
    navigation = Navigation(menus=(tables.vscode_workspaces_menu(),))

    asked = press(press(navigation, Key.SPACE), Key.ENTER)

    assert asked.confirming
    assert asked.running is None


def test_workspaces_are_never_part_of_the_fast_or_the_full_cleanup() -> None:
    item = next(i for i in CLEANUP_MENU.items if i.label_key == "cleanup.vscode_workspaces")

    assert item.action is None
