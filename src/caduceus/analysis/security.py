r"""
Segurança e Windows

Lê o estado de cada antivírus que o Centro de Segurança do Windows conhece (`SecurityCenter2`, que
inclui os de terceiros), o da firewall em cada perfil, o Controlo de Conta de Utilizador (UAC), o
Secure Boot (pelo registo, que não exige administrador), o TPM (`Get-Tpm`, que exige), as
atualizações do Windows por instalar (pela pesquisa do próprio Windows Update, que pode demorar),
se há um reinício pendente (as chaves do registo que o Windows Update e a manutenção dos
componentes deixam) e há quanto tempo o PC não reinicia (com o arranque rápido, desligar não conta).
"""

import ctypes
import winreg

from caduceus.analysis.findings import (
    Analysis,
    Finding,
    Status,
    grouped,
    needs_administrator,
    needs_attention,
)
from caduceus.config import UPTIME_ATTENTION_DAYS
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.powershell import json_records, run_powershell

_UNREADABLE = "analysis.unreadable"
_MILLISECONDS_PER_DAY = 24 * 3600 * 1000
_TPM_LABEL = "analysis.security.tpm"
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
_TPM_SCRIPT = """
$tpm = Get-Tpm -ErrorAction Stop
$state = [pscustomobject]@{ Present = [bool]$tpm.TpmPresent; Ready = [bool]$tpm.TpmReady }
ConvertTo-Json -InputObject @($state) -Compress
"""
_UPDATES_SCRIPT = """
$searcher = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Software'").Updates.Count
"""
_RESTART_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
)
_SECURE_BOOT_KEY = r"SYSTEM\CurrentControlSet\Control\SecureBoot\State"
_UAC_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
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
            return Finding(
                label_key,
                "analysis.security.outdated",
                Status.ATTENTION,
                values,
                reference_key="analysis.security.on",
            )
        return Finding(
            label_key,
            "analysis.security.on",
            Status.OK,
            values,
            reference_key="analysis.security.on",
        )
    # Um antivírus desligado só é um problema se nenhum outro protege o PC (o Defender passa a
    # estar desligado quando se instala outro)
    return Finding(
        label_key,
        "setting.off",
        None if another_is_on else Status.PROBLEM,
        values,
        reference_key=None if another_is_on else "analysis.security.on",
    )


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
            Finding(
                "analysis.security.antivirus.label",
                "analysis.security.none",
                Status.PROBLEM,
                reference_key="analysis.security.on",
            )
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
                reference_key="setting.on",
            )
        )
    return findings


def _registry_number(path: str, name: str) -> int | None:
    """Um número do registo da máquina, ou None se a chave ou o valor não existem."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            value = winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None
    return value if isinstance(value, int) else None


def uac_finding(enabled: int | None) -> Finding:
    """O UAC; desligado, os programas mudam o PC sem pedir autorização."""
    label_key = "analysis.security.uac"
    if enabled is None:
        return Finding(label_key, _UNREADABLE, Status.UNCHECKED)
    if enabled:
        return Finding(label_key, "setting.on", Status.OK, reference_key="setting.on")
    return Finding(
        label_key,
        "setting.off",
        Status.PROBLEM,
        reason_key="analysis.reason.uac",
        reference_key="setting.on",
    )


def secure_boot_finding(enabled: int | None) -> Finding:
    """O Secure Boot; sem o valor no registo, o PC não arranca em UEFI ou não o suporta."""
    label_key = "analysis.security.secure_boot"
    if enabled is None:
        return Finding(label_key, "analysis.security.secure_boot.unsupported", Status.UNCHECKED)
    if enabled:
        return Finding(label_key, "setting.on", Status.OK, reference_key="setting.on")
    return Finding(
        label_key,
        "setting.off",
        Status.ATTENTION,
        reason_key="analysis.reason.secure_boot",
        reference_key="setting.on",
    )


def tpm_finding(output: str | None, administrator: bool) -> Finding:
    """O TPM, que o Windows 11 exige; só se lê como administrador."""
    if not administrator:
        return needs_administrator(_TPM_LABEL)
    records = json_records(output)
    if not records:
        return Finding(_TPM_LABEL, _UNREADABLE, Status.UNCHECKED, needs_admin=True)
    present, ready = records[0].get("Present") is True, records[0].get("Ready") is True
    if present and ready:
        return Finding(
            _TPM_LABEL,
            "analysis.security.tpm.ready",
            Status.OK,
            needs_admin=True,
            reference_key="analysis.security.tpm.ready",
        )
    result_key = "analysis.security.tpm.not_ready" if present else "analysis.security.tpm.missing"
    return Finding(
        _TPM_LABEL,
        result_key,
        Status.ATTENTION,
        needs_admin=True,
        reason_key="analysis.reason.tpm",
        reference_key="analysis.security.tpm.ready",
    )


def updates_finding(output: str | None) -> Finding:
    count = output.strip() if output is not None else ""
    if not count.isdigit():
        return Finding("analysis.security.updates", _UNREADABLE, Status.UNCHECKED)
    status = Status.ATTENTION if int(count) else Status.OK
    return Finding(
        "analysis.security.updates",
        "analysis.count",
        status,
        {"count": count},
        reference_key="analysis.reference.zero",
    )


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
        return Finding(
            "analysis.security.restart",
            "analysis.yes",
            Status.ATTENTION,
            reason_key="analysis.reason.restart",
            reference_key="analysis.no",
        )
    return Finding(
        "analysis.security.restart", "analysis.no", Status.OK, reference_key="analysis.no"
    )


def uptime_finding(days: int) -> Finding:
    status = Status.ATTENTION if days >= UPTIME_ATTENTION_DAYS else Status.OK
    return Finding(
        "analysis.security.uptime",
        "analysis.days",
        status,
        {"days": str(days), "limit": str(UPTIME_ATTENTION_DAYS)},
        reason_key="analysis.reason.uptime",
        reference_key="analysis.reference.attention_days",
    )


def security_suggestions(
    protection: list[Finding], updates: list[Finding], restart: list[Finding]
) -> tuple[str, ...]:
    suggestions: list[str] = []
    if any(finding.status is Status.PROBLEM for finding in protection):
        suggestions.append("analysis.security.suggestion.protection")
    for label_key, suggestion in (
        ("analysis.security.secure_boot", "analysis.security.suggestion.secure_boot"),
        (_TPM_LABEL, "analysis.security.suggestion.tpm"),
    ):
        if any(f.label_key == label_key and f.needs_action for f in protection):
            suggestions.append(suggestion)
    if needs_attention(updates):
        suggestions.append("analysis.security.suggestion.updates")
    if needs_attention(restart):
        suggestions.append("analysis.security.suggestion.restart")
    return tuple(suggestions)


def analyze_security(report: Report) -> Outcome:
    return _analyze(report, search_updates=True)


def analyze_security_quick(report: Report) -> Outcome:
    """Sem a pesquisa de atualizações, que pergunta ao Windows Update e pode demorar um minuto."""
    return _analyze(report, search_updates=False)


def _analyze(report: Report, search_updates: bool) -> Outcome:
    report(Step("analysis.security.step", 0, 0))
    administrator = is_admin()
    protection = [
        *antivirus_findings(run_powershell(_ANTIVIRUS_SCRIPT)),
        *firewall_findings(run_powershell(_FIREWALL_SCRIPT)),
    ]
    platform = [
        uac_finding(_registry_number(_UAC_KEY, "EnableLUA")),
        secure_boot_finding(_registry_number(_SECURE_BOOT_KEY, "UEFISecureBootEnabled")),
        tpm_finding(run_powershell(_TPM_SCRIPT) if administrator else None, administrator),
    ]
    updates: list[Finding] = []
    if search_updates:
        report(Step("analysis.security.updates.step", 0, 0))
        updates = [updates_finding(run_powershell(_UPDATES_SCRIPT))]
    restart = [
        restart_finding(_restart_pending()),
        uptime_finding(int(_tick_count()) // _MILLISECONDS_PER_DAY),
    ]
    findings = grouped(protection, platform, [*updates, *restart])
    suggestions = security_suggestions([*protection, *platform], updates, restart)
    return Outcome(0, 0, analysis=Analysis(findings, suggestions))
