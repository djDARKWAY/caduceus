import ctypes
import json
import winreg
from datetime import date

import pytest

from caduceus.analysis.devices import devices_analysis
from caduceus.analysis.disk import (
    disk_groups,
    disk_suggestions,
    drive_findings,
    free_space_status,
    gain_findings,
    has_ssd,
    health_findings,
    model_findings,
    reliability_findings,
    trim_finding,
)
from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped, report_rows
from caduceus.analysis.hardware import (
    Display,
    display_findings,
    hardware_analysis,
    memory_findings,
)
from caduceus.analysis.memory import memory_analysis, modules_finding, pagefile_finding
from caduceus.analysis.programs import programs_analysis
from caduceus.analysis.security import (
    antivirus_findings,
    firewall_findings,
    restart_finding,
    secure_boot_finding,
    security_suggestions,
    tpm_finding,
    uac_finding,
    updates_finding,
    uptime_finding,
)
from caduceus.analysis.stability import failures_status, stability_analysis
from caduceus.analysis.startup import startup_analysis
from caduceus.analysis.system import support_finding, system_analysis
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

    assert statuses(drive_findings(drives)) == [Status.PROBLEM, Status.UNCHECKED]
    assert drive_findings(drives)[0].values["percent"] == "5"
    assert drive_findings(drives)[0].values["attention"] == "20"
    assert drive_findings(drives)[0].values["problem"] == "10"
    fractional = drive_findings([Drive("C", "", "", "SSD", 500 * GB, 24 * GB)])[0]
    assert fractional.values["percent"] == "4.8"
    assert statuses(drive_findings(None)) == [Status.UNCHECKED]


def test_disk_health_follows_what_windows_reports_and_unknown_is_not_ok() -> None:
    disks: list[dict[str, object]] = [
        {"Name": "SSD", "Health": "Healthy"},
        {"Name": "HDD", "Health": "Warning"},
        {"Name": "Old", "Health": "Unhealthy"},
        {"Name": "USB", "Health": "Unknown"},
    ]

    assert statuses(health_findings(disks)) == [
        Status.OK,
        Status.ATTENTION,
        Status.PROBLEM,
        Status.UNCHECKED,
    ]


@pytest.mark.parametrize("disks", [None, []])
def test_disk_health_that_cannot_be_read_is_one_unchecked_line(
    disks: list[dict[str, object]] | None,
) -> None:
    assert statuses(health_findings(disks)) == [Status.UNCHECKED]


def test_the_cleanup_gain_reports_only_the_total_and_identifies_an_incomplete_estimate() -> None:
    gains = [("a", 600 * MB), ("b", 300 * MB), ("c", 200 * MB), ("d", 100 * MB), ("e", 0)]

    (total,) = gain_findings(gains)

    assert total.values["size"] == 1200 * MB
    assert total.status is Status.ATTENTION  # mais de 1 GB por libertar
    assert total.reference_key == "analysis.reference.size_attention"
    assert gain_findings([("a", 10 * MB)])[0].status is Status.OK
    partial = gain_findings([("a", 10 * MB)], attempted=2)[0]
    assert partial.status is Status.UNCHECKED and partial.values["checked"] == "1"


def test_disk_details_are_grouped_using_the_physical_identifier_even_for_identical_models() -> None:
    disks = [
        {"Id": "1", "Name": "Identical SSD", "Health": "Healthy", "Size": GB},
        {"Id": "2", "Name": "Identical SSD", "Health": "Warning", "Size": 2 * GB},
    ]
    reliability = reliability_findings(
        [{"Id": "2", "Name": "Identical SSD", "Temperature": 72}], administrator=True
    )
    grouped_disks, remaining = disk_groups(
        health_findings(disks), model_findings(disks) + reliability
    )
    assert not remaining
    assert [f.values["disk_id"] for f in grouped_disks] == ["1", "1", "2", "2", "2"]
    assert grouped_disks[-1].child and grouped_disks[-1].status is Status.PROBLEM
    ordered = [f for _, f in report_rows(Analysis(tuple(grouped_disks)))]
    assert [f.values["disk_id"] for f in ordered][:3] == ["2", "2", "2"]


def test_disk_suggestions_point_to_the_cleanup_when_it_frees_a_lot_and_warn_of_a_failing_disk() -> (
    None
):
    low = [Finding("free", "r", Status.PROBLEM)]
    failing = [Finding("health", "r", Status.ATTENTION)]
    healthy = [Finding("health", "r", Status.OK)]
    big_gain = [Finding("gain", "r", Status.ATTENTION)]
    small_gain = [Finding("gain", "r", Status.OK)]

    assert disk_suggestions(low, healthy, big_gain, []) == ("analysis.disk.suggestion.cleanup",)
    assert disk_suggestions(low, healthy, small_gain, []) == ("analysis.disk.suggestion.space",)
    assert disk_suggestions([], failing, small_gain, []) == ("analysis.disk.suggestion.backup",)
    assert disk_suggestions([], healthy, small_gain, []) == ()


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

    basic = memory_analysis((16 * GB, 2 * GB), None, by_program, administrator=False)

    standby = basic.findings[1]
    assert (standby.result_key, standby.status) == ("analysis.needs_admin", Status.UNCHECKED)
    programs = [f for f in basic.findings if f.label_key == "analysis.memory.program"]
    assert [f.values["name"] for f in programs] == [f"app{n}.exe" for n in (7, 6, 5, 4, 3)]
    normal = memory_analysis((16 * GB, 8 * GB), None, by_program, administrator=False)
    assert not any(f.label_key == "analysis.memory.program" for f in normal.findings)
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
    assert [f.label_key for f in with_updates.findings] == [
        "analysis.programs.updates",
        "analysis.programs.leftovers",
    ]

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
    assert security_suggestions(protection, [no_updates], [uptime_finding(9)]) == (
        "analysis.security.suggestion.restart",
    )
    assert security_suggestions(protection, [no_updates], [restart_finding(False)]) == ()


def test_security_suggests_turning_on_the_protection_when_it_is_a_problem() -> None:
    off = firewall_findings(records({"Name": "Public", "Enabled": "False"}))

    assert security_suggestions(off, [updates_finding("2")], []) == (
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

    count, audio, disabled = analysis.findings
    assert count.values["count"] == "1"
    assert (audio.values["name"], audio.status) == ("Audio", Status.PROBLEM)
    assert disabled.values["count"] == "1" and disabled.status is None
    assert analysis.suggestion_keys == ("analysis.devices.suggestion",)
    turned_off = devices_analysis([{"Name": "Camera", "Code": 22}])
    assert turned_off.status is Status.OK and turned_off.suggestion_keys == ()


def test_no_device_errors_is_ok_and_a_list_that_cannot_be_read_is_unchecked() -> None:
    assert devices_analysis([]).status is Status.OK
    assert devices_analysis([{"Name": "Gone", "Code": 45}]).status is Status.OK
    assert devices_analysis(None).status is Status.UNCHECKED


def test_beyond_five_devices_the_rest_are_counted_in_one_line() -> None:
    analysis = devices_analysis([{"Name": f"Device {n}", "Code": 10} for n in range(8)])

    assert len(analysis.findings) == 7
    assert analysis.findings[0].values["count"] == "8"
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


DISKS = [
    {"Name": "Fast", "Health": "Healthy", "Media": "SSD", "Bus": "NVMe", "Size": 1000 * GB},
    {"Name": "Slow", "Health": "Healthy", "Media": "Unspecified", "Bus": "USB", "Size": 500 * GB},
]


def test_each_disk_shows_its_model_type_bus_and_size_and_only_ssds_get_a_trim_check() -> None:
    models = model_findings(DISKS)

    assert [finding.values["name"] for finding in models] == ["Fast", "Slow"]
    assert [finding.values["media"] for finding in models] == ["SSD", "-"]
    assert models[0].values["size"] == 1000 * GB
    assert has_ssd(DISKS) and not has_ssd(DISKS[1:]) and not has_ssd(None)


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("NTFS DisableDeleteNotify = 0  (Allows TRIM)\r\nReFS DisableDeleteNotify = 0", Status.OK),
        ("NTFS DisableDeleteNotify = 1  (Disallows TRIM)", Status.ATTENTION),
        ("outra coisa", Status.UNCHECKED),
        (None, Status.UNCHECKED),
    ],
)
def test_trim_is_ok_when_on_for_ntfs_and_a_reading_that_fails_is_never_ok(
    output: str | None, expected: Status
) -> None:
    assert trim_finding(output).status is expected


def test_without_administrator_the_disk_counters_are_not_read_and_say_so() -> None:
    (finding,) = reliability_findings(None, administrator=False)

    assert finding.status is Status.UNCHECKED
    assert finding.needs_admin and finding.result_key == "analysis.needs_admin"


def test_hot_or_worn_disks_and_disks_with_errors_are_flagged_and_what_a_disk_omits_is_skipped() -> (
    None
):
    counters: list[dict[str, object]] = [
        {"Name": "Hot", "Temperature": 72, "Wear": 10, "ReadErrors": 0},
        {"Name": "Worn", "Temperature": 40, "Wear": 85, "ReadErrors": 2, "WriteErrors": 1},
        {"Name": "Plain", "Temperature": None, "Wear": None},
    ]

    findings = reliability_findings(counters, administrator=True)
    by_label = {(f.label_key, f.values["name"]): f for f in findings}

    assert by_label[("analysis.disk.temperature", "Hot")].status is Status.PROBLEM
    assert by_label[("analysis.disk.temperature", "Worn")].status is Status.OK
    assert by_label[("analysis.disk.wear", "Hot")].status is Status.OK
    assert by_label[("analysis.disk.wear", "Worn")].status is Status.ATTENTION
    assert by_label[("analysis.disk.errors", "Worn")].values["count"] == "3"
    assert not any(name == "Plain" for _label, name in by_label)
    assert all(finding.needs_admin for finding in findings)


def test_counters_the_disks_do_not_report_are_unchecked_and_not_ok() -> None:
    assert statuses(reliability_findings([{"Name": "Plain"}], administrator=True)) == [
        Status.UNCHECKED
    ]
    assert statuses(reliability_findings(None, administrator=True)) == [Status.UNCHECKED]


def test_disk_suggestions_warn_about_wear_heat_and_trim_with_the_right_advice() -> None:
    worn = [Finding("analysis.disk.wear", "r", Status.ATTENTION, needs_admin=True)]
    hot = [Finding("analysis.disk.temperature", "r", Status.PROBLEM, needs_admin=True)]
    trim = [Finding("analysis.disk.trim", "r", Status.ATTENTION)]
    ok = [Finding("analysis.disk.temperature", "r", Status.OK)]

    assert disk_suggestions([], [], [], worn) == ("analysis.disk.suggestion.backup",)
    assert disk_suggestions([], [], [], hot) == ("analysis.disk.suggestion.temperature",)
    assert disk_suggestions([], [], [], trim) == ("analysis.disk.suggestion.trim",)
    assert disk_suggestions([], [], [], ok) == ()


def module(size_gb: int, rated: int, configured: int, kind: int = 26) -> dict[str, object]:
    return {
        "Kind": "module",
        "Size": size_gb * GB,
        "Rated": rated,
        "Configured": configured,
        "Type": kind,
    }


def test_memory_modules_are_flagged_only_when_they_run_below_the_speed_they_are_rated_for() -> None:
    at_speed = modules_finding([module(16, 3200, 3200), module(16, 3200, 3200)])
    below = modules_finding([module(16, 3600, 2133), module(16, 3600, 2133, kind=34)])

    assert at_speed is not None and at_speed.status is Status.OK
    assert at_speed.values["speed"] == "3200" and at_speed.values["rated"] == "3200"
    assert below is not None and below.status is Status.ATTENTION
    assert below.values["speed"] == "2133" and below.values["rated"] == "3600"
    mixed = modules_finding([module(16, 3200, 3200), module(8, 2400, 2400)])
    assert mixed is not None and mixed.status is Status.OK
    assert modules_finding([]) is None


def test_the_page_file_shows_what_is_used_and_no_page_file_is_not_an_error() -> None:
    page = pagefile_finding([{"Kind": "pagefile", "Size": 7 * GB, "Used": 2 * GB}])

    assert (page.values["used"], page.values["size"]) == (2 * GB, 7 * GB)
    assert pagefile_finding([]).result_key == "analysis.none"


def test_the_memory_report_includes_the_modules_and_says_so_when_they_cannot_be_read() -> None:
    hardware = [module(8, 3200, 2400)]

    with_modules = memory_analysis((16 * GB, 8 * GB), None, {}, True, hardware)
    unread = memory_analysis((16 * GB, 8 * GB), None, {}, True, None)

    labels = [finding.label_key for finding in with_modules.findings]
    assert "analysis.memory.modules" in labels and "analysis.memory.pagefile" in labels
    assert "analysis.memory.suggestion.speed" in with_modules.suggestion_keys
    assert statuses(unread.findings)[2] is Status.UNCHECKED


def test_user_account_control_off_is_a_problem_and_an_unreadable_value_is_not_ok() -> None:
    assert uac_finding(1).status is Status.OK
    assert uac_finding(0).status is Status.PROBLEM
    assert uac_finding(None).status is Status.UNCHECKED


def test_secure_boot_off_asks_for_attention_and_a_missing_value_means_not_available() -> None:
    assert secure_boot_finding(1).status is Status.OK
    off = secure_boot_finding(0)
    assert off.status is Status.ATTENTION and off.reason_key == "analysis.reason.secure_boot"
    assert secure_boot_finding(None).result_key == "analysis.security.secure_boot.unsupported"


def test_the_tpm_needs_administrator_and_is_checked_by_whether_it_is_present_and_ready() -> None:
    assert tpm_finding(None, administrator=False).result_key == "analysis.needs_admin"
    ready = tpm_finding(records({"Present": True, "Ready": True}), administrator=True)
    not_ready = tpm_finding(records({"Present": True, "Ready": False}), administrator=True)
    missing = tpm_finding(records({"Present": False, "Ready": False}), administrator=True)

    assert (ready.status, not_ready.status, missing.status) == (
        Status.OK,
        Status.ATTENTION,
        Status.ATTENTION,
    )
    assert tpm_finding(None, administrator=True).status is Status.UNCHECKED


def test_security_suggests_turning_on_secure_boot_and_the_tpm_in_the_bios() -> None:
    protection = [secure_boot_finding(0), tpm_finding(records({"Present": False}), True)]

    assert security_suggestions(protection, [updates_finding("0")], []) == (
        "analysis.security.suggestion.secure_boot",
        "analysis.security.suggestion.tpm",
    )


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, Status.OK), (1, Status.ATTENTION), (2, Status.ATTENTION), (3, Status.PROBLEM)],
)
def test_unexpected_shutdowns_ask_for_attention_from_one_and_are_a_problem_from_three(
    count: int, expected: Status
) -> None:
    assert failures_status(count) is expected


def stability_records(
    shutdowns: int | None, bugchecks: int | None, crashes: int | None
) -> list[dict[str, object]]:
    return [
        {"Kind": "shutdowns", "Count": shutdowns, "Last": "2026-11-24"},
        {"Kind": "bugchecks", "Count": bugchecks, "Last": ""},
        {"Kind": "crashes", "Count": crashes, "Last": ""},
        {"Kind": "crash", "Name": "game.exe", "Count": 4},
    ]


def test_stability_reports_the_shutdowns_blue_screens_and_the_programs_that_crash() -> None:
    analysis = stability_analysis(stability_records(5, 0, 6))

    shutdowns, bugchecks, crashes, program = analysis.findings
    assert (shutdowns.status, bugchecks.status, crashes.status) == (
        Status.PROBLEM,
        Status.OK,
        Status.ATTENTION,
    )
    assert shutdowns.values["last"] == "2026-11-24"
    assert program.values == {"name": "game.exe", "count": "4"}
    assert analysis.suggestion_keys == (
        "analysis.stability.suggestion.shutdowns",
        "analysis.stability.suggestion.crashes",
    )


def test_a_stable_pc_has_no_suggestions_and_unread_logs_are_never_reported_as_none() -> None:
    assert stability_analysis(stability_records(0, 0, 1)).suggestion_keys == ()
    unread = stability_analysis(stability_records(None, None, None))
    assert statuses(unread.findings[:3]) == [Status.UNCHECKED] * 3
    assert stability_analysis(None).status is Status.UNCHECKED


def test_a_blue_screen_suggests_keeping_the_crash_dumps_until_the_cause_is_known() -> None:
    analysis = stability_analysis(stability_records(0, 1, 0))

    assert analysis.suggestion_keys == ("analysis.stability.suggestion.bugchecks",)


def os_record(version: str, build: int, edition: str = "Core") -> dict[str, object]:
    return {"Kind": "os", "Name": "Windows", "Version": version, "Build": build, "Edition": edition}


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 11, 28), Status.OK),
        (date(2027, 7, 20), Status.ATTENTION),
        (date(2027, 10, 12), Status.ATTENTION),
        (date(2027, 10, 13), Status.PROBLEM),
    ],
)
def test_windows_support_warns_three_months_before_the_end_and_is_a_problem_after_it(
    today: date, expected: Status
) -> None:
    assert support_finding(os_record("25H2", 26200), today).status is expected


def test_windows_10_uses_its_own_dates_and_other_editions_or_versions_are_not_checked() -> None:
    today = date(2026, 11, 28)

    assert support_finding(os_record("22H2", 19045, "Professional"), today).status is Status.PROBLEM
    assert support_finding(os_record("25H2", 26200, "Enterprise"), today).status is Status.UNCHECKED
    assert support_finding(os_record("99H9", 30000), today).status is Status.UNCHECKED


def test_windows_and_hardware_keep_their_information_in_distinct_reports() -> None:
    records: list[dict[str, object]] = [
        os_record("25H2", 26200),
        {"Kind": "board", "Name": "ASUS", "Model": "PRIME"},
        {"Kind": "bios", "Name": "Maker", "Version": "1", "Date": "2026-05-08"},
        {"Kind": "network", "Name": "Intel NIC", "State": "Up", "Speed": "1 Gbps"},
        {"Kind": "network", "Name": "Wi-Fi", "State": "Disconnected", "Speed": "0 bps"},
    ]

    analysis = system_analysis(records, date(2026, 11, 28))

    assert [finding.label_key for finding in analysis.findings] == [
        "analysis.system.windows",
        "analysis.system.support",
        "analysis.system.installed",
    ]
    assert [f.status for f in analysis.findings if f.status is not None] == [Status.OK]
    hardware = hardware_analysis(records, [])
    assert any(f.label_key == "analysis.system.board" for f in hardware.findings)
    assert any(f.label_key == "analysis.system.bios" for f in hardware.findings)
    network = [f for f in hardware.findings if f.label_key == "analysis.system.network"]
    assert [f.values["speed"] for f in network] == ["1 Gbps", "-"]  # sem ligação, não há velocidade
    ended = system_analysis([os_record("24H2", 26100)], date(2026, 11, 28))
    assert ended.status is Status.PROBLEM
    assert ended.suggestion_keys == ("analysis.system.suggestion.support",)
    assert system_analysis(None, date(2026, 11, 28)).status is Status.UNCHECKED


def memory_records() -> list[dict[str, object]]:
    return [
        {
            "Kind": "module",
            "Slot": "DIMM A",
            "Size": 16 * GB,
            "Maker": "Kingston",
            "Part": "KF3200",
            "Speed": 2400,
        },
        {"Kind": "module", "Slot": "DIMM B", "Size": 8 * GB, "Maker": "", "Part": "", "Speed": 0},
        {"Kind": "array", "Slots": 4, "MaxKb": 64 * 1024 * 1024},
    ]


def test_memory_lists_how_many_modules_of_how_many_slots_and_each_module() -> None:
    summary, first, second = memory_findings(memory_records())

    assert summary.result_key == "analysis.hardware.memory.result"
    assert summary.values == {"used": "2", "slots": "4", "size": 24 * GB, "max": 64 * GB}
    assert (first.child, second.child) == (True, True)
    assert first.values == {
        "slot": "DIMM A",
        "size": 16 * GB,
        "maker": "Kingston",
        "part": "KF3200",
        "speed": "2400",
        "generation": "RAM",
    }
    assert (second.values["maker"], second.values["part"], second.values["speed"]) == (
        "-",
        "-",
        "-",
    )


def test_memory_without_slot_data_counts_the_modules_and_unread_memory_is_unchecked() -> None:
    only_modules = [record for record in memory_records() if record["Kind"] == "module"]

    assert memory_findings(only_modules)[0].result_key == "analysis.hardware.memory.modules"
    assert statuses(memory_findings([])) == [Status.UNCHECKED]


def test_each_display_is_listed_with_its_name_resolution_and_whether_it_is_the_main_one() -> None:
    displays = [
        Display(1, 2560, 1440, 165, True, "SAM7489", "Generic PnP Monitor"),
        Display(2, 1920, 1080, 144, False, "AOC2402", "Generic PnP Monitor"),
        Display(3, 1280, 720, 60, False, "XXX0000", "Generic PnP Monitor"),
    ]

    summary, *rows = display_findings(displays, {"SAM7489": "Odyssey G5", "AOC2402": "24G2W1G4"})

    assert summary.values["count"] == "3"
    assert [row.values["name"] for row in rows] == ["Odyssey G5", "24G2W1G4", "Generic PnP Monitor"]
    assert [row.result_key.endswith("primary") for row in rows] == [True, False, False]
    assert rows[0].values["hertz"] == "165" and all(row.child for row in rows)
    assert statuses(display_findings([], {})) == [Status.UNCHECKED]


def test_the_hardware_report_groups_the_processor_and_graphics_memory_and_displays() -> None:
    records: list[dict[str, object]] = [
        {"Kind": "cpu", "Name": "Some CPU", "Cores": 6, "Threads": 12},
        {"Kind": "gpu", "Name": "Some GPU", "Driver": "1.2", "Date": "2026-01-01"},
        *memory_records(),
        {"Kind": "monitor", "Code": "SAM7489", "Name": "Odyssey G5"},
    ]
    displays = [Display(1, 2560, 1440, 165, True, "SAM7489", "Generic PnP Monitor")]

    analysis = hardware_analysis(records, displays)

    assert [f.label_key for f in analysis.findings if not f.child] == [
        "analysis.hardware.cpu",
        "analysis.hardware.gpu",
        "analysis.hardware.memory",
        "analysis.hardware.displays",
    ]
    assert [f.starts_group for f in analysis.findings if not f.child] == [False, False, True, True]
    assert analysis.status is Status.OK
    assert hardware_analysis(None, []).status is Status.UNCHECKED


def test_the_windows_display_structures_have_the_size_the_windows_api_expects() -> None:
    from caduceus.analysis import hardware

    assert ctypes.sizeof(hardware._DeviceMode) == 220
    assert ctypes.sizeof(hardware._DisplayDevice) == 840


def test_the_displays_this_pc_reports_are_read_with_a_resolution_and_one_main_display() -> None:
    from caduceus.analysis.hardware import read_displays

    displays = read_displays()

    assert sum(display.primary for display in displays) <= 1
    assert all(display.width > 0 and display.height > 0 for display in displays)


def test_grouping_marks_the_start_of_each_group_but_the_first_and_skips_empty_ones() -> None:
    a, b, c, d = (Finding(name, "r") for name in "abcd")

    marked = grouped([a, b], [], [c], [d])

    assert [(f.label_key, f.starts_group) for f in marked] == [
        ("a", False),
        ("b", False),
        ("c", True),
        ("d", True),
    ]
    assert grouped() == () and not grouped([a])[0].starts_group
    assert all(f.child for f in as_children([a, b]))


def test_the_crashes_of_each_program_are_children_of_the_total_and_each_group_is_apart() -> None:
    analysis = stability_analysis(stability_records(5, 0, 6))

    assert [
        (f.label_key.rsplit(".", 1)[-1], f.child, f.starts_group) for f in analysis.findings
    ] == [
        ("shutdowns", False, False),
        ("bugchecks", False, True),
        ("crashes", False, True),
        ("crash_program", True, False),
    ]
