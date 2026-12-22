import os
import time
from dataclasses import replace
from pathlib import Path

import pytest

from caduceus.analysis import ignored as ignored_store
from caduceus.analysis.findings import Analysis, Finding, Status, with_ignored
from caduceus.analysis.stability import stability_analysis
from caduceus.controllers import tables
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import Menu, MenuItem
from caduceus.controllers.menus import ANALYSIS_MENU, CLEANUP_MENU
from caduceus.controllers.navigation import Navigation, complete, press
from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.disk_usage import DiskUsage
from caduceus.maintenance.free_space.cleaner import (
    Location,
    clean_locations,
    preview_locations,
)


def write(path: Path, size: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


@pytest.fixture
def measured(tmp_path: Path) -> DiskUsage:
    write(tmp_path / "games" / "deep" / "level.pak", 500)
    write(tmp_path / "games" / "save.dat", 20)
    write(tmp_path / "docs" / "cv.pdf", 100)
    write(tmp_path / "loose.iso", 300)
    usage = DiskUsage()
    usage.scan([tmp_path])(lambda _: None)
    return usage


def test_a_folder_counts_everything_inside_it(measured: DiskUsage, tmp_path: Path) -> None:
    assert measured.size_of(tmp_path / "games") == 520
    assert measured.size_of(tmp_path) == 920


def test_entries_are_listed_biggest_first(measured: DiskUsage, tmp_path: Path) -> None:
    listed = [(e.path.name, e.size_bytes, e.is_folder) for e in measured.children(tmp_path)]

    assert listed == [("games", 520, True), ("loose.iso", 300, False), ("docs", 100, True)]


def test_enter_on_a_folder_goes_into_it(measured: DiskUsage, tmp_path: Path) -> None:
    menu = tables.drives_usage_menu(measured, lambda: [str(tmp_path)])()

    drive = press(Navigation(menus=(menu,)), Key.ENTER)
    games = press(drive, Key.ENTER)

    assert games.menu.title == str(tmp_path / "games")
    assert [item.label for item in games.menu.items] == ["deep", "save.dat"]


def test_file_can_only_be_shown(measured: DiskUsage, tmp_path: Path) -> None:
    menu = tables.drives_usage_menu(measured, lambda: [str(tmp_path)])()

    drive = press(Navigation(menus=(menu,)), Key.ENTER)
    file = next(item for item in drive.menu.items if item.label == "loose.iso")

    assert file.action is not None
    assert file.read_only and file.instant


def test_list_opens_after_measurement() -> None:
    opened = Menu("result", (MenuItem("row"),))
    scan = MenuItem("scan", action=lambda _: Outcome(0, 0), opens=lambda: opened)

    finished = complete(Navigation(menus=(Menu("m", (scan,)),)), Outcome(0, 0))

    assert finished.menu is opened
    assert finished.outcome is None


def test_preview_matches_what_is_deleted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CADUCEUS_TEST_CACHE", str(tmp_path))
    old = time.time() - 5 * 86400
    for name, size in (("big.bin", 900), ("small.bin", 10), ("kept.bin", 50)):
        os.utime(write(tmp_path / name, size), (old, old))
    write(tmp_path / "too-recent.bin", 70)
    locations = [Location("%CADUCEUS_TEST_CACHE%", "category.user_temp", keep=("kept.bin",))]

    previewed = preview_locations(locations)

    assert previewed == [(tmp_path / "big.bin", 900), (tmp_path / "small.bin", 10)]
    clean_locations(locations, lambda _: None)
    assert sorted(os.listdir(tmp_path)) == ["kept.bin", "too-recent.bin"]


def test_v_previews_without_cleaning() -> None:
    preview = Menu("preview", (MenuItem("row"),))
    item = MenuItem("clean", action=lambda _: Outcome(0, 0), preview=lambda: preview)

    opened = press(Navigation(menus=(Menu("m", (item,)),)), Key.LETTER_V)

    assert opened.menu is preview
    assert opened.running is None


def test_v_does_nothing_on_blocked_option() -> None:
    item = MenuItem("clean", risky=True, preview=lambda: Menu("p", (MenuItem("row"),)))
    navigation = Navigation(menus=(Menu("m", (item,)),))

    assert press(navigation, Key.LETTER_V) == navigation


@pytest.mark.parametrize(
    "key",
    [
        "cleanup.temp_and_caches",
        "cleanup.caches",
        "cleanup.developer_caches",
        "cleanup.recent_history",
    ],
)
def test_every_folder_cleanup_has_a_preview(key: str) -> None:
    item = next(i for i in CLEANUP_MENU.items if i.label_key == key)

    assert item.preview is not None


@pytest.mark.parametrize(("key", "letter"), [(Key.LETTER_C, "C"), (Key.LETTER_S, "S")])
def test_quick_analysis_has_fix_shortcuts(key: Key, letter: str) -> None:
    item = next(i for i in ANALYSIS_MENU.items if i.label_key == "analysis.quick")

    assert any(s.key is key and s.key_label == letter for s in item.shortcuts)


DEVICE = Finding("device", "error", Status.PROBLEM, {"name": "Mackie DFU"})
OTHER_DEVICE = Finding("device", "error", Status.PROBLEM, {"name": "Webcam"})


def test_ignored_warning_stops_counting() -> None:
    analysis = Analysis((DEVICE, Finding("memory", "ok", Status.OK)), ("fix.it",))

    shown = with_ignored(analysis, frozenset({DEVICE.warning_id}))

    assert shown.status is Status.OK
    assert shown.findings[0].status is Status.IGNORED
    assert shown.suggestion_keys == ()


def test_ignoring_keeps_other_warnings() -> None:
    shown = with_ignored(Analysis((DEVICE, OTHER_DEVICE)), frozenset({DEVICE.warning_id}))

    assert [f.status for f in shown.findings] == [Status.IGNORED, Status.PROBLEM]


def test_ignored_warning_returns_if_repeated() -> None:
    before = Finding("shutdowns", "n", Status.PROBLEM, {"last": "2026-12-15"})
    after = replace(before, values={"last": "2026-12-16"})

    shown = with_ignored(Analysis((after,)), frozenset({before.warning_id}))

    assert shown.status is Status.PROBLEM


def test_quick_summary_shows_next_warning() -> None:
    area = Analysis((DEVICE, OTHER_DEVICE))
    summary = Analysis((), areas=(("analysis.devices", area),))

    shown = with_ignored(summary, frozenset({DEVICE.warning_id}))

    assert shown.findings[0].values == {"name": "Webcam"}


def report_screen(ignored: frozenset[str] = frozenset()) -> Navigation:
    item = MenuItem("analysis.devices", action=lambda _: Outcome(0, 0))
    return Navigation(
        menus=(Menu("m", (item,)),),
        outcome=Outcome(0, 0, analysis=Analysis((DEVICE,))),
        ignored=ignored,
    )


def test_x_on_a_report_lists_its_warnings() -> None:
    opened = press(report_screen(), Key.LETTER_X)

    assert opened.outcome is None
    assert [item.label_key for item in opened.menu.items] == [DEVICE.warning_id]


def test_enter_toggles_ignoring_a_warning() -> None:
    ignored = press(press(report_screen(), Key.LETTER_X), Key.ENTER)

    assert ignored.ignored == {DEVICE.warning_id}
    assert ignored.menu.items[0].cells == ("warning.ignored",)
    assert not press(ignored, Key.ENTER).ignored


def test_backspace_returns_to_the_report() -> None:
    before = report_screen()

    back = press(press(before, Key.LETTER_X), Key.BACK)

    assert back.outcome == before.outcome
    assert back.menu is before.menu
    assert back.report is None


def test_report_without_warnings_ignores_none() -> None:
    clean = replace(report_screen(), outcome=Outcome(0, 0, analysis=Analysis(())))

    assert press(clean, Key.LETTER_X) == clean


def test_the_ignored_warnings_are_remembered() -> None:
    assert ignored_store.save_ignored(frozenset({DEVICE.warning_id}))

    assert ignored_store.load_ignored() == {DEVICE.warning_id}


@pytest.mark.parametrize(
    ("record", "cause"),
    [
        ({"Bugcheck": 0, "Button": False, "Source": ""}, "power"),
        ({"Bugcheck": 0, "Button": True, "Source": ""}, "button"),
        ({"Bugcheck": 0, "Button": False, "Source": "nvlddmkm"}, "hardware"),
        ({"Bugcheck": 278, "Button": False, "Source": "nvlddmkm"}, "bugcheck"),
    ],
)
def test_each_shutdown_is_listed_with_cause(record: dict[str, object], cause: str) -> None:
    shutdown = {"Kind": "shutdown", "Back": "2026-12-15 09:24", "Alive": "2026-12-15 09:18"}
    records = [{"Kind": "shutdowns", "Count": 1, "Last": "2026-12-15"}, {**shutdown, **record}]

    findings = stability_analysis(records).findings

    listed = next(f for f in findings if f.label_key == "analysis.stability.shutdown")
    assert listed.child
    assert listed.result_key == f"analysis.stability.shutdown.{cause}"


def test_preview_rows_have_a_cell_per_column(tmp_path: Path) -> None:
    menu = tables.preview_menu(lambda: [(tmp_path / "cache", 10)])()

    assert [len(item.cells) for item in menu.items] == [len(menu.columns)]
