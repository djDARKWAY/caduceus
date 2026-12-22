"""
Reparar a rede

Esvazia a cache de DNS (`ipconfig /flushdns`) ou repõe a rede do Windows (`netsh winsock reset` e
`netsh int ip reset`). A reposição só fica completa depois de reiniciar, apaga os endereços IP e os
DNS definidos à mão, e exige administrador.
"""

from collections.abc import Sequence

from caduceus.analysis.findings import Analysis, Finding, Status
from caduceus.maintenance.actions import Outcome, Report
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.system_tool import run_system_tool


def _run(
    executable: str, arguments: Sequence[str], report: Report, label_key: str, done_key: str
) -> Finding:
    try:
        succeeded = run_system_tool(executable, arguments, report, f"{label_key}.step")
    except OSError:
        succeeded = False
    if succeeded:
        return Finding(label_key, done_key, Status.OK)
    return Finding(label_key, "repair.tool_failed", Status.ATTENTION)


def flush_dns(report: Report) -> Outcome:
    finding = _run("ipconfig.exe", ["/flushdns"], report, "repair.dns_cache", "repair.dns.cleared")
    return Outcome(0, 0, analysis=Analysis((finding,)))


def reset_network(report: Report) -> Outcome:
    if not is_admin():
        return Outcome(0, 0, admin_required=("repair.network",))
    findings = tuple(
        _run("netsh.exe", arguments, report, label_key, "repair.network.restart")
        for label_key, arguments in (
            ("repair.winsock", ("winsock", "reset")),
            ("repair.tcp_ip", ("int", "ip", "reset")),
        )
    )
    return Outcome(0, 0, analysis=Analysis(findings))
