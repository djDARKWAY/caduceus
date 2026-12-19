import subprocess
import sys
from pathlib import Path

import pytest
from rich.console import Console

from caduceus import __main__ as bootstrap
from caduceus.controllers import app
from caduceus.ui import window


def test_direct_python_launch_prepares_the_project_before_opening_the_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["caduceus"])
    calls: list[list[str]] = []

    def prepare(arguments: list[str], *, check: bool) -> subprocess.CompletedProcess[str]:
        assert not check
        calls.append(arguments)
        return subprocess.CompletedProcess(arguments, 7)

    monkeypatch.setattr(subprocess, "run", prepare)
    assert bootstrap.main() == 7
    assert len(calls) == 1
    assert calls[0][-2:] == ["-File", str(Path(__file__).resolve().parents[1] / "start.ps1")]


def test_prepared_launch_opens_the_menu_without_syncing_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["caduceus", "--prepared"])
    calls: list[str] = []

    def unexpected_sync(*_args: object, **_kwargs: object) -> None:
        pytest.fail("O ambiente já foi preparado.")

    monkeypatch.setattr(subprocess, "run", unexpected_sync)
    monkeypatch.setattr(window, "fix_console_size", lambda: None)
    monkeypatch.setattr(Console, "clear", lambda _self: None)
    monkeypatch.setattr(app, "run", lambda _console, _texts, _version: calls.append("menu"))

    assert bootstrap.main() == 0
    assert calls == ["menu"]


def test_prepared_launch_passes_the_available_release_to_the_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["caduceus", "--prepared"])
    monkeypatch.setenv("CADUCEUS_AVAILABLE_VERSION", "1.2.3")
    versions: list[str | None] = []
    monkeypatch.setattr(window, "fix_console_size", lambda: None)
    monkeypatch.setattr(Console, "clear", lambda _self: None)
    monkeypatch.setattr(app, "run", lambda _console, _texts, version: versions.append(version))

    assert bootstrap.main() == 0
    assert versions == ["1.2.3"]
