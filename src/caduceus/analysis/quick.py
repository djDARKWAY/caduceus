"""
Análise rápida e total

Corre em paralelo as áreas selecionadas. O relatório rápido resume cada área e o total conserva
todas as verificações de cada uma.
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, wait

from caduceus.analysis.findings import Analysis, area_summary
from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.cancellation import checkpoint

_POLL_SECONDS = 0.1


def _ignore(_step: Step) -> None:
    """As áreas correm ao mesmo tempo: o progresso mostrado é o das áreas terminadas."""


def analyze_quick(areas: Sequence[tuple[str, Action]], *, detailed: bool = False) -> Action:
    """Corre as áreas dadas e conserva os relatórios para a apresentação rápida ou total."""

    def analyze(report: Report) -> Outcome:
        report(Step("analysis.quick.step", 0, len(areas)))
        with ThreadPoolExecutor(max_workers=len(areas)) as pool:
            running = {pool.submit(action, _ignore): key for key, action in areas}
            results: dict[str, Analysis] = {}
            pending = set(running)
            while pending:
                done, pending = wait(pending, timeout=_POLL_SECONDS)
                checkpoint()
                for future in done:
                    analysis = future.result().analysis
                    assert analysis is not None  # as ações das áreas devolvem sempre o relatório
                    results[running[future]] = analysis
                    report(Step("analysis.quick.step", len(results), len(areas)))
        ordered = tuple((key, results[key]) for key, _action in areas)
        findings = tuple(area_summary(key, analysis) for key, analysis in ordered)
        suggestions = ("analysis.quick.suggestion",)
        return Outcome(0, 0, analysis=Analysis(findings, suggestions, ordered, detailed=detailed))

    return analyze
