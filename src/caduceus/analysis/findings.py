"""
Resultados da análise

Os tipos com que cada área da Análise do PC descreve o que encontrou: o estado de uma verificação,
a verificação (`Finding`) e o relatório da área (`Analysis`). Só dados.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum


class Status(Enum):
    """O estado de uma verificação; o valor é a chave do texto."""

    OK = "analysis.status.ok"
    UNCHECKED = "analysis.status.unchecked"
    ATTENTION = "analysis.status.attention"
    PROBLEM = "analysis.status.problem"


# Do menos ao mais grave: uma leitura que falhou nunca passa por OK
_SEVERITY = (Status.OK, Status.UNCHECKED, Status.ATTENTION, Status.PROBLEM)


@dataclass(frozen=True)
class Finding:
    """Uma linha do relatório: o que se verificou, o resultado e o estado (None quando só informa).
    Os valores completam os dois textos; um número é um tamanho em bytes."""

    label_key: str
    result_key: str
    status: Status | None = None
    values: Mapping[str, int | str] = field(default_factory=dict)


@dataclass(frozen=True)
class Analysis:
    findings: tuple[Finding, ...]
    suggestion_keys: tuple[str, ...] = ()

    @property
    def status(self) -> Status:
        """O estado mais grave das verificações, ou OK se nenhuma tem estado."""
        statuses = [finding.status for finding in self.findings if finding.status is not None]
        return max(statuses, key=_SEVERITY.index, default=Status.OK)


def needs_attention(findings: tuple[Finding, ...] | list[Finding]) -> bool:
    return any(finding.status in (Status.ATTENTION, Status.PROBLEM) for finding in findings)
