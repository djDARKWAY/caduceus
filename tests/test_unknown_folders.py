import os
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import unknown_folders


def make_file(folder: Path, name: str = "data.bin", *, age_days: int = 90) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"data")
    changed = time.time() - age_days * 86400
    os.utime(path, (changed, changed))


@pytest.fixture
def installed(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """O que o Windows diz estar instalado, sem perguntar ao PC que corre os testes."""

    def set_evidence(*names: str, paths: tuple[str, ...] = ()) -> None:
        words = frozenset(names)
        evidence = unknown_folders._Evidence(words, names, paths)
        monkeypatch.setattr(unknown_folders, "_evidence", lambda: evidence)

    set_evidence()
    return set_evidence


def found() -> dict[str, str | None]:
    return {item.path.name: item.holds for item in unknown_folders.find_unknown_folders()}


def test_only_old_folders_nothing_recognises_are_listed_with_what_they_hold(
    installed: Callable[..., None],
) -> None:
    local = Path(os.environ["LOCALAPPDATA"])
    for name in ("Installed", "com.vendor.thing", "Razer", "Microsoft", "Package Cache"):
        make_file(local / name)
    make_file(local / "tool", r"bin\tool.exe")
    make_file(local / "uvtools", r"tools\graph\pyvenv.cfg")
    make_file(local / "Recent", age_days=1)
    make_file(local / "Game", r"SaveGames\slot.bin")
    make_file(local / "Library", "music.db")
    make_file(local / "Plain")
    (local / "Empty").mkdir()
    installed("installed", "vendor", paths=(str(local / "tool" / "bin").casefold(),))

    assert found() == {"Game": "saves", "Library": "database", "Plain": None}


def test_nothing_is_listed_when_windows_cannot_be_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    make_file(Path(os.environ["LOCALAPPDATA"]) / "Gone")
    monkeypatch.setattr(unknown_folders, "_evidence", lambda: None)

    assert found() == {}


def test_only_folders_still_unrecognised_go_to_the_recycle_bin(
    installed: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    local = Path(os.environ["LOCALAPPDATA"])
    make_file(local / "Gone")
    make_file(local / "Reinstalled")
    listed = unknown_folders.find_unknown_folders()
    installed("reinstalled")
    moved: list[Path] = []

    def move(path: Path) -> bool:
        moved.append(path)
        return True

    monkeypatch.setattr(unknown_folders, "move_to_recycle_bin", move)

    outcome = unknown_folders.recycle_unknown_folders(listed)(lambda _: None)

    assert moved == [local / "Gone"]
    assert (outcome.items, outcome.bytes_freed) == (1, 0)
    assert outcome.failures == (str(local / "Reinstalled"),)
