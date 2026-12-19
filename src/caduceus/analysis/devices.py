"""
Periféricos

Procura os dispositivos com erro, pelo código de erro que o Windows lhes dá
(`Win32_PnPEntity.ConfigManagerErrorCode`, o mesmo do Gestor de Dispositivos). Os desligados à mão
pelo utilizador só se mostram, e os que não estão ligados ao PC ficam de fora.
"""

from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_LISTED_DEVICES = 5
_DISABLED = 22  # desligado no Gestor de Dispositivos
_NOT_CONNECTED = 45  # já não está ligado ao PC
_SCRIPT = """
$devices = Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode <> 0' |
  ForEach-Object { [pscustomobject]@{ Name = "$($_.Name)"; Code = [int]$_.ConfigManagerErrorCode } }
ConvertTo-Json -InputObject @($devices) -Compress
"""


def _device_finding(name: str, code: int) -> Finding:
    return Finding(
        "analysis.devices.device",
        "analysis.devices.error",
        Status.PROBLEM,
        {"name": name, "code": str(code)},
        reference_key="analysis.reference.zero",
    )


def devices_analysis(records: list[dict[str, object]] | None) -> Analysis:
    """O relatório dos periféricos; `records` é None quando a lista não se conseguiu ler."""
    if records is None:
        findings = (Finding("analysis.devices.errors", "analysis.unreadable", Status.UNCHECKED),)
        return Analysis(findings)
    devices = [
        (str(record.get("Name", "")) or "-", code)
        for record in records
        if isinstance(code := record.get("Code"), int)
        and not isinstance(code, bool)
        and code not in (0, _NOT_CONNECTED)
    ]
    if not devices:
        return Analysis(
            (
                Finding(
                    "analysis.devices.errors",
                    "analysis.devices.none",
                    Status.OK,
                    reference_key="analysis.reference.zero",
                ),
            )
        )
    errors = [(name, code) for name, code in devices if code != _DISABLED]
    disabled = len(devices) - len(errors)
    summary = Finding(
        "analysis.devices.errors",
        "analysis.count",
        None if errors else Status.OK,
        {"count": str(len(errors))},
        reference_key="analysis.reference.zero",
    )
    listed = [_device_finding(name, code) for name, code in errors[:_LISTED_DEVICES]]
    hidden = errors[_LISTED_DEVICES:]
    if hidden:
        listed.append(
            Finding(
                "analysis.devices.more",
                "analysis.count",
                Status.PROBLEM,
                {"count": str(len(hidden))},
                reference_key="analysis.reference.zero",
            )
        )
    disabled_rows = (
        [
            Finding(
                "analysis.devices.disabled_count", "analysis.count", values={"count": str(disabled)}
            )
        ]
        if disabled
        else []
    )
    return Analysis(
        grouped([summary, *as_children(listed)], disabled_rows),
        ("analysis.devices.suggestion",) if errors else (),
    )


def analyze_devices(report: Report) -> Outcome:
    report(Step("analysis.devices.step", 0, 0))
    return Outcome(0, 0, analysis=devices_analysis(json_records(run_powershell(_SCRIPT))))
