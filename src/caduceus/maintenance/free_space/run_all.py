"""
Correr todas as limpezas

Junta várias ações numa só: corre-as uma a seguir à outra e devolve um resultado com uma linha por
ação. A barra de progresso é a da sequência inteira, e cada ação preenche a sua parte.
"""

from collections.abc import Sequence
from dataclasses import replace
from time import monotonic

from caduceus.maintenance.actions import Action, Outcome, Report, Row, Step

_STAGE_SIZE = 1000  # resolução da barra: cada ação ocupa 1000 passos dos que a barra tem


def _within_stage(report: Report, index: int, count: int) -> Report:
    def scaled(step: Step) -> None:
        inside = step.done * _STAGE_SIZE // step.total if step.total else 0
        report(replace(step, done=index * _STAGE_SIZE + inside, total=count * _STAGE_SIZE))

    return scaled


def _summary(label_key: str, needs_admin: bool, outcome: Outcome) -> Row:
    items = outcome.items if outcome.items_counted else None
    return Row(label_key, items, outcome.bytes_freed, needs_admin=needs_admin)


def run_all(stages: Sequence[tuple[str, bool, Action]]) -> Action:
    """Cada etapa é (chave do nome, exige administrador, ação)."""

    def run(report: Report) -> Outcome:
        outcomes: list[tuple[str, bool, Outcome]] = []
        durations: list[tuple[str, float]] = []
        failures: list[str] = []
        for index, (label_key, needs_admin, action) in enumerate(stages):
            started = monotonic()
            outcome = action(_within_stage(report, index, len(stages)))
            if outcome.notice is None and not outcome.admin_required:
                durations.append((label_key, monotonic() - started))
            outcomes.append((label_key, needs_admin, outcome))
            failures.extend(outcome.failures)
            if outcome.notice:
                failures.append(outcome.notice)
        return Outcome(
            items=sum(outcome.items for _, _, outcome in outcomes),
            bytes_freed=sum(outcome.bytes_freed for _, _, outcome in outcomes),
            failures=tuple(failures),
            admin_required=tuple(
                place for _, _, outcome in outcomes for place in outcome.admin_required
            ),
            rows=tuple(_summary(*stage) for stage in outcomes),
            durations=tuple(durations),
        )

    return run
