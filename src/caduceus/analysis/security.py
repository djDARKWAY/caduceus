r"""
Segurança e Windows

Lê o estado de cada antivírus que o Centro de Segurança do Windows conhece (`SecurityCenter2`, que
inclui os de terceiros), o da firewall em cada perfil, as atualizações do Windows por instalar
(pela pesquisa do próprio Windows Update, que pode demorar), se há um reinício pendente (as chaves
do registo que o Windows Update e a manutenção dos componentes deixam) e há quanto tempo o PC não
reinicia (com o arranque rápido, desligar não conta).
"""

import ctypes
import winreg

from caduceus.analysis.findings import Analysis, Finding, Status, needs_attention
from caduceus.config import UPTIME_ATTENTION_DAYS
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_UNREADABLE = "analysis.unreadable"
_MILLISECONDS_PER_DAY = 24 * 3600 * 1000
_ANTIVIRUS_SCRIPT = """
$products = Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct |
  ForEach-Object { [pscustomobject]@{ Name = "$($_.displayName)"; State = [int]$_.productState } }
ConvertTo-Json -InputObject @($products) -Compress
"""
_FIREWALL_SCRIPT = """
$profiles = Get-NetFirewallProfile |
  ForEach-Object { [pscustomobject]@{ Name = "$($_.Name)"; Enabled = "$($_.Enabled)" } }
ConvertTo-Json -InputObject @($profiles) -Compress
"""
_UPDATES_SCRIPT = """
$searcher = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Software'").Updates.Count
"""
_RESTART_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
)
# No `productState`, o segundo byte diz se o antivírus está ligado (0x10) e o primeiro se as
# definições estão em dia (0x00)
_PRODUCT_ON = 0x10
_DEFINITIONS_OUTDATED = 0xFF

_tick_count = ctypes.WinDLL("kernel32").GetTickCount64
_tick_count.restype = ctypes.c_ulonglong


def _is_on(state: int) -> bool:
    return bool((state >> 8) & _PRODUCT_ON)


def _antivirus_finding(name: str, state: int, another_is_on: bool) -> Finding:
    label_key, values = "analysis.security.antivirus", {"name": name}
    if _is_on(state):
        if state & _DEFINITIONS_OUTDATED:
            return Finding(label_key, "analysis.security.outdated", Status.ATTENTION, values)
        return Finding(label_key, "analysis.security.on", Status.OK, values)
    # Um antivírus desligado só é um problema se nenhum outro protege o PC (o Defender passa a
    # estar desligado quando se instala outro)
    return Finding(label_key, "setting.off", None if another_is_on else Status.PROBLEM, values)


def antivirus_findings(output: str | None) -> list[Finding]:
    records = json_records(output)
    if records is None:
        return [Finding("analysis.security.antivirus.label", _UNREADABLE, Status.UNCHECKED)]
    products = [
        (str(record.get("Name", "")) or "-", state)
        for record in records
        if isinstance(state := record.get("State"), int)
    ]
    if not products:
        return [
            Finding("analysis.security.antivirus.label", "analysis.security.none", Status.PROBLEM)
        ]
    any_on = any(_is_on(state) for _name, state in products)
    return [_antivirus_finding(name, state, any_on) for name, state in products]


def firewall_findings(output: str | None) -> list[Finding]:
    records = json_records(output)
    if not records:
        return [Finding("analysis.security.firewall.label", _UNREADABLE, Status.UNCHECKED)]
    findings: list[Finding] = []
    for record in records:
        on = str(record.get("Enabled", "")) == "True"
        findings.append(
            Finding(
                "analysis.security.firewall",
                "setting.on" if on else "setting.off",
                Status.OK if on else Status.PROBLEM,
                {"profile": str(record.get("Name", "")) or "-"},
            )
        )
    return findings


def updates_finding(output: str | None) -> Finding:
    count = output.strip() if output is not None else ""
    if not count.isdigit():
        return Finding("analysis.security.updates", _UNREADABLE, Status.UNCHECKED)
    status = Status.ATTENTION if int(count) else Status.OK
    return Finding("analysis.security.updates", "analysis.count", status, {"count": count})


def _restart_pending() -> bool:
    for path in _RESTART_KEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path):
                return True
        except FileNotFoundError:
            continue
    return False


def restart_finding(pending: bool) -> Finding:
    if pending:
        return Finding("analysis.security.restart", "analysis.yes", Status.ATTENTION)
    return Finding("analysis.security.restart", "analysis.no", Status.OK)


def uptime_finding(days: int) -> Finding:
    status = Status.ATTENTION if days >= UPTIME_ATTENTION_DAYS else Status.OK
    return Finding("analysis.security.uptime", "analysis.days", status, {"days": str(days)})


def security_suggestions(
    protection: list[Finding], updates: Finding, restart: list[Finding]
) -> tuple[str, ...]:
    suggestions: list[str] = []
    if any(finding.status is Status.PROBLEM for finding in protection):
        suggestions.append("analysis.security.suggestion.protection")
    if updates.status is Status.ATTENTION:
        suggestions.append("analysis.security.suggestion.updates")
    if needs_attention(restart):
        suggestions.append("analysis.security.suggestion.restart")
    return tuple(suggestions)


def analyze_security(report: Report) -> Outcome:
    report(Step("analysis.security.step", 0, 0))
    protection = [
        *antivirus_findings(run_powershell(_ANTIVIRUS_SCRIPT)),
        *firewall_findings(run_powershell(_FIREWALL_SCRIPT)),
    ]
    report(Step("analysis.security.updates.step", 0, 0))
    updates = updates_finding(run_powershell(_UPDATES_SCRIPT))
    restart = [
        restart_finding(_restart_pending()),
        uptime_finding(int(_tick_count()) // _MILLISECONDS_PER_DAY),
    ]
    findings = (*protection, updates, *restart)
    suggestions = security_suggestions(protection, updates, restart)
    return Outcome(0, 0, analysis=Analysis(findings, suggestions))
