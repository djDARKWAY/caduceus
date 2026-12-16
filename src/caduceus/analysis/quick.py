"""
Análise rápida

Corre em paralelo as verificações rápidas de cada área e resume cada área numa linha: o seu estado
e, se algo pede atenção ou ficou por verificar, a verificação mais grave.
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from caduceus.analysis.findings import Analysis, area_summary
from caduceus.maintenance.actions import Action, Outcome, Report, Step


def _ignore(_step: Step) -> None:
    """As áreas correm ao mesmo tempo: o progresso mostrado é o das áreas terminadas."""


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
        ordered = tuple((key, results[key]) for key, _action in areas)
        findings = tuple(area_summary(key, analysis) for key, analysis in ordered)
        suggestions = ("analysis.quick.suggestion",)
        return Outcome(0, 0, analysis=Analysis(findings, suggestions, ordered))

    return analyze
