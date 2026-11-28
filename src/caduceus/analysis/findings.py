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
_NEEDS_ACTION = (Status.ATTENTION, Status.PROBLEM)
NEEDS_ADMIN_RESULT = "analysis.needs_admin"


# `values` completam os textos do nome, do resultado e do motivo (um número é um tamanho em bytes).
# `needs_admin` marca a verificação que só se lê como administrador (sem ele, o estado é
# `UNCHECKED`). `reason_key` é o texto que explica porque pede atenção (o limiar, por exemplo), e só
# se mostra quando o estado é `ATTENTION` ou `PROBLEM`.
@dataclass(frozen=True)
class Finding:
    label_key: str
    result_key: str
    status: Status | None = None  # None quando a linha só informa
    values: Mapping[str, int | str] = field(default_factory=dict)
    needs_admin: bool = False
    reason_key: str | None = None

    @property
    def needs_action(self) -> bool:
        return self.status in _NEEDS_ACTION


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
    return any(finding.needs_action for finding in findings)


def needs_administrator(label_key: str) -> Finding:
    """A linha de uma verificação que só se lê como administrador, quando ele falta."""
    return Finding(label_key, NEEDS_ADMIN_RESULT, Status.UNCHECKED, needs_admin=True)
