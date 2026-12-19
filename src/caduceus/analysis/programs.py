"""
Programas

Conta as aplicações com versão nova e as entradas de programas já apagados à mão.
"""

from caduceus.analysis.findings import Analysis, Finding, Status
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.apps.installed_programs import InstalledProgram, list_installed_programs
from caduceus.maintenance.apps.winget_upgrades import UpgradableApp, list_upgradable


def _updates_finding(upgrades: list[UpgradableApp] | None) -> Finding:
    if upgrades is None:
        return Finding("analysis.programs.updates", "analysis.programs.no_winget", Status.UNCHECKED)
    return Finding(
        "analysis.programs.updates",
        "analysis.count",
        Status.ATTENTION if upgrades else Status.OK,
        {"count": str(len(upgrades))},
        reference_key="analysis.reference.zero",
    )


def programs_analysis(
    upgrades: list[UpgradableApp] | None, programs: list[InstalledProgram]
) -> Analysis:
    """O relatório dos programas; `upgrades` é None quando o winget não respondeu."""
    leftovers = sum(program.has_missing_uninstaller for program in programs)
    status = [
        _updates_finding(upgrades),
        Finding(
            "analysis.programs.leftovers",
            "analysis.count",
            Status.ATTENTION if leftovers else Status.OK,
            {"count": str(leftovers)},
            reference_key="analysis.reference.zero",
        ),
    ]
    suggestions = (
        *(("analysis.programs.suggestion.updates",) if upgrades else ()),
        *(("analysis.programs.suggestion.leftovers",) if leftovers else ()),
    )
    return Analysis(tuple(status), suggestions)


def analyze_programs(report: Report) -> Outcome:
    report(Step("analysis.programs.step", 0, 0))
    analysis = programs_analysis(list_upgradable(), list_installed_programs())
    return Outcome(0, 0, analysis=analysis)
