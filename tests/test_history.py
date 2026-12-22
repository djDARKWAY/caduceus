from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from caduceus.analysis import history
from caduceus.analysis.findings import Analysis, Finding, Status, needs_administrator
from caduceus.analysis.history import Change, Comparison, compare, load_last, save_last
from caduceus.config import DEFAULT_LANGUAGE
from caduceus.controllers import app
from caduceus.controllers.keys import Key
from caduceus.controllers.menus import (
    ANALYSIS_CHECKS_MENU,
    ANALYSIS_MENU,
    MAIN_MENU,
    MAINTENANCE_MENU,
    REPAIR_MENU,
)
from caduceus.controllers.navigation import Navigation, complete, press
from caduceus.maintenance import reports
from caduceus.maintenance.actions import Outcome
from caduceus.settings import Settings
from caduceus.ui.i18n import load_texts
from caduceus.ui.report import comparable_rows, html_report

TEXTS = load_texts(DEFAULT_LANGUAGE)
TAKEN = datetime(2026, 12, 22, 10, 30)
AREA = "analysis.disk"


def health(name: str, status: Status = Status.OK) -> Finding:
    result = "healthy" if status is Status.OK else "warning"
    return Finding("analysis.disk.health", f"analysis.disk.health.{result}", status, {"name": name})


def memory(percent: str, status: Status = Status.OK) -> Finding:
    values = {"used": "1", "total": "2", "percent": percent, "available": "1"}
    return Finding("analysis.memory.used", "analysis.memory.used.result", status, values)


def changes(before: Analysis, after: Analysis) -> list[tuple[str, str, str]]:
    found = compare(comparable_rows(TEXTS, AREA, before), comparable_rows(TEXTS, AREA, after))
    return [(change.check, change.before, change.after) for change in found]


def test_a_comparison_lists_what_is_different_what_is_new_and_what_is_gone() -> None:
    before = Analysis((health("Same"), health("Worse"), health("Gone")))
    after = Analysis((health("Same"), health("Worse", Status.ATTENTION), health("New")))

    assert changes(before, after) == [
        ("Health of Worse", "Healthy", "Warning"),
        ("Health of New", "", "Healthy"),
        ("Health of Gone", "Healthy", ""),
    ]


def test_a_value_that_varies_all_the_time_only_counts_when_its_state_changes() -> None:
    calm = Analysis((memory("40"),))

    assert changes(calm, Analysis((memory("45"),))) == []
    assert len(changes(calm, Analysis((memory("85", Status.ATTENTION),)))) == 1


def test_a_check_that_was_not_read_is_never_a_change() -> None:
    unread = Finding("analysis.disk.health.label", "analysis.unreadable", Status.UNCHECKED)
    wear = Finding(
        "analysis.disk.wear",
        "analysis.disk.wear.result",
        Status.OK,
        {"name": "SSD", "percent": "3"},
        needs_admin=True,
    )
    basic = Analysis((health("SSD"), needs_administrator("analysis.disk.smart")))

    assert changes(Analysis((health("SSD"),)), Analysis((unread,))) == []
    assert changes(basic, Analysis((health("SSD"), wear))) == []


def test_a_new_startup_program_is_a_change_even_though_the_report_only_counts_them() -> None:
    def startup(*names: str) -> Analysis:
        entries = tuple(
            Finding("analysis.startup.entry", "setting.on", values={"name": name}) for name in names
        )
        return Analysis((), tracked=entries)

    assert changes(startup("A"), startup("A", "B")) == [("Startup: B", "", "ON")]


def test_two_disks_of_the_same_model_are_not_mixed_up() -> None:
    twins = Analysis((health("SSD"), health("SSD")))

    assert changes(twins, twins) == []
    assert len(changes(twins, Analysis((health("SSD"),)))) == 1


def test_the_last_analysis_of_each_kind_is_kept_apart() -> None:
    rows = comparable_rows(TEXTS, AREA, Analysis((health("SSD"),)))
    save_last("analysis.disk", TAKEN, rows)
    save_last("analysis.quick", TAKEN, ())

    assert load_last("analysis.disk") == (TAKEN, rows)
    assert load_last("analysis.quick") == (TAKEN, ())
    assert load_last("analysis.full") is None


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"analysis.disk": 3}',
        '{"analysis.disk": {"date": "yesterday", "rows": []}}',
        '{"analysis.disk": {"date": "2026-12-22", "rows": [{"identity": 1}]}}',
    ],
)
def test_a_damaged_history_is_no_previous_analysis(content: str) -> None:
    history._path().write_text(content, encoding="utf-8")

    assert load_last("analysis.disk") is None


def finished(analysis: Analysis, *, auto_reports: bool = False) -> Navigation:
    navigation = Navigation(
        menus=(MAIN_MENU, ANALYSIS_MENU, ANALYSIS_CHECKS_MENU),
        selected=(0, 0, 0),
        settings=Settings(auto_reports=auto_reports),
    )
    return app._with_history(TEXTS, complete(navigation, Outcome(0, 0, analysis=analysis)))


def test_each_analysis_is_compared_with_the_one_before_it() -> None:
    first = finished(Analysis((health("SSD"),)))
    second = finished(Analysis((health("SSD", Status.ATTENTION),)))

    assert first.comparison is None
    assert second.comparison is not None and len(second.comparison.changes) == 1
    assert press(first, Key.LETTER_D) == first  # sem nada com que comparar, a tecla não faz nada


def test_the_changes_open_over_the_report_and_go_back_to_it() -> None:
    change = Change("Disk", "Check", "a", "b", Status.OK.value)
    report = replace(
        finished(Analysis((health("SSD"),))), comparison=Comparison(TAKEN, (change, change))
    )

    opened = press(report, Key.LETTER_D)

    assert opened.showing_changes
    assert press(press(opened, Key.DOWN), Key.DOWN).analysis_position == 1
    assert press(opened, Key.BACK) == report
    assert press(opened, Key.ENTER) == report


def saved_reports() -> list[Path]:
    return list(reports.reports_folder().glob("*.html"))


def test_a_report_is_only_saved_by_itself_when_the_setting_is_on() -> None:
    finished(Analysis((health("SSD"),)))
    assert saved_reports() == []

    finished(Analysis((health("SSD"),)), auto_reports=True)
    assert len(saved_reports()) == 1


def test_the_export_key_saves_the_report_and_keeps_it_on_the_screen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shown: list[Path] = []

    def fake_explorer(path: Path) -> object:
        shown.append(path)
        return lambda _report: Outcome(0, 0)

    monkeypatch.setattr(app, "show_in_explorer", fake_explorer)
    report = finished(Analysis((health("SSD"),)))

    exported = app._export(TEXTS, press(report, Key.LETTER_E))

    assert exported == report
    assert shown == saved_reports() and len(shown) == 1


def test_a_report_that_cannot_be_saved_warns_and_goes_back_to_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    monkeypatch.setattr(reports, "reports_folder", lambda: blocker / "reports")
    report = finished(Analysis((health("SSD"),)))

    warned = app._export(TEXTS, press(report, Key.LETTER_E))

    assert warned.notice == "notice.report_not_saved"
    assert press(warned, Key.BACK) == report


def test_a_repair_is_not_an_analysis_to_compare_or_export() -> None:
    navigation = Navigation(menus=(MAIN_MENU, MAINTENANCE_MENU, REPAIR_MENU), selected=(1, 4, 1))
    failed = Finding("repair.dns_cache", "repair.tool_failed", Status.ATTENTION)
    result = app._with_history(
        TEXTS, complete(navigation, Outcome(0, 0, analysis=Analysis((failed,))))
    )

    assert result.comparison is None and result.analyzed_at is None
    assert all(press(result, key) == result for key in (Key.LETTER_D, Key.LETTER_E, Key.LETTER_X))


def test_the_html_report_escapes_the_names_that_come_from_the_pc() -> None:
    analysis = Analysis((health("<script>alert(1)</script>"),))
    change = Change("Disk", "<b>x</b>", "", "ON", "")

    html = html_report(TEXTS, AREA, analysis, TAKEN, Comparison(TAKEN, (change,)))

    assert "<script>" not in html and "<b>x</b>" not in html
    assert "&lt;script&gt;" in html and "Healthy" in html
    assert "http" not in html  # não carrega nada de fora
