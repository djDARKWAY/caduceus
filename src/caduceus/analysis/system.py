r"""
Windows

Mostra o Windows: edição, versão, compilação, data de instalação e fim do suporte.
Só informa, exceto o suporte do Windows. As datas do fim do suporte vêm do `config`
(`WINDOWS_SUPPORT_END_DATES`), só para o Windows Home e Pro: com outra edição ou uma versão que a
tabela não tem, o suporte fica «não verificado».
"""

from datetime import date, timedelta

from caduceus.analysis.findings import Analysis, Finding, Status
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
            reference_key="analysis.reference.support",
        )
    if end - today <= timedelta(days=WINDOWS_SUPPORT_WARNING_DAYS):
        return Finding(
            label_key,
            "analysis.system.support.ending",
            Status.ATTENTION,
            values,
            reason_key="analysis.reason.support_ending",
            reference_key="analysis.reference.support",
        )
    return Finding(
        label_key,
        "analysis.system.support.until",
        Status.OK,
        values,
        reference_key="analysis.reference.support",
    )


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


def system_analysis(records: list[dict[str, object]] | None, today: date) -> Analysis:
    """O relatório do Windows e do PC; `records` é None quando o Windows não deu os dados."""
    os_record = next((record for record in records or () if record.get("Kind") == "os"), None)
    if os_record is None:
        return Analysis((Finding("analysis.system.windows", _UNREADABLE, Status.UNCHECKED),))
    windows = _windows_findings(os_record, today)
    support_ends = any(
        finding.needs_action
        for finding in windows
        if finding.label_key == "analysis.system.support"
    )
    suggestions = ("analysis.system.suggestion.support",) if support_ends else ()
    return Analysis(tuple(windows), suggestions)


def analyze_system(report: Report) -> Outcome:
    report(Step("analysis.system.step", 0, 0))
    records = json_records(run_powershell(_SCRIPT))
    return Outcome(0, 0, analysis=system_analysis(records, date.today()))
