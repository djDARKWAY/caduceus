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
def test_response_takes_the_worst_measure(record: dict[str, object], expected: Status) -> None:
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
def test_weak_wifi_is_flagged(signal: int | None, expected: Status) -> None:
    assert signal_finding(signal).status is expected


def dns_statuses(*times: int | None) -> list[Status | None]:
    records: list[dict[str, object]] = [
        {"Kind": "dns", "Address": f"192.0.2.{n}", "Time": time} for n, time in enumerate(times)
    ]
    return [finding.status for finding in dns_findings(records)]


def test_dns_failure_needs_all_servers_down() -> None:
    assert dns_statuses(20, None) == [Status.OK, Status.ATTENTION]
    assert dns_statuses(None, None) == [Status.PROBLEM, Status.PROBLEM]
    assert dns_statuses(150) == [Status.ATTENTION]
    assert dns_statuses() == [Status.UNCHECKED]


def labels(findings: tuple[Finding, ...]) -> list[str]:
    return [finding.label_key.rsplit(".", 1)[-1] for finding in findings]


def test_offline_reports_only_connection() -> None:
    analysis = network_analysis(
        [{"Kind": "connection", "Online": False, "Name": "Ethernet"}, reply(3, 0, None)]
    )

    assert labels(analysis.findings) == ["connection"]
    assert analysis.status is Status.PROBLEM


def test_answering_network_is_online() -> None:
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


def test_unreadable_network_is_unchecked() -> None:
    assert network_analysis(None).status is Status.UNCHECKED
