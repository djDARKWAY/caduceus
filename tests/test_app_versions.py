import os
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import app_versions, cleaner


def make_file(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"data")
    return path


def make_squirrel_app(local: Path, *versions: str) -> Path:
    app = local / "ExampleApp"
    for name in ("Update.exe", r"packages\RELEASES", "Example.exe"):
        make_file(app / name)
    for version in versions:
        make_file(app / f"app-{version}" / "Example.exe")
    return app


@pytest.fixture(autouse=True)
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "ProgramData"))
    monkeypatch.setattr(cleaner, "is_admin", lambda: True)
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    return tmp_path


def clean() -> None:
    cleaner.clean_locations(app_versions.old_version_locations(), lambda _: None)


def remaining(folder: Path) -> set[str]:
    return {entry.name for entry in folder.iterdir() if entry.is_dir()}


def test_only_the_versions_older_than_the_newest_are_removed(folders: Path) -> None:
    app = make_squirrel_app(folders / "Local", "1.0.9", "1.0.10", "1.0.2")

    clean()

    assert remaining(app) == {"app-1.0.10", "packages"}
    assert (app / "Example.exe").exists()


def test_old_versions_stay_while_the_app_is_running(
    folders: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = make_squirrel_app(folders / "Local", "1.0.0", "2.0.0")
    monkeypatch.setattr(cleaner, "running_process_names", lambda: {"example"})

    clean()

    assert (app / "app-1.0.0" / "Example.exe").exists()


@pytest.mark.parametrize("missing", [r"packages\RELEASES", r"app-2.0.0\Example.exe"])
def test_nothing_is_listed_without_the_updater_or_with_an_unfinished_update(
    folders: Path, missing: str
) -> None:
    app = make_squirrel_app(folders / "Local", "1.0.0", "2.0.0")
    (app / missing).unlink()

    assert app_versions.old_version_locations() == ()


def test_ubisoft_keeps_the_installed_and_the_pending_update(folders: Path) -> None:
    patches = folders / "ProgramData" / "Ubisoft" / "Ubisoft Game Launcher" / "patch"
    for name in ("9999", "13416", "13423", "13459"):
        make_file(patches / name / "upc.exe")
    make_file(patches / "patch.txt")

    clean()

    assert remaining(patches) == {"13423", "13459"}
    assert (patches / "patch.txt").exists()


def test_a_folder_with_a_running_program_is_left_whole(
    folders: Path, start_program: Callable[[Path], subprocess.Popen[bytes]]
) -> None:
    tool = folders / "tool"
    data = make_file(tool / "data.pak")
    program = tool / "tool.exe"
    process = start_program(program)
    os.chmod(program, stat.S_IREAD)  # o DotSlash deixa os ficheiros só de leitura

    assert cleaner.delete_whole_folder(tool) is None
    assert program.exists() and data.exists()

    process.kill()
    process.wait()
    assert cleaner.delete_whole_folder(tool) is not None
    assert not tool.exists()
