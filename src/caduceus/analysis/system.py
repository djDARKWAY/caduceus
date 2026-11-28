r"""
Windows e PC

Mostra em que Windows o PC corre e o que o liga: o Windows (edição, versão e compilação, data de
instalação e até quando a Microsoft o atualiza), a placa-mãe, a BIOS e as placas de rede físicas.
Só informa, exceto o suporte do Windows. As datas do fim do suporte vêm do `config`
(`WINDOWS_SUPPORT_END_DATES`), só para o Windows Home e Pro: com outra edição ou uma versão que a
tabela não tem, o suporte fica «não verificado».
"""

from datetime import date, timedelta

from caduceus.analysis.findings import Analysis, Finding, Status, grouped
from caduceus.config import WINDOWS_SUPPORT_END_DATES, WINDOWS_SUPPORT_WARNING_DAYS
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_UNREADABLE = "analysis.unreadable"
_WINDOWS_11_FIRST_BUILD = 22000
# `EditionID` das edições a que a tabela do suporte se aplica (Home e Pro, e as variantes N)
_SUPPORTED_EDITIONS = ("Core", "CoreN", "CoreSingleLanguage", "Professional", "ProfessionalN")
_SCRIPT = """
$os = Get-CimInstance Win32_OperatingSystem
$version = Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion'
$records = @([pscustomobject]@{
  Kind = 'os'; Name = "$($os.Caption)"; Build = [int]$os.BuildNumber
  Version = "$($version.DisplayVersion)"; Edition = "$($version.EditionID)"
  Installed = $os.InstallDate.ToString('yyyy-MM-dd')
})
$board = Get-CimInstance Win32_BaseBoard | Select-Object -First 1
$records += [pscustomobject]@{
  Kind = 'board'; Name = "$($board.Manufacturer)"; Model = "$($board.Product)"
}
$bios = Get-CimInstance Win32_BIOS
$records += [pscustomobject]@{
  Kind = 'bios'; Name = "$($bios.Manufacturer)"; Version = "$($bios.SMBIOSBIOSVersion)"
  Date = if ($bios.ReleaseDate) { $bios.ReleaseDate.ToString('yyyy-MM-dd') } else { '' }
}
$records += @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object {
  [pscustomobject]@{
    Kind = 'network'; Name = "$($_.InterfaceDescription)"; State = "$($_.Status)"
    Speed = "$($_.LinkSpeed)"
  }
})
ConvertTo-Json -InputObject $records -Compress
"""


def _text(record: dict[str, object], key: str) -> str:
    return str(record.get(key, "")).strip() or "-"


def support_finding(record: dict[str, object], today: date) -> Finding:
    """Até quando o Windows recebe atualizações de segurança. Só se sabe para o Home e o Pro, pela
    tabela do `config`; antes do Windows 11 (compilação 22000), a chave é a do Windows 10."""
    label_key = "analysis.system.support"
    build = record.get("Build")
    major = "11" if isinstance(build, int) and build >= _WINDOWS_11_FIRST_BUILD else "10"
    end_text = WINDOWS_SUPPORT_END_DATES.get(f"{major}-{_text(record, 'Version')}")
    if record.get("Edition") not in _SUPPORTED_EDITIONS or end_text is None:
        return Finding(label_key, "analysis.system.support.unknown", Status.UNCHECKED)
    end = date.fromisoformat(end_text)
    values = {"end": end_text, "days": str(WINDOWS_SUPPORT_WARNING_DAYS)}
    if end < today:
        return Finding(
            label_key,
            "analysis.system.support.ended",
            Status.PROBLEM,
            values,
            reason_key="analysis.reason.support_ended",
        )
    if end - today <= timedelta(days=WINDOWS_SUPPORT_WARNING_DAYS):
        return Finding(
            label_key,
            "analysis.system.support.ending",
            Status.ATTENTION,
            values,
            reason_key="analysis.reason.support_ending",
        )
    return Finding(label_key, "analysis.system.support.until", Status.OK, values)


def _windows_findings(record: dict[str, object], today: date) -> list[Finding]:
    values = {
        "name": _text(record, "Name"),
        "version": _text(record, "Version"),
        "build": str(record.get("Build", "-")),
        "date": _text(record, "Installed"),
    }
    return [
        Finding("analysis.system.windows", "analysis.system.windows.result", values=values),
        support_finding(record, today),
        Finding("analysis.system.installed", "analysis.system.date", values=values),
    ]


def _network_finding(record: dict[str, object]) -> Finding:
    connected = record.get("State") == "Up"
    values = {
        "name": _text(record, "Name"),
        "state": _text(record, "State"),
        "speed": _text(record, "Speed") if connected else "-",
    }
    return Finding("analysis.system.network", "analysis.system.network.result", values=values)


def system_analysis(records: list[dict[str, object]] | None, today: date) -> Analysis:
    """O relatório do Windows e do PC; `records` é None quando o Windows não deu os dados."""
    if not records:
        return Analysis((Finding("analysis.system.windows", _UNREADABLE, Status.UNCHECKED),))
    windows: list[Finding] = []
    machine: list[Finding] = []
    network: list[Finding] = []
    for record in records:
        kind = record.get("Kind")
        if kind == "os":
            windows = _windows_findings(record, today)
        elif kind == "board":
            values = {"name": _text(record, "Name"), "model": _text(record, "Model")}
            machine.append(
                Finding("analysis.system.board", "analysis.system.board.result", values=values)
            )
        elif kind == "bios":
            values = {
                "name": _text(record, "Name"),
                "version": _text(record, "Version"),
                "date": _text(record, "Date"),
            }
            machine.append(
                Finding("analysis.system.bios", "analysis.system.bios.result", values=values)
            )
        elif kind == "network":
            network.append(_network_finding(record))
    support_ends = any(
        finding.needs_action
        for finding in windows
        if finding.label_key == "analysis.system.support"
    )
    suggestions = ("analysis.system.suggestion.support",) if support_ends else ()
    return Analysis(grouped(windows, machine, network), suggestions)


def analyze_system(report: Report) -> Outcome:
    report(Step("analysis.system.step", 0, 0))
    records = json_records(run_powershell(_SCRIPT))
    return Outcome(0, 0, analysis=system_analysis(records, date.today()))
