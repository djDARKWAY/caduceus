from pathlib import Path

import pytest

from caduceus.maintenance.free_space import cleaner
from caduceus.maintenance.free_space import leftover_folders as leftovers


@pytest.fixture
def program_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("Razer", "Rockstar Games", "Unknown Vendor"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "file.bin").write_bytes(b"data")
    monkeypatch.setattr(leftovers, "_locations_to_search", lambda: [tmp_path])
    monkeypatch.setattr(cleaner, "is_admin", lambda: True)
    return tmp_path


def installed(
    monkeypatch: pytest.MonkeyPatch,
    names: tuple[str, ...] = (),
    *,
    executables: tuple[str, ...] = (),
) -> None:
    signals = leftovers.Installed(names, executables)
    monkeypatch.setattr(leftovers, "installed_software", lambda: signals)


def found_names() -> set[str]:
    return {leftover.path.name for leftover in leftovers.find_leftover_folders()}


def test_only_known_vendors_without_anything_installed_are_listed(
    program_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed(monkeypatch, ("Grand Theft Auto V Rockstar Games",))
    assert found_names() == {"Razer"}

    helper = str(program_files / "Razer" / "helper.exe").casefold()
    installed(monkeypatch, executables=(helper,))
    assert found_names() == {"Rockstar Games"}


@pytest.mark.usefixtures("program_files")
def test_nothing_is_listed_when_windows_cannot_be_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(leftovers, "installed_software", lambda: None)

    assert found_names() == set()


def test_software_installed_after_the_scan_keeps_its_folder(
    program_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed(monkeypatch)
    listed = leftovers.find_leftover_folders()
    installed(monkeypatch, ("Razer Synapse Razer Inc.",))

    outcome = leftovers.delete_leftover_folders(listed)(lambda _: None)

    assert (program_files / "Razer" / "file.bin").exists()
    assert not (program_files / "Rockstar Games").exists()
    assert (program_files / "Unknown Vendor").exists()
    assert outcome.failures == (str(program_files / "Razer"),)
