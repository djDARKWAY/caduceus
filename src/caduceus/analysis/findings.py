"""
Resultados da análise

Os tipos com que cada área da Análise do PC descreve o que encontrou: o estado de uma verificação,
a verificação (`Finding`) e o relatório da área (`Analysis`). Só dados.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum


class Status(Enum):
    """O estado de uma verificação; o valor é a chave do texto."""

    IGNORED = "analysis.status.ignored"
    OK = "analysis.status.ok"
    UNCHECKED = "analysis.status.unchecked"
    ATTENTION = "analysis.status.attention"
    PROBLEM = "analysis.status.problem"


# Do menos ao mais grave: uma leitura que falhou nunca passa por OK
_SEVERITY = (Status.IGNORED, Status.OK, Status.UNCHECKED, Status.ATTENTION, Status.PROBLEM)
_NEEDS_ACTION = (Status.ATTENTION, Status.PROBLEM)
NEEDS_ADMIN_RESULT = "analysis.needs_admin"
# O que distingue dois avisos com o mesmo nome de verificação. O `last` é a data da última
# ocorrência: um aviso ignorado volta a aparecer quando acontece outra vez
_IDENTITY_VALUES = ("name", "drive", "profile", "last")


# `values` completam os textos do nome, do resultado e do motivo (um número é um tamanho em bytes).
# `needs_admin` marca a verificação que só se lê como administrador (sem ele, o estado é
# `UNCHECKED`). `reason_key` é o texto que explica porque pede atenção (o limiar, por exemplo), e só
# se mostra quando o estado é `ATTENTION` ou `PROBLEM`. `child` é a linha que detalha a de cima
# (aparece recuada), e `starts_group` a que abre um grupo (aparece separada das anteriores).
@dataclass(frozen=True)
class Finding:
    label_key: str
    result_key: str
    status: Status | None = None  # None quando a linha só informa
    values: Mapping[str, int | str] = field(default_factory=dict)
    needs_admin: bool = False
    reason_key: str | None = None
    child: bool = False
    starts_group: bool = False
    reference_key: str | None = None
    summary_check_key: str | None = None

    @property
    def needs_action(self) -> bool:
        return self.status in _NEEDS_ACTION

    @property
    def warning_id(self) -> str:
        identity = [str(self.values.get(name, "")) for name in _IDENTITY_VALUES]
        return "|".join([self.label_key, *identity])


@dataclass(frozen=True)
class Analysis:
    findings: tuple[Finding, ...]
    suggestion_keys: tuple[str, ...] = ()
    # Nos relatórios que resumem várias áreas, o relatório de cada uma, pela chave do nome
    areas: tuple[tuple[str, "Analysis"], ...] = ()
    # O que o relatório só conta e não mostra (cada programa de arranque), para dizer o que mudou
    tracked: tuple[Finding, ...] = ()
    detailed: bool = False

    @property
    def status(self) -> Status:
        """O estado mais grave das verificações, ou OK se nenhuma tem estado."""
        statuses = [finding.status for finding in self.findings if finding.status is not None]
        return max(statuses, key=_SEVERITY.index, default=Status.OK)


def grouped(*groups: Sequence[Finding]) -> tuple[Finding, ...]:
    """As verificações de vários grupos, em ordem, com a primeira de cada grupo (menos do primeiro)
    marcada como início de grupo. Os grupos vazios não contam."""
    findings: list[Finding] = []
    for group in groups:
        if not group:
            continue
        first, *rest = group
        findings += [replace(first, starts_group=bool(findings)), *rest]
    return tuple(findings)


def as_children(findings: Sequence[Finding]) -> list[Finding]:
    return [replace(finding, child=True) for finding in findings]


def needs_attention(findings: tuple[Finding, ...] | list[Finding]) -> bool:
    return any(finding.needs_action for finding in findings)


def needs_administrator(label_key: str) -> Finding:
    """A linha de uma verificação que só se lê como administrador, quando ele falta."""
    return Finding(label_key, NEEDS_ADMIN_RESULT, Status.UNCHECKED, needs_admin=True)


def area_summary(label_key: str, analysis: Analysis) -> Finding:
    """Resume a área com o resultado e a referência da verificação mais grave."""
    status = analysis.status
    worst = next((f for f in analysis.findings if f.status is status), None)
    if status is Status.IGNORED:
        return Finding(label_key, "analysis.ignored", status)
    if worst is None:
        return Finding(label_key, "analysis.quick.information")
    return Finding(
        label_key,
        worst.result_key,
        status,
        worst.values,
        reason_key=worst.reason_key,
        reference_key=worst.reference_key,
        summary_check_key=worst.label_key,
    )


def report_rows(analysis: Analysis) -> tuple[tuple[str | None, Finding], ...]:
    """Ordena por gravidade, mantendo cada verificação junto das suas linhas de detalhe."""
    areas = analysis.areas if analysis.detailed else ((None, analysis),)
    blocks: list[list[tuple[str | None, Finding]]] = []
    for area, report in areas:
        for finding in report.findings:
            if not finding.child or not blocks or blocks[-1][0][0] != area:
                blocks.append([])
            blocks[-1].append((area, finding))

    def severity(row: tuple[str | None, Finding]) -> int:
        status = row[1].status
        return _SEVERITY.index(status) if status is not None else -1

    ordered = sorted(blocks, key=lambda block: max(map(severity, block)), reverse=True)
    return tuple(
        row
        for block in ordered
        for row in (block[0], *sorted(block[1:], key=severity, reverse=True))
    )


def with_ignored(analysis: Analysis, ignored: frozenset[str]) -> Analysis:
    """O relatório tal como se mostra: os avisos ignorados deixam de pedir atenção, e sem nenhum por
    ver não há sugestões a fazer."""
    if analysis.areas:
        areas = tuple((key, with_ignored(area, ignored)) for key, area in analysis.areas)
        summaries = tuple(area_summary(key, area) for key, area in areas)
        return replace(analysis, findings=summaries, areas=areas)
    findings = tuple(
        replace(f, status=Status.IGNORED) if f.needs_action and f.warning_id in ignored else f
        for f in analysis.findings
    )
    suggestions = analysis.suggestion_keys if needs_attention(findings) else ()
    return replace(analysis, findings=findings, suggestion_keys=suggestions)


def warnings_of(analysis: Analysis) -> list[tuple[str | None, Finding]]:
    """Os avisos do relatório, cada um com a chave da área a que pertence (se o relatório tem
    áreas)."""
    warnings: list[tuple[str | None, Finding]]
    if analysis.areas:
        warnings = [(key, f) for key, area in analysis.areas for _key, f in warnings_of(area)]
    else:
        warnings = [(None, f) for f in analysis.findings if f.needs_action]
    return sorted(warnings, key=lambda row: row[1].status is Status.PROBLEM, reverse=True)
