import io
import subprocess
from collections.abc import Sequence
from datetime import datetime

import pytest

from caduceus.analysis.findings import Status
from caduceus.controllers.menus import REPAIR_MENU
from caduceus.controllers.navigation import Navigation, is_blocked
from caduceus.maintenance.actions import Report, Step
from caduceus.maintenance.repair import network, windows_files
from caduceus.maintenance.repair.windows_files import files_finding
from caduceus.maintenance.system_tool import _report_percentages
from caduceus.settings import Settings

STARTED = datetime(2026, 12, 22, 10, 0, 0)


def scan_line(message: str, time: str = "10:05:00") -> str:
    return f"2026-12-22 {time}, Info                  CSI    00000a12 [SR] {message}\n"


VERIFIED = scan_line("Verify complete")
BROKEN = scan_line("Cannot repair member file [l:12]'example.dll' of Example")
REPAIRED = scan_line("Repairing corrupted file \\??\\C:\\Windows\\example.dll from store")


@pytest.mark.parametrize(
    ("lines", "succeeded", "result", "status"),
    [
        ([VERIFIED], True, "healthy", Status.OK),
        ([VERIFIED, REPAIRED], True, "repaired", Status.OK),
        ([VERIFIED, REPAIRED, BROKEN], True, "broken", Status.PROBLEM),
        # O Windows também escreve «Verify complete»: não chega para dar por boa uma falha
        ([VERIFIED], False, "failed", Status.PROBLEM),
        ([scan_line("Repairing 0 components"), VERIFIED], True, "healthy", Status.OK),
        ([], True, "unknown", Status.UNCHECKED),
    ],
)
def test_the_result_of_sfc_comes_from_its_log(
    lines: list[str], succeeded: bool, result: str, status: Status
) -> None:
    finding = files_finding(lines, STARTED, succeeded)

    assert (finding.result_key, finding.status) == (f"repair.files.{result}", status)


def test_damage_logged_before_this_check_does_not_count() -> None:
    old = scan_line("Cannot repair member file [l:12]'example.dll'", "09:59:59")

    assert files_finding([old, VERIFIED], STARTED, True).status is Status.OK


def test_the_percentage_sfc_writes_in_utf_16_is_read() -> None:
    steps: list[Step] = []

    _report_percentages(
        io.BytesIO("Verification 42% complete.".encode("utf-16-le")), steps.append, "s", {}
    )

    assert [(step.done, step.total) for step in steps] == [(42, 100)]


def test_without_administrator_no_repair_that_needs_it_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse_to_launch(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("nenhum processo devia ter sido lançado")

    monkeypatch.setattr(subprocess, "Popen", refuse_to_launch)
    monkeypatch.setattr(windows_files, "is_admin", lambda: False)
    monkeypatch.setattr(network, "is_admin", lambda: False)

    assert windows_files.repair_windows(lambda _: None).admin_required
    assert network.reset_network(lambda _: None).admin_required


def test_a_network_reset_that_partly_fails_says_which_part(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_tool(_executable: str, arguments: Sequence[str], _report: Report, _step: str) -> bool:
        return arguments[0] == "winsock"

    monkeypatch.setattr(network, "is_admin", lambda: True)
    monkeypatch.setattr(network, "run_system_tool", fake_tool)

    analysis = network.reset_network(lambda _: None).analysis

    assert analysis is not None
    assert [(f.label_key, f.status) for f in analysis.findings] == [
        ("repair.winsock", Status.OK),
        ("repair.tcp_ip", Status.ATTENTION),
    ]


def test_safe_mode_blocks_only_the_network_reset_and_every_long_repair_asks_first() -> None:
    items = {item.label_key: item for item in REPAIR_MENU.items}
    safe = Navigation(settings=Settings(safe_mode=True), administrator=True)

    assert [key for key, item in items.items() if is_blocked(safe, item)] == ["repair.network"]
    assert items["repair.network"].confirm_key and items["repair.windows"].confirm_key
