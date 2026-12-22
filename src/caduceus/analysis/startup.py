"""
Arranque

Conta os programas e serviços que arrancam com o Windows (os que estão ligados), quantos têm
impacto alto (pela memória que usam agora, como na tabela dos programas de arranque) e as tarefas
agendadas de arranque, e lê o plano de energia ativo.
"""

from collections.abc import Sequence

from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped
from caduceus.config import STARTUP_HIGH_IMPACT_MB, STARTUP_MANY_PROGRAMS
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.performance.power_plan import active_plan
from caduceus.maintenance.performance.scheduled_tasks import list_scheduled_tasks
from caduceus.maintenance.performance.startup_programs import (
    StartupEntry,
    StartupSource,
    impact_of,
    is_enabled,
    list_startup_entries,
)

_TOP_HIGH_IMPACT = 3


def startup_analysis(enabled: Sequence[StartupEntry], tasks: int, plan_key: str) -> Analysis:
    """O relatório do arranque: os programas ligados, as tarefas ligadas e o plano de energia."""
    high = sorted(
        (entry for entry in enabled if impact_of(entry.memory_bytes) == "high"),
        key=lambda entry: -(entry.memory_bytes or 0),
    )
    many = len(enabled) >= STARTUP_MANY_PROGRAMS
    services = sum(entry.source is StartupSource.SERVICE for entry in enabled)
    programs = [
        Finding(
            "analysis.startup.programs",
            "analysis.startup.programs.result",
            Status.ATTENTION if many else Status.OK,
            {
                "count": str(len(enabled)),
                "limit": str(STARTUP_MANY_PROGRAMS),
                "programs": str(len(enabled) - services),
                "services": str(services),
            },
            reason_key="analysis.reason.startup_many",
            reference_key="analysis.reference.attention_count",
        ),
        Finding(
            "analysis.startup.high",
            "analysis.count",
            Status.ATTENTION if high else Status.OK,
            {
                "count": str(len(high)),
                "limit": str(STARTUP_HIGH_IMPACT_MB),
                "threshold": STARTUP_HIGH_IMPACT_MB * 1024**2,
            },
            reason_key="analysis.reason.startup_high",
            reference_key="analysis.reference.high_memory",
        ),
        *as_children(
            [
                Finding(
                    "analysis.startup.high_item",
                    "analysis.size",
                    values={"name": entry.label, "size": entry.memory_bytes or 0},
                )
                for entry in high[:_TOP_HIGH_IMPACT]
            ]
        ),
    ]
    others = [
        Finding("analysis.startup.tasks", "analysis.count", values={"count": str(tasks)}),
        Finding("analysis.startup.power_plan", plan_key),
    ]
    findings = grouped(programs, others)
    suggestions = ("analysis.startup.suggestion",) if many or high else ()
    entries = tuple(
        Finding("analysis.startup.entry", "setting.on", values={"name": entry.label})
        for entry in enabled
    )
    return Analysis(findings, suggestions, tracked=entries)


def analyze_startup(report: Report) -> Outcome:
    report(Step("analysis.startup.step", 0, 0))
    enabled = [entry for entry in list_startup_entries() if is_enabled(entry)]
    tasks = sum(task.enabled for task in list_scheduled_tasks())
    return Outcome(0, 0, analysis=startup_analysis(enabled, tasks, active_plan()))
