"""
Relatório

Passa um relatório da Análise do PC a linhas de texto, para o comparar com o anterior, e a uma
página HTML, para o guardar. A página não depende de nada de fora: abre sem Internet e não tem
scripts.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime
from html import escape

from caduceus import __version__
from caduceus.analysis.findings import Analysis, Finding, Status, report_rows
from caduceus.analysis.history import VOLATILE_CHECKS, Comparison, ReportRow
from caduceus.config import DEFAULT_LANGUAGE
from caduceus.ui.i18n import Texts
from caduceus.ui.render import NOT_COUNTED, analysis_text

_UNREADABLE = "analysis.unreadable"
# O que distingue duas linhas com o mesmo nome de verificação
_IDENTITY_VALUES = ("name", "drive", "profile", "slot", "number", "back")
_STATUS_CLASSES = {status.value: status.name.lower() for status in Status}
_STYLE = """
body { font: 15px/1.5 "Segoe UI", sans-serif; max-width: 1100px; margin: 2rem auto; padding: 0 1rem;
  color: #1c2430; background: #fff; }
h1 { margin-bottom: 0; } h2 { margin-top: 2rem; } .meta { color: #5b6675; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; vertical-align: top; padding: .4rem .8rem .4rem 0;
  border-bottom: 1px solid #dde2e8; overflow-wrap: anywhere; }
.child { padding-left: 1.5rem; } .status { font-weight: 600; white-space: nowrap; }
.ok { color: #1a7f37; } .attention { color: #9a6700; } .problem { color: #c62828; }
.unchecked, .ignored { color: #5b6675; }
"""


def _areas(title_key: str, analysis: Analysis) -> tuple[tuple[str, Analysis], ...]:
    return analysis.areas or ((title_key, analysis),)


def _row(texts: Texts, area_key: str, finding: Finding) -> ReportRow:
    names = [str(finding.values.get(name, "")) for name in _IDENTITY_VALUES]
    return ReportRow(
        identity="|".join([area_key, finding.label_key, *names]),
        area=texts[area_key],
        check=analysis_text(texts, finding.label_key, finding.values),
        result=analysis_text(texts, finding.result_key, finding.values),
        status=finding.status.value if finding.status is not None else "",
        volatile=finding.label_key in VOLATILE_CHECKS,
        needs_admin=finding.needs_admin,
        unreadable=finding.result_key == _UNREADABLE,
    )


def comparable_rows(texts: Texts, title_key: str, analysis: Analysis) -> tuple[ReportRow, ...]:
    """As linhas do relatório, com os nomes que ele só conta (os programas de arranque)."""
    rows: list[ReportRow] = []
    seen: Counter[str] = Counter()
    for area_key, area in _areas(title_key, analysis):
        for finding in (*area.findings, *area.tracked):
            row = _row(texts, area_key, finding)
            seen[row.identity] += 1
            # Dois discos do mesmo modelo, por exemplo, distinguem-se pela ordem
            identity = f"{row.identity}#{seen[row.identity]}"
            rows.append(ReportRow(**{**vars(row), "identity": identity}))
    return tuple(rows)


def _status_cell(texts: Texts, status_key: str) -> str:
    if not status_key:
        return "<td></td>"
    css_class = _STATUS_CLASSES.get(status_key, "")
    return f'<td class="status {css_class}">{escape(texts.get(status_key, status_key))}</td>'


def _table(headers: Iterable[str], rows: Iterable[str]) -> str:
    titles = "".join(f"<th>{escape(header)}</th>" for header in headers)
    return f"<table><thead><tr>{titles}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def _finding_row(texts: Texts, finding: Finding) -> str:
    def text(key: str) -> str:
        return escape(analysis_text(texts, key, finding.values))

    reference = text(finding.reference_key) if finding.reference_key is not None else NOT_COUNTED
    child = ' class="child"' if finding.child else ""
    status = finding.status.value if finding.status is not None else ""
    return (
        f"<tr><td{child}>{text(finding.label_key)}</td><td>{text(finding.result_key)}</td>"
        f"<td>{reference}</td>{_status_cell(texts, status)}</tr>"
    )


def _changes_section(texts: Texts, comparison: Comparison) -> str:
    title = texts["analysis.changes.since"].format(date=f"{comparison.since:%Y-%m-%d %H:%M}")
    if not comparison.changes:
        return f"<h2>{escape(title)}</h2><p>{escape(texts['analysis.changes.none'])}</p>"
    rows = [
        f"<tr><td>{escape(change.area)}</td><td>{escape(change.check)}</td>"
        f"<td>{escape(change.before or NOT_COUNTED)}</td>"
        f"<td>{escape(change.after or NOT_COUNTED)}</td>{_status_cell(texts, change.status)}</tr>"
        for change in comparison.changes
    ]
    return f"<h2>{escape(title)}</h2>" + _table(changes_headers(texts), rows)


def changes_headers(texts: Texts) -> Sequence[str]:
    return [
        texts[f"analysis.column.{name}"] for name in ("area", "check", "before", "after", "state")
    ]


def html_report(
    texts: Texts,
    title_key: str,
    analysis: Analysis,
    taken: datetime,
    comparison: Comparison | None,
) -> str:
    title = texts[title_key]
    headers = [texts[f"analysis.column.{name}"] for name in ("check", "result", "reference")]
    headers.append(texts["analysis.column.state"])
    sections = [_changes_section(texts, comparison)] if comparison is not None else []
    for area_key, area in _areas(title_key, analysis):
        rows = [_finding_row(texts, finding) for _area, finding in report_rows(area)]
        sections.append(f"<h2>{escape(texts[area_key])}</h2>" + _table(headers, rows))
    return (
        f'<!DOCTYPE html>\n<html lang="{DEFAULT_LANGUAGE}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)} · Caduceus</title><style>{_STYLE}</style></head><body>"
        f'<h1>{escape(title)}</h1><p class="meta">Caduceus v{__version__} · '
        f"{taken:%Y-%m-%d %H:%M}</p>{''.join(sections)}</body></html>\n"
    )
