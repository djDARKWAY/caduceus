import pytest

from caduceus.analysis.findings import Finding, Status
from caduceus.analysis.network import (
    dns_findings,
    network_analysis,
    response_finding,
    signal_finding,
)


def reply(
    sent: int, received: int, average: int | None, kind: str = "internet"
) -> dict[str, object]:
    return {
        "Kind": kind,
        "Address": "192.0.2.1",
        "Sent": sent,
        "Received": received,
        "Average": average,
    }


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (reply(10, 10, 20), Status.OK),
        (reply(10, 10, 100), Status.ATTENTION),
        (reply(10, 10, 300), Status.PROBLEM),
        (reply(10, 9, 20), Status.ATTENTION),
        (reply(10, 7, 20), Status.PROBLEM),
        (reply(3, 0, None), Status.UNCHECKED),
    ],
)
def test_a_response_is_judged_by_the_worst_of_its_time_and_its_losses(
    record: dict[str, object], expected: Status
) -> None:
    assert response_finding(record, attention_ms=100, problem_ms=300).status is expected


@pytest.mark.parametrize(
    ("signal", "expected"),
    [
        (60, Status.OK),
        (59, Status.ATTENTION),
        (35, Status.ATTENTION),
        (34, Status.PROBLEM),
        (None, Status.UNCHECKED),
    ],
)
def test_a_weak_wifi_signal_is_flagged_and_one_that_cannot_be_read_is_not_ok(
    signal: int | None, expected: Status
) -> None:
    assert signal_finding(signal).status is expected


def dns_statuses(*times: int | None) -> list[Status | None]:
    records: list[dict[str, object]] = [
        {"Kind": "dns", "Address": f"192.0.2.{n}", "Time": time} for n, time in enumerate(times)
    ]
    return [finding.status for finding in dns_findings(records)]


def test_a_dns_server_that_fails_is_only_a_problem_when_no_other_one_answers() -> None:
    assert dns_statuses(20, None) == [Status.OK, Status.ATTENTION]
    assert dns_statuses(None, None) == [Status.PROBLEM, Status.PROBLEM]
    assert dns_statuses(150) == [Status.ATTENTION]
    assert dns_statuses() == [Status.UNCHECKED]


def labels(findings: tuple[Finding, ...]) -> list[str]:
    return [finding.label_key.rsplit(".", 1)[-1] for finding in findings]


def test_without_internet_only_the_connection_is_reported() -> None:
    analysis = network_analysis(
        [{"Kind": "connection", "Online": False, "Name": "Ethernet"}, reply(3, 0, None)]
    )

    assert labels(analysis.findings) == ["connection"]
    assert analysis.status is Status.PROBLEM


def test_a_network_that_answers_is_online_even_if_windows_could_not_confirm_it() -> None:
    analysis = network_analysis(
        [
            {"Kind": "connection", "Online": False, "Name": "Wi-Fi"},
            {"Kind": "wifi", "Signal": 80},
            reply(10, 10, 2, "router"),
            reply(10, 10, 15),
            {"Kind": "dns", "Address": "192.0.2.53", "Time": 12},
        ]
    )

    assert labels(analysis.findings) == ["connection", "signal", "router", "internet", "dns"]
    assert analysis.status is Status.OK


def test_a_network_that_cannot_be_read_is_unchecked() -> None:
    assert network_analysis(None).status is Status.UNCHECKED
