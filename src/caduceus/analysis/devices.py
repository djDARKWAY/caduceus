"""
Periféricos

Procura os dispositivos com erro, pelo código de erro que o Windows lhes dá
(`Win32_PnPEntity.ConfigManagerErrorCode`, o mesmo do Gestor de Dispositivos). Os desligados à mão
pelo utilizador só se mostram, e os que não estão ligados ao PC ficam de fora.
"""

from caduceus.analysis.findings import Analysis, Finding, Status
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
    if code == _DISABLED:
        return Finding(
            "analysis.devices.device", "analysis.devices.disabled", values={"name": name}
        )
    return Finding(
        "analysis.devices.device",
        "analysis.devices.error",
        Status.PROBLEM,
        {"name": name, "code": str(code)},
    )


def devices_analysis(records: list[dict[str, object]] | None) -> Analysis:
    """O relatório dos periféricos; `records` é None quando a lista não se conseguiu ler."""
    if records is None:
        findings = (Finding("analysis.devices.errors", "analysis.unreadable", Status.UNCHECKED),)
        return Analysis(findings)
    devices = [
        (str(record.get("Name", "")) or "-", code)
        for record in records
        if isinstance(code := record.get("Code"), int) and code != _NOT_CONNECTED
    ]
    if not devices:
        return Analysis((Finding("analysis.devices.errors", "analysis.devices.none", Status.OK),))
    listed = [_device_finding(name, code) for name, code in devices[:_LISTED_DEVICES]]
    hidden = devices[_LISTED_DEVICES:]
    if hidden:
        listed.append(
            Finding(
                "analysis.devices.more",
                "analysis.count",
                Status.PROBLEM if any(code != _DISABLED for _name, code in hidden) else None,
                {"count": str(len(hidden))},
            )
        )
    errors = any(code != _DISABLED for _name, code in devices)
    return Analysis(tuple(listed), ("analysis.devices.suggestion",) if errors else ())


def analyze_devices(report: Report) -> Outcome:
    report(Step("analysis.devices.step", 0, 0))
    return Outcome(0, 0, analysis=devices_analysis(json_records(run_powershell(_SCRIPT))))
