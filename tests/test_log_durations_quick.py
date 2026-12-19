import os
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from caduceus.analysis import quick, security
from caduceus.analysis.findings import (
    Analysis,
    Finding,
    Status,
    area_summary,
    needs_administrator,
)
from caduceus.controllers.menus import ANALYSIS_MENU, SETTINGS_MENU
from caduceus.maintenance import log
from caduceus.maintenance.actions import Action, Outcome, Report
from caduceus.maintenance.free_space import durations
from caduceus.maintenance.free_space.cleaner import Location, clean_locations
from caduceus.maintenance.free_space.run_all import run_all


def read_log() -> str:
    return "".join(file.read_text(encoding="utf-8") for file in log.logs_folder().glob("*.log"))


def test_every_deleted_path_is_written_to_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "cache"
    folder.mkdir()
    (folder / "old.bin").write_text("x")
    old = time.time() - 5 * 86400
    os.utime(folder / "old.bin", (old, old))
    (folder / "recent.bin").write_text("x")
    monkeypatch.setenv("CADUCEUS_TEST_CACHE", str(folder))

    clean_locations([Location("%CADUCEUS_TEST_CACHE%", "category.user_temp")], lambda _: None)

    written = read_log()
    assert f"deleted  {folder / 'old.bin'}" in written
    assert "recent.bin" not in written


def test_an_action_is_logged_with_its_result_and_what_failed() -> None:
    def action(_report: Report) -> Outcome:
        return Outcome(3, 2 * 1024 * 1024, failures=(r"C:\locked",))

    log.logged("Clean app caches", action)(lambda _: None)

    written = read_log()
    assert "Clean app caches" in written
    assert r"failed  C:\locked" in written
    assert "done: 3 items, 2.0 MB freed" in written


def test_an_action_that_crashes_is_logged_as_interrupted() -> None:
    def action(_report: Report) -> Outcome:
        raise RuntimeError

    with pytest.raises(RuntimeError):
        log.logged("Clean app caches", action)(lambda _: None)

    assert "interrupted by an error" in read_log()


def test_a_log_that_cannot_be_written_does_not_stop_the_action(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    monkeypatch.setattr(log, "logs_folder", lambda: blocker / "logs")

    outcome = log.logged("Anything", lambda _report: Outcome(1, 1))(lambda _: None)

    assert outcome.items == 1


def test_the_settings_have_an_option_that_opens_the_log() -> None:
    assert any(item.action is log.open_logs for item in SETTINGS_MENU.items)


def test_a_cleanup_that_was_never_measured_has_no_duration() -> None:
    assert durations.load_durations() == {}


def test_the_duration_shown_is_the_median_of_the_last_runs() -> None:
    for seconds in (500, 10, 11, 12, 13, 90):
        durations.save_durations({"cleanup.app_caches": seconds})

    assert durations.load_durations() == {"cleanup.app_caches": 12}


def test_a_corrupt_durations_file_is_ignored() -> None:
    durations.save_durations({"cleanup.app_caches": 5})
    durations._path().write_text("{ broken", encoding="utf-8")

    assert durations.load_durations() == {}


def test_run_all_measures_each_cleanup_it_completes() -> None:
    def stage(outcome: Outcome) -> Action:
        return lambda _report: outcome

    outcome = run_all(
        [
            ("done", False, stage(Outcome(1, 1))),
            ("needs-admin", True, stage(Outcome(0, 0, admin_required=("C:",)))),
            ("refused", False, stage(Outcome(0, 0, notice="notice"))),
        ]
    )(lambda _: None)

    assert [key for key, _seconds in outcome.durations] == ["done"]


def test_an_area_with_a_problem_is_summarised_by_its_worst_check() -> None:
    analysis = Analysis(
        (
            Finding("check.fine", "result", Status.OK),
            Finding("check.low", "result", Status.ATTENTION),
            Finding("check.broken", "result", Status.PROBLEM, {"n": "3"}, reason_key="why"),
        )
    )

    summary = area_summary("area", analysis)

    assert summary == Finding(
        "area",
        "result",
        Status.PROBLEM,
        {"n": "3"},
        reason_key="why",
        summary_check_key="check.broken",
    )


def test_an_inventory_without_health_checks_is_informative() -> None:
    summary = area_summary("area", Analysis((Finding("check", "result"),)))

    assert (summary.result_key, summary.status) == ("analysis.quick.information", None)


def test_an_area_that_could_not_be_checked_without_administrator_is_never_all_good() -> None:
    analysis = Analysis((Finding("check", "r", Status.OK), needs_administrator("smart")))

    summary = area_summary("area", analysis)

    assert (summary.result_key, summary.status) == ("analysis.needs_admin", Status.UNCHECKED)


def test_the_quick_analysis_keeps_the_order_of_the_areas_whichever_finishes_first() -> None:
    def area(delay: float) -> Callable[[Report], Outcome]:
        def analyze(_report: Report) -> Outcome:
            time.sleep(delay)
            return Outcome(0, 0, analysis=Analysis(()))

        return analyze

    outcome = quick.analyze_quick([("slow", area(0.05)), ("fast", area(0))])(lambda _: None)

    assert outcome.analysis is not None
    assert [f.label_key for f in outcome.analysis.findings] == ["slow", "fast"]


def test_the_quick_security_check_does_not_search_windows_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scripts: list[str] = []

    def fake_powershell(script: str) -> None:
        scripts.append(script)

    monkeypatch.setattr(security, "run_powershell", fake_powershell)

    security.analyze_security_quick(lambda _: None)

    assert scripts
    assert not any("Microsoft.Update.Session" in script for script in scripts)


def test_the_quick_analysis_option_runs_an_action() -> None:
    item = next(i for i in ANALYSIS_MENU.items if i.label_key == "analysis.quick")

    assert item.action is not None


def test_full_analysis_keeps_all_checks_and_reports_each_area() -> None:
    def area(_report: Report) -> Outcome:
        return Outcome(0, 0, analysis=Analysis((Finding("a", "r"), Finding("b", "r"))))

    result = quick.analyze_quick([("first", area), ("second", area)], detailed=True)(lambda _: None)
    assert result.analysis is not None and result.analysis.detailed
    assert [key for key, _ in result.analysis.areas] == ["first", "second"]
    assert all(len(analysis.findings) == 2 for _, analysis in result.analysis.areas)
