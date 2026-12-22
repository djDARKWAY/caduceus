from pathlib import Path

import pytest

from caduceus.maintenance.free_space import android_folders


@pytest.fixture
def emulators(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "avd"
    monkeypatch.setenv("ANDROID_AVD_HOME", str(home))
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path / "sdk"))
    for name in ("old", "kept"):
        folder = home / f"{name}.avd"
        folder.mkdir(parents=True)
        (folder / "userdata.img").write_bytes(b"data")
        (home / f"{name}.ini").write_text(f"path={folder}\n", encoding="utf-8")
    return home


def test_only_the_chosen_emulator_and_its_definition_are_deleted(emulators: Path) -> None:
    found = {folder.name: folder for folder in android_folders.find_android_folders()}

    outcome = android_folders.delete_android_folders([found["old"]])(lambda _: None)

    assert (outcome.items, outcome.bytes_freed, outcome.failures) == (1, 4, ())
    assert not (emulators / "old.avd").exists() and not (emulators / "old.ini").exists()
    assert (emulators / "kept.avd" / "userdata.img").exists()
    assert (emulators / "kept.ini").exists()


def test_emulator_in_use_is_kept_whole(emulators: Path) -> None:
    found = {folder.name: folder for folder in android_folders.find_android_folders()}

    with (emulators / "old.avd" / "userdata.img").open("rb"):
        outcome = android_folders.delete_android_folders([found["old"]])(lambda _: None)

    assert outcome.items == 0
    assert (emulators / "old.avd" / "userdata.img").exists()
    assert (emulators / "old.ini").exists()
