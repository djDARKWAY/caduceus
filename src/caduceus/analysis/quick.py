"""
Análise rápida

Corre em paralelo as verificações rápidas de cada área e resume cada área numa linha: o seu estado
e, se algo pede atenção ou ficou por verificar, a verificação mais grave.
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from caduceus.analysis.findings import NEEDS_ADMIN_RESULT, Analysis, Finding, Status
from caduceus.maintenance.actions import Action, Outcome, Report, Step


def _ignore(_step: Step) -> None:
    """As áreas correm ao mesmo tempo: o progresso mostrado é o das áreas terminadas."""


def area_summary(label_key: str, analysis: Analysis) -> Finding:
    status = analysis.status
    worst = next((f for f in analysis.findings if f.status is status), None)
    if worst is None or status is Status.OK:
        return Finding(label_key, "analysis.quick.ok", status)
    if worst.result_key == NEEDS_ADMIN_RESULT:
        return Finding(label_key, NEEDS_ADMIN_RESULT, status)
    return Finding(label_key, worst.label_key, status, worst.values, reason_key=worst.reason_key)


def analyze_quick(areas: Sequence[tuple[str, Action]]) -> Action:
    """A análise rápida das áreas dadas (chave do nome e ação), pela ordem em que aparecem."""

    def analyze(report: Report) -> Outcome:
        report(Step("analysis.quick.step", 0, len(areas)))
        with ThreadPoolExecutor(max_workers=len(areas)) as pool:
            running = {pool.submit(action, _ignore): key for key, action in areas}
            results: dict[str, Analysis] = {}
            for future in as_completed(running):
                analysis = future.result().analysis
                assert analysis is not None  # as ações das áreas devolvem sempre o relatório
                results[running[future]] = analysis
                report(Step("analysis.quick.step", len(results), len(areas)))
        findings = tuple(area_summary(key, results[key]) for key, _action in areas)
        return Outcome(0, 0, analysis=Analysis(findings, ("analysis.quick.suggestion",)))

    return analyze
