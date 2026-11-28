import json
import winreg

import pytest

from caduceus.analysis.devices import devices_analysis
from caduceus.analysis.disk import (
    disk_suggestions,
    drive_findings,
    free_space_status,
    gain_findings,
    health_findings,
)
from caduceus.analysis.findings import Analysis, Finding, Status
from caduceus.analysis.memory import memory_analysis
from caduceus.analysis.programs import programs_analysis
from caduceus.analysis.security import (
    antivirus_findings,
    firewall_findings,
    restart_finding,
    security_suggestions,
    updates_finding,
    uptime_finding,
)
from caduceus.analysis.startup import startup_analysis
from caduceus.maintenance.apps.installed_programs import InstalledProgram
from caduceus.maintenance.apps.winget_upgrades import UpgradableApp
from caduceus.maintenance.performance.optimize_drives import Drive
from caduceus.maintenance.performance.startup_programs import StartupEntry, StartupSource
from caduceus.maintenance.powershell import json_records

GB = 1024**3
MB = 1024**2
ANTIVIRUS_ON = 0x061100  # ligado e com as definições em dia
ANTIVIRUS_OUTDATED = 0x061110
ANTIVIRUS_OFF = 0x060100


def statuses(findings: list[Finding] | tuple[Finding, ...]) -> list[Status | None]:
    return [finding.status for finding in findings]


def records(*items: dict[str, object]) -> str:
    return json.dumps(list(items))


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ((), Status.OK),
        ((None,), Status.OK),
        ((Status.OK, Status.UNCHECKED), Status.UNCHECKED),
        ((Status.UNCHECKED, Status.ATTENTION), Status.ATTENTION),
        ((Status.ATTENTION, Status.PROBLEM, Status.OK), Status.PROBLEM),
    ],
)
def test_an_area_takes_the_most_serious_state_and_an_unread_check_is_never_ok(
    found: tuple[Status | None, ...], expected: Status
) -> None:
    findings = tuple(Finding("label", "result", status) for status in found)

    assert Analysis(findings).status is expected


@pytest.mark.parametrize(
    ("percent", "expected"),
    [
        (50, Status.OK),
        (20, Status.OK),
        (19, Status.ATTENTION),
        (10, Status.ATTENTION),
        (9, Status.PROBLEM),
    ],
)
def test_free_space_asks_for_attention_when_low_and_is_a_problem_when_almost_full(
    percent: int, expected: Status
) -> None:
    assert free_space_status(percent) is expected


def test_each_drive_shows_its_free_space_and_a_drive_list_that_cannot_be_read_is_not_ok() -> None:
    drives = [Drive("C", "", "id", "SSD", 100 * GB, 5 * GB), Drive("D", "", "", None, 0, 0)]

    assert statuses(drive_findings(drives)) == [Status.PROBLEM, Status.PROBLEM]
    assert drive_findings(drives)[0].values["percent"] == "5"
    assert statuses(drive_findings(None)) == [Status.UNCHECKED]


def test_disk_health_follows_what_windows_reports_and_unknown_is_not_ok() -> None:
    output = records(
        {"Name": "SSD", "Health": "Healthy"},
        {"Name": "HDD", "Health": "Warning"},
        {"Name": "Old", "Health": "Unhealthy"},
        {"Name": "USB", "Health": "Unknown"},
    )

    assert statuses(health_findings(output)) == [
        Status.OK,
        Status.ATTENTION,
        Status.PROBLEM,
        Status.UNCHECKED,
    ]


@pytest.mark.parametrize("output", [None, "", "not json", "[]", "{}"])
def test_disk_health_that_cannot_be_read_is_one_unchecked_line(output: str | None) -> None:
    assert statuses(health_findings(output)) == [Status.UNCHECKED]


def test_the_cleanup_gain_adds_every_estimate_and_lists_only_the_three_largest() -> None:
    gains = [("a", 600 * MB), ("b", 300 * MB), ("c", 200 * MB), ("d", 100 * MB), ("e", 0)]

    total, *largest = gain_findings(gains)

    assert total.values["size"] == 1200 * MB
    assert total.status is Status.ATTENTION  # mais de 1 GB por libertar
    assert [finding.label_key for finding in largest] == ["a", "b", "c"]
    assert all(finding.status is None for finding in largest)
    assert gain_findings([("a", 10 * MB)])[0].status is Status.OK


def test_disk_suggestions_point_to_the_cleanup_when_it_frees_a_lot_and_warn_of_a_failing_disk() -> (
    None
):
    low = [Finding("free", "r", Status.PROBLEM)]
    failing = [Finding("health", "r", Status.ATTENTION)]
    healthy = [Finding("health", "r", Status.OK)]
    big_gain = [Finding("gain", "r", Status.ATTENTION)]
    small_gain = [Finding("gain", "r", Status.OK)]

    assert disk_suggestions(low, healthy, big_gain) == ("analysis.disk.suggestion.cleanup",)
    assert disk_suggestions(low, healthy, small_gain) == ("analysis.disk.suggestion.space",)
    assert disk_suggestions([], failing, small_gain) == ("analysis.disk.suggestion.backup",)
    assert disk_suggestions([], healthy, small_gain) == ()


def startup_entry(name: str, memory_mb: int | None) -> StartupEntry:
    memory = memory_mb * MB if memory_mb is not None else None
    return StartupEntry(name, name, rf"C:\{name}.exe", StartupSource.RUN_USER, memory)


def test_startup_asks_for_attention_with_many_programs_or_any_with_a_high_impact() -> None:
    quiet = [startup_entry(f"app{n}", 10) for n in range(3)]
    heavy = [*quiet, startup_entry("Heavy", 400)]
    many = [startup_entry(f"app{n}", None) for n in range(10)]

    calm = startup_analysis(quiet, 2, "performance.power_plan.balanced")
    assert calm.status is Status.OK and calm.suggestion_keys == ()

    busy = startup_analysis(heavy, 2, "performance.power_plan.balanced")
    assert busy.status is Status.ATTENTION
    assert [f.values.get("name") for f in busy.findings if f.label_key.endswith("high_item")] == [
        "Heavy"
    ]
    assert startup_analysis(many, 0, "performance.power_plan.high").status is Status.ATTENTION


@pytest.mark.parametrize(
    ("available_gb", "expected"), [(8, Status.OK), (3, Status.ATTENTION), (1, Status.PROBLEM)]
)
def test_memory_in_use_asks_for_attention_when_high_and_is_a_problem_when_nearly_full(
    available_gb: int, expected: Status
) -> None:
    analysis = memory_analysis((16 * GB, available_gb * GB), 2 * GB, {}, administrator=True)

    assert analysis.findings[0].status is expected
    assert bool(analysis.suggestion_keys) == (expected is not Status.OK)


def test_standby_memory_says_why_it_was_not_read_and_the_top_programs_show_their_file_name() -> (
    None
):
    by_program = {rf"c:\apps\app{n}.exe": n * MB for n in range(1, 8)}

    basic = memory_analysis((16 * GB, 8 * GB), None, by_program, administrator=False)

    standby = basic.findings[1]
    assert (standby.result_key, standby.status) == ("analysis.needs_admin", Status.UNCHECKED)
    assert [f.values["name"] for f in basic.findings[2:]] == [
        f"app{n}.exe" for n in (7, 6, 5, 4, 3)
    ]
    unread = memory_analysis(None, None, {}, administrator=True).findings
    assert statuses(unread[:2]) == [Status.UNCHECKED, Status.UNCHECKED]
    assert unread[1].result_key == "analysis.unreadable"


def program(name: str, size: int | None, command: str = "MsiExec.exe /X{GUID}") -> InstalledProgram:
    return InstalledProgram(name, "", "", "", size, command, winreg.HKEY_CURRENT_USER, f"k\\{name}")


def test_programs_ask_for_attention_with_updates_or_leftovers_and_no_winget_is_unchecked() -> None:
    programs = [program("Small", MB), program("Big", 9 * GB), program("Unknown", None)]
    updates = [UpgradableApp("Big", "Maker.Big", "1", "2")]

    with_updates = programs_analysis(updates, programs)
    assert with_updates.status is Status.ATTENTION
    assert with_updates.suggestion_keys == ("analysis.programs.suggestion.updates",)
    assert [f.values["name"] for f in with_updates.findings[2:]] == ["Big", "Small"]

    no_winget = programs_analysis(None, programs)
    assert no_winget.status is Status.UNCHECKED
    assert no_winget.suggestion_keys == ()
    assert programs_analysis([], programs).status is Status.OK


def test_an_antivirus_turned_off_is_only_a_problem_when_no_other_one_protects_the_pc() -> None:
    with_norton = antivirus_findings(
        records(
            {"Name": "Norton", "State": ANTIVIRUS_ON}, {"Name": "Defender", "State": ANTIVIRUS_OFF}
        )
    )
    assert [(f.result_key, f.status) for f in with_norton] == [
        ("analysis.security.on", Status.OK),
        ("setting.off", None),
    ]

    alone = antivirus_findings(records({"Name": "Defender", "State": ANTIVIRUS_OFF}))
    assert statuses(alone) == [Status.PROBLEM]
    outdated = antivirus_findings(records({"Name": "Defender", "State": ANTIVIRUS_OUTDATED}))
    assert statuses(outdated) == [Status.ATTENTION]


def test_no_antivirus_is_a_problem_but_a_list_that_cannot_be_read_is_unchecked() -> None:
    assert statuses(antivirus_findings("[]")) == [Status.PROBLEM]
    assert statuses(antivirus_findings(None)) == [Status.UNCHECKED]


def test_each_firewall_profile_that_is_off_is_a_problem() -> None:
    output = records({"Name": "Domain", "Enabled": "True"}, {"Name": "Public", "Enabled": "False"})

    assert statuses(firewall_findings(output)) == [Status.OK, Status.PROBLEM]
    assert statuses(firewall_findings(None)) == [Status.UNCHECKED]


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("0\r\n", Status.OK),
        ("3", Status.ATTENTION),
        (None, Status.UNCHECKED),
        ("", Status.UNCHECKED),
    ],
)
def test_waiting_windows_updates_ask_for_attention_and_a_failed_search_is_unchecked(
    output: str | None, expected: Status
) -> None:
    assert updates_finding(output).status is expected


def test_a_pending_restart_or_a_week_without_restarting_asks_for_a_restart() -> None:
    protection = [Finding("antivirus", "on", Status.OK)]
    no_updates = updates_finding("0")

    assert restart_finding(True).status is Status.ATTENTION
    assert uptime_finding(6).status is Status.OK
    assert uptime_finding(7).status is Status.ATTENTION
    assert security_suggestions(protection, no_updates, [uptime_finding(9)]) == (
        "analysis.security.suggestion.restart",
    )
    assert security_suggestions(protection, no_updates, [restart_finding(False)]) == ()


def test_security_suggests_turning_on_the_protection_when_it_is_a_problem() -> None:
    off = firewall_findings(records({"Name": "Public", "Enabled": "False"}))

    assert security_suggestions(off, updates_finding("2"), []) == (
        "analysis.security.suggestion.protection",
        "analysis.security.suggestion.updates",
    )


def test_devices_with_errors_are_problems_but_turned_off_or_disconnected_ones_are_not() -> None:
    analysis = devices_analysis(
        [
            {"Name": "Audio", "Code": 28},
            {"Name": "Camera", "Code": 22},
            {"Name": "Old USB", "Code": 45},
        ]
    )

    assert [(f.values["name"], f.status) for f in analysis.findings] == [
        ("Audio", Status.PROBLEM),
        ("Camera", None),
    ]
    assert analysis.suggestion_keys == ("analysis.devices.suggestion",)
    turned_off = devices_analysis([{"Name": "Camera", "Code": 22}])
    assert turned_off.status is Status.OK and turned_off.suggestion_keys == ()


def test_no_device_errors_is_ok_and_a_list_that_cannot_be_read_is_unchecked() -> None:
    assert devices_analysis([]).status is Status.OK
    assert devices_analysis([{"Name": "Gone", "Code": 45}]).status is Status.OK
    assert devices_analysis(None).status is Status.UNCHECKED


def test_beyond_five_devices_the_rest_are_counted_in_one_line() -> None:
    analysis = devices_analysis([{"Name": f"Device {n}", "Code": 10} for n in range(8)])

    assert len(analysis.findings) == 6
    assert analysis.findings[-1].values["count"] == "3"
    assert analysis.findings[-1].status is Status.PROBLEM


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ('[{"a": 1}, 2, {"b": 3}]', [{"a": 1}, {"b": 3}]),
        ("[]", []),
        ('{"a": 1}', None),
        ("not json", None),
        (None, None),
    ],
)
def test_only_a_json_list_written_by_powershell_gives_records(
    output: str | None, expected: list[dict[str, object]] | None
) -> None:
    assert json_records(output) == expected
