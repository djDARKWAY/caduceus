"""
Programas

Conta as aplicações com versão nova (pelo winget, como no menu das atualizações) e as entradas de
programas já apagados à mão (sem desinstalador nem pasta), e mostra os programas que dizem ocupar
mais espaço.
"""

from caduceus.analysis.findings import Analysis, Finding, Status, grouped
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.apps.installed_programs import InstalledProgram, list_installed_programs
from caduceus.maintenance.apps.winget_upgrades import UpgradableApp, list_upgradable

_TOP_PROGRAMS = 3


def _updates_finding(upgrades: list[UpgradableApp] | None) -> Finding:
    if upgrades is None:
        return Finding("analysis.programs.updates", "analysis.programs.no_winget", Status.UNCHECKED)
    return Finding(
        "analysis.programs.updates",
        "analysis.count",
        Status.ATTENTION if upgrades else Status.OK,
        {"count": str(len(upgrades))},
    )


def programs_analysis(
    upgrades: list[UpgradableApp] | None, programs: list[InstalledProgram]
) -> Analysis:
    """O relatório dos programas; `upgrades` é None quando o winget não respondeu."""
    leftovers = sum(program.has_missing_uninstaller for program in programs)
    sized = [program for program in programs if program.size_bytes]
    largest = sorted(sized, key=lambda program: -(program.size_bytes or 0))[:_TOP_PROGRAMS]
    status = [
        _updates_finding(upgrades),
        Finding(
            "analysis.programs.leftovers",
            "analysis.count",
            Status.ATTENTION if leftovers else Status.OK,
            {"count": str(leftovers)},
        ),
    ]
    sizes = [
        Finding(
            "analysis.programs.largest",
            "analysis.size",
            values={"name": program.name, "size": program.size_bytes or 0},
        )
        for program in largest
    ]
    findings = grouped(status, sizes)
    suggestions = (
        *(("analysis.programs.suggestion.updates",) if upgrades else ()),
        *(("analysis.programs.suggestion.leftovers",) if leftovers else ()),
    )
    return Analysis(findings, suggestions)


def analyze_programs(report: Report) -> Outcome:
    report(Step("analysis.programs.step", 0, 0))
    analysis = programs_analysis(list_upgradable(), list_installed_programs())
    return Outcome(0, 0, analysis=analysis)
