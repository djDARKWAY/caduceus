"""
Interface

Só desenho: o cabeçalho, o menu atual, o aviso e a linha de teclas de controlo.
"""

import shutil
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from rich import box
from rich.console import Console, Group, RenderableType
from rich.layout import Layout
from rich.live import Live
from rich.padding import Padding
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from caduceus import __version__
from caduceus.analysis.findings import (
    Analysis,
    Finding,
    Status,
    report_rows,
    warnings_of,
    with_ignored,
)
from caduceus.analysis.history import Comparison
from caduceus.config import (
    CLEANUP_MIN_AGE_HOURS,
    CONFIRM_WIDTH,
    DETAIL_GAP,
    DETAIL_STYLE,
    DETAIL_WIDTH,
    LOG_MIN_AGE_HOURS,
    MAX_LISTED_PLACES,
    MENU_WIDTH,
    PROGRESS_WIDTH,
    SELECTED_STYLE,
    TABLE_MAX_ROWS,
    WINDOW_COLUMNS,
    WINDOW_LINES,
)
from caduceus.controllers.menu_model import (
    AdminNeed,
    MenuItem,
    Percent,
    is_analysis,
    item_label,
    menu_title,
)
from caduceus.controllers.navigation import (
    Navigation,
    Sort,
    blocked_by_missing_administrator,
    blocked_by_present_administrator,
    blocked_by_safe_mode,
    column_count,
    display_order,
    has_state_column,
    is_blocked,
    selected_size,
    selection_size,
    skipped_in_batch,
)
from caduceus.maintenance.actions import Outcome, Step
from caduceus.settings import Settings
from caduceus.ui.assets import LOGO_LINES, LOGO_WIDTH, NAME_LINES, NAME_WIDTH
from caduceus.ui.i18n import Texts
from caduceus.ui.palette import ACCENT, ACCENT_DARK, DANGER, WARNING

VERSION_LABEL = f"v{__version__}"

HINTS = (
    ("↑", "hint.up"),
    ("↓", "hint.down"),
    ("ENTER", "hint.select"),
    ("BACKSPACE", "hint.back"),
)

SORT_HINT_KEY = "hint.sort"
OUTCOME_HINTS = (("ENTER", "hint.back"),)
NOTICE_HINTS = (("BACKSPACE", "hint.back"),)
CONFIRM_HINTS = (("ENTER", "hint.confirm"), ("BACKSPACE", "hint.cancel"))
CANCEL_HINTS = (("BACKSPACE", "hint.cancel"),)
BATCH_HINTS = (
    ("↑", "hint.up"),
    ("↓", "hint.down"),
    ("SPACE", "hint.mark"),
    ("A", "hint.mark_all"),
    ("ENTER", "hint.delete"),  # cada menu pode trocar o texto (`batch_hint`)
    ("BACKSPACE", "hint.back"),
)

NOT_COUNTED = "—"
OPENS_LIST_MARK = "→"
RUN_ALL_MARK = "►"
RUN_FAST_MARK = "»"
BULLET = "•"
CHILD_MARK = "  └"  # recua a linha que detalha a de cima

_BODY_PADDING = (1, 0, 0, 2)
_HINTS_PADDING = (0, 0, 0, 2)
_CONFIRM_PADDING = (1, 2)
_PANEL_BORDER_LINES = 2
_CONFIRM_TITLE_LINES = 2  # o título da opção e a linha em branco por baixo
_CONFIRM_GAP_LINES = 1  # linha livre entre o quadro e as teclas
_BOTTOM_MARGIN = 1  # linha livre por baixo das teclas (com texto, senão o Layout desenha um painel)
_MODE_KEYS = ("mode.normal", "mode.administrator")
_HEADER_PADDING = (1, 0, 0, 2)  # uma linha livre por cima e o mesmo recuo do corpo à esquerda
_HEADER_LINES = (
    max(len(LOGO_LINES) + 1, len(NAME_LINES) + 2) + _HEADER_PADDING[0]
)  # logótipo e modo, ou nome e versão
# Linhas da tabela antes da primeira opção: a em branco, os títulos das colunas e o separador
_TABLE_HEADER_LINES = 3
# Larguras fixas das colunas da lista com células, para não mudarem ao deslocar a lista
_NAME_WIDTH = 26
_STATE_WIDTH = 5
_COLUMN_PADDING = 2  # espaço à direita de cada coluna das tabelas
_SORT_MARKS = {False: "▲", True: "▼"}  # ordem crescente e decrescente
_SORT_MARK_WIDTH = 2  # o espaço e a seta que se juntam ao título da coluna ordenada
# O aviso de administrador fica ao nível dos títulos das colunas (a segunda linha do menu)
_TABLE_WARNING_LINE = 2
_STATUS_STYLES = {
    Status.IGNORED: "dim",
    Status.OK: ACCENT,
    Status.UNCHECKED: "dim",
    Status.ATTENTION: WARNING,
    Status.PROBLEM: DANGER,
}


def _render_header(texts: Texts, administrator: bool) -> RenderableType:
    tagline = texts["app.tagline"]
    info_line = f"{tagline} {VERSION_LABEL:>{NAME_WIDTH - len(tagline) - 1}}"
    mode = texts["mode.administrator" if administrator else "mode.normal"]
    banner = Group(
        Text("\n".join(NAME_LINES), style=ACCENT, no_wrap=True),
        Text(""),
        Text(info_line, style=ACCENT, no_wrap=True),
    )
    # A coluna do logótipo tem a largura do modo mais comprido, para o nome não mudar de sítio
    logo_width = max(LOGO_WIDTH, *(len(texts[key]) for key in _MODE_KEYS))
    logo = Group(
        Text("\n".join(LOGO_LINES), style=ACCENT, no_wrap=True),
        Text(mode.center(logo_width), style=ACCENT_DARK, no_wrap=True),
    )
    header = Table.grid(padding=(0, 4))
    header.add_column(width=logo_width)
    header.add_column()
    header.add_row(logo, banner)
    return Padding(header, _HEADER_PADDING)


def _column_title(title: str, column: int, sort: Sort | None) -> str:
    if sort is not None and sort.column == column:
        return f"{title} {_SORT_MARKS[sort.descending]}"
    return title


def _column_width(title: str, width: int) -> int:
    """A largura da coluna, com espaço para a seta, para a tabela não mexer ao ordenar."""
    return max(width, len(title) + _SORT_MARK_WIDTH)


def _row_style(item: MenuItem, selected: bool, blocked: bool) -> str:
    if selected:
        return SELECTED_STYLE
    if blocked:
        return "dim"
    return WARNING if item.admin is AdminNeed.ALL else ""


def _is_on(item: MenuItem, settings: Settings) -> bool | None:
    if item.setting is not None:
        return bool(getattr(settings, item.setting))
    return item.state() if item.state is not None else None


def _render_option(
    texts: Texts, item: MenuItem, is_selected: bool, settings: Settings, blocked: bool = False
) -> Text:
    style = "dim" if blocked else _row_style(item, is_selected, blocked)
    if not (blocked or is_selected) and item.choice is not None and not item.choice[1]:
        style = DANGER  # a escolha «desligado» (OFF) a vermelho
    option = Text(f" {item_label(texts, item)} ", style=style)
    is_on = _is_on(item, settings)
    if is_on is not None:
        option.append(
            texts["setting.on" if is_on else "setting.off"],
            style=ACCENT if is_on else DANGER,
        )
        option.append(" ")
    if item.value is not None:
        option.append(texts[item.value()], style=ACCENT)
        option.append(" ")
    option.pad_right(max(0, MENU_WIDTH - option.cell_len))
    return option


def _render_description(description: str) -> list[RenderableType]:
    """Cada linha da descrição; as que começam por um marcador quebram com recuo, alinhadas com o
    texto que vem depois do marcador."""
    lines: list[RenderableType] = []
    for line in description.splitlines():
        if not line.startswith(f"{BULLET} "):
            lines.append(Text(line, style=DETAIL_STYLE))
            continue
        item = Table.grid(padding=(0, 1, 0, 0))
        item.add_column(no_wrap=True)
        item.add_column(overflow="fold")
        item.add_row(Text(BULLET, style=DETAIL_STYLE), Text(line[2:], style=DETAIL_STYLE))
        lines.append(item)
    return lines


def _render_detail(
    texts: Texts, item: MenuItem, warning_line: int, description_line: int
) -> RenderableType:
    """A descrição, a começar em `description_line`, e o aviso de administrador (se houver) em
    `warning_line`, contadas a partir do título do menu."""
    if item.description_key is None:
        return Text("")
    lines: list[RenderableType] = [Text("") for _ in range(warning_line)]
    if item.admin is not None:
        lines.append(Text(texts[item.admin.value], style=WARNING))
    lines += [Text("") for _ in range(description_line - len(lines))]
    description = texts[item.description_key].format(
        cleanup_age=CLEANUP_MIN_AGE_HOURS, log_age=LOG_MIN_AGE_HOURS, **item.description_values
    )
    lines += _render_description(description)
    return Group(*lines)


def format_estimate(estimate: int | None) -> str:
    if estimate is None:
        return NOT_COUNTED
    return f"~{format_size(estimate)}" if estimate else format_size(0)


def _duration(texts: Texts, navigation: Navigation, batch: MenuItem) -> str:
    seconds = sum(
        navigation.durations.get(other.label_key, other.seconds)
        for other in navigation.menu.items
        if other.seconds
        if not is_blocked(navigation, other) and not skipped_in_batch(batch, other)
    )
    if not seconds:
        return ""
    minutes, rest = divmod(seconds, 60)
    if not minutes:
        key = "table.duration.seconds"
    elif not rest:
        key = "table.duration.minutes"
    else:
        key = "table.duration"
    return "  " + texts[key].format(minutes=minutes, seconds=rest)


def _render_estimates_table(texts: Texts, navigation: Navigation) -> RenderableType:
    table = Table(
        box=box.SIMPLE_HEAD,
        pad_edge=False,
        header_style=f"bold {ACCENT}",
        padding=(0, _COLUMN_PADDING, 0, 0),
    )
    sort = navigation.sort
    gain_title = texts["table.gain"]
    table.add_column(
        _column_title(texts["table.action"], 0, sort), no_wrap=True, min_width=MENU_WIDTH
    )
    table.add_column(
        _column_title(gain_title, 1, sort),
        justify="right",
        no_wrap=True,
        min_width=_column_width(gain_title, 0),
    )
    items = navigation.menu.items
    order = display_order(navigation)
    scrolling, pinned = _table_rows(navigation)
    for position in (*scrolling, *pinned):
        index = order[position]
        item = items[index]
        selected = index == navigation.index
        if item.runs_all:
            if navigation.menu.defer_submenu_batches:
                total, unknown = selected_size(navigation)
            else:
                total = sum(
                    navigation.estimates.get(other.label_key) or 0
                    for other in items
                    if not is_blocked(navigation, other) and not skipped_in_batch(item, other)
                )
                unknown = 0
            if position == pinned.start and scrolling:
                table.add_section()
            title = _pinned_title(texts, item)
            if not navigation.menu.defer_submenu_batches:
                title.append(_duration(texts, navigation, item))
            size = format_estimate(total) + (" + ?" if unknown else "")
            table.add_row(title, size, style=_pinned_style(selected))
            continue
        blocked = is_blocked(navigation, item)
        estimate = (
            selection_size(navigation, item)
            if navigation.menu.defer_submenu_batches
            else navigation.estimates.get(item.label_key)
        )
        label = f" {item_label(texts, item)}"
        if navigation.menu.defer_submenu_batches:
            mark = "x" if item.label_key in navigation.marked else " "
            label = (
                f" [{mark}] {item_label(texts, item)}"
                if not blocked
                else f"     {item_label(texts, item)}"
            )
        gain = format_estimate(estimate)
        if item.submenu_loader is not None:
            gain = (
                f"{gain} {OPENS_LIST_MARK}"
                if item.label_key in navigation.subselections or estimate is not None
                else OPENS_LIST_MARK
            )
        table.add_row(
            Text(label),
            gain,
            style=_row_style(item, selected, blocked),
        )
    return table


def _cell_text(texts: Texts, cell: int | str | date | None, estimated: bool) -> str:
    if isinstance(cell, date):
        return f"{cell.day} {cell:%b %Y}"
    if isinstance(cell, Percent):
        return f"{cell}%"
    if isinstance(cell, str):
        return texts.get(
            cell, cell
        )  # sem texto traduzido, o próprio texto (por exemplo, uma versão)
    return format_estimate(cell) if estimated or cell is None else format_size(cell)


def _visible_rows(count: int, index: int) -> range:
    """As linhas da lista que cabem no ecrã, com a selecionada lá dentro (a meio, se possível)."""
    start = min(max(index - TABLE_MAX_ROWS // 2, 0), max(count - TABLE_MAX_ROWS, 0))
    return range(start, min(start + TABLE_MAX_ROWS, count))


def _table_rows(navigation: Navigation) -> tuple[range, range]:
    """As posições (pela ordem mostrada) das linhas que se deslocam e das fixas. As fixas são as
    opções que correm tudo, sempre no fim e sempre visíveis; com o cursor numa delas, a tabela
    mostra o seu fim."""
    order = display_order(navigation)
    items = navigation.menu.items
    scrolling_count = sum(not items[index].runs_all for index in order)
    position = order.index(navigation.index)
    visible = _visible_rows(scrolling_count, min(position, scrolling_count - 1))
    return visible, range(scrolling_count, len(order))


def _pinned_title(texts: Texts, item: MenuItem) -> Text:
    mark = RUN_FAST_MARK if item.skips_slow else RUN_ALL_MARK
    return Text(f" {mark} {item_label(texts, item)}")


def _pinned_style(selected: bool) -> str:
    return f"bold white on {ACCENT}" if selected else f"bold {ACCENT}"


def _state_cell(texts: Texts, item: MenuItem, settings: Settings, selected: bool) -> Text:
    is_on = _is_on(item, settings)
    state = Text("" if is_on is None else texts["setting.on" if is_on else "setting.off"])
    if not selected and is_on is not None:
        state.stylize(ACCENT if is_on else DANGER)
    return state


def _add_cells_columns(table: Table, texts: Texts, navigation: Navigation) -> None:
    menu, sort = navigation.menu, navigation.sort
    state_title = texts["table.state"]
    state_width = _column_width(state_title, _STATE_WIDTH)
    has_state = has_state_column(menu)
    # Sem a coluna do estado, o nome fica com o espaço dela, e a tabela mantém a largura
    base_width = menu.name_width or _NAME_WIDTH
    name_width = base_width if has_state else base_width + state_width + _COLUMN_PADDING
    table.add_column(
        _column_title(texts[menu.name_key], 0, sort),
        no_wrap=True,
        overflow="ellipsis",
        width=name_width,
    )
    first_cell_column = 1
    if has_state:
        table.add_column(_column_title(state_title, 1, sort), no_wrap=True, width=state_width)
        first_cell_column = 2
    for offset, (column_key, width) in enumerate(menu.columns):
        title = texts[column_key]
        table.add_column(
            _column_title(title, first_cell_column + offset, sort),
            justify="right",
            no_wrap=True,
            width=_column_width(title, width),
        )


def _row_label(texts: Texts, navigation: Navigation, item: MenuItem) -> Text:
    label = item_label(texts, item)
    if navigation.menu.batch is None or not item.cells:
        return Text(f" {label}")
    if is_blocked(navigation, item):
        return Text(f"     {label}")
    mark = "x" if item.label_key in navigation.marked else " "
    return Text(f" [{mark}] {label}")


def _marked_summary(texts: Texts, navigation: Navigation) -> str:
    marked = [i for i in navigation.menu.items if i.label_key in navigation.marked]
    if not marked:
        return ""
    size, unknown = selected_size(navigation)
    shown = format_estimate(size) if navigation.menu.defer_submenu_batches else format_size(size)
    if unknown:
        shown += " + ?"
    return "  " + texts["table.marked"].format(count=len(marked), size=shown)


def _render_cells_table(texts: Texts, navigation: Navigation) -> RenderableType:
    """Os menus cujas opções têm colunas (os programas de arranque): nome, estado (se as opções o
    tiverem) e as células."""
    menu = navigation.menu
    table = Table(
        box=box.SIMPLE_HEAD,
        pad_edge=False,
        header_style=f"bold {ACCENT}",
        padding=(0, _COLUMN_PADDING, 0, 0),
    )
    _add_cells_columns(table, texts, navigation)
    has_state = has_state_column(menu)
    order = display_order(navigation)
    scrolling, pinned = _table_rows(navigation)
    for position in (*scrolling, *pinned):
        index = order[position]
        item = menu.items[index]
        selected = index == navigation.index
        state = [_state_cell(texts, item, navigation.settings, selected)] if has_state else []
        cells = [_cell_text(texts, cell, menu.cells_are_estimates) for cell in item.cells]
        cells += [""] * (len(menu.columns) - len(cells))
        if item.runs_all:
            if position == pinned.start and scrolling:
                table.add_section()
            table.add_row(_pinned_title(texts, item), *state, *cells, style=_pinned_style(selected))
            continue
        blocked = is_blocked(navigation, item)
        table.add_row(
            _row_label(texts, navigation, item),
            *state,
            *cells,
            style=_row_style(item, selected, blocked),
        )
    found = sum(
        (
            item.action is not None
            or item.submenu is not None
            or item.submenu_loader is not None
            or menu.batch is not None
            or navigation.report is not None
        )
        and bool(item.cells)
        and not item.runs_all
        for item in (menu.items[index] for index in order)
    )
    title = _menu_title(texts, navigation, found)
    title.append(_marked_summary(texts, navigation), style="bold")
    return Group(title, table)


def _is_unavailable(_navigation: Navigation, item: MenuItem) -> bool:
    return item.unavailable


def _menu_title(texts: Texts, navigation: Navigation, count: int | None = None) -> Text:
    """O título do menu (com a contagem, se houver) e, a esbatido, porque há opções esbatidas."""
    title = menu_title(texts, navigation.menu) + ("" if count is None else f" ({count})")
    text = Text(title, style=f"bold {ACCENT}")
    items = navigation.menu.items
    reasons = [
        texts[key]
        for key, blocked in (
            ("blocked.safe_mode", blocked_by_safe_mode),
            (navigation.menu.unavailable_key, _is_unavailable),
        )
        if any(
            blocked(navigation, item)
            for item in items
            if not blocked_by_missing_administrator(navigation, item)
        )
    ]
    if reasons:
        text.append("  " + " · ".join(reasons), style=DETAIL_STYLE)
    return text


def _render_options(texts: Texts, navigation: Navigation) -> tuple[RenderableType, int]:
    """As opções do menu e as linhas que ocupam antes da primeira (para alinhar a descrição)."""
    if navigation.menu.columns:
        return _render_cells_table(texts, navigation), _TABLE_HEADER_LINES
    title = _menu_title(texts, navigation)
    if any(item.estimate is not None for item in navigation.menu.items):
        if navigation.menu.defer_submenu_batches:
            title.append(_marked_summary(texts, navigation), style="bold")
        return Group(title, _render_estimates_table(texts, navigation)), _TABLE_HEADER_LINES
    options = [title]
    for position, item in enumerate(navigation.menu.items):
        if blocked_by_present_administrator(navigation, item) or blocked_by_missing_administrator(
            navigation, item
        ):
            continue
        if item.quits:
            options.append(Text(""))
        is_selected = position == navigation.index
        blocked = is_blocked(navigation, item)
        options.append(_render_option(texts, item, is_selected, navigation.settings, blocked))
    return Group(*options), 0


def _render_menu(texts: Texts, navigation: Navigation) -> RenderableType:
    options, header_lines = _render_options(texts, navigation)
    layout = Table.grid(padding=(0, 0, 0, DETAIL_GAP))
    layout.add_column(no_wrap=True)
    layout.add_column(max_width=DETAIL_WIDTH)
    first_option_line = 1 + header_lines
    if header_lines:
        # Com tabela, a descrição fica sempre na primeira linha e o aviso nos títulos das colunas
        warning_line, description_line = _TABLE_WARNING_LINE, first_option_line
    else:
        warning_line = first_option_line
        description_line = first_option_line + (2 if navigation.item.admin is not None else 0)
    detail = _render_detail(texts, navigation.item, warning_line, description_line)
    layout.add_row(options, detail)
    return Padding(layout, _BODY_PADDING)


def _render_notice(texts: Texts, notice: str) -> RenderableType:
    return Padding(Text(texts[notice]), _BODY_PADDING)


def _render_hints(texts: Texts, shown: tuple[tuple[str, str], ...] = HINTS) -> RenderableType:
    hints = Text()
    for position, (key_label, text_key) in enumerate(shown):
        if position:
            hints.append("   ")
        hints.append(key_label, style=f"bold {ACCENT}")
        hints.append(f" {texts[text_key]}")
    return Padding(hints, _HINTS_PADDING)


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    value = size / 1024
    for unit in ("KB", "MB", "GB"):
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _render_progress(texts: Texts, title: str, step: Step) -> RenderableType:
    bar = Table.grid(padding=(0, 0, 0, 2))
    progress_bar = ProgressBar(
        total=step.total or None,
        completed=step.done,
        width=PROGRESS_WIDTH,
        pulse=not step.total,
        complete_style=ACCENT,
        finished_style=ACCENT,
        pulse_style=ACCENT,
    )
    percentage = Text(f"{step.done * 100 // step.total}%" if step.total else "")
    bar.add_row(progress_bar, percentage, Spinner("dots", style=ACCENT))
    current = texts[step.text_key].format(**step.values)
    body = Group(
        Text(title, style=f"bold {ACCENT}"),
        Text(""),
        bar,
        Text(""),
        Text(current, style=DETAIL_STYLE, no_wrap=True, overflow="ellipsis"),
    )
    return Padding(body, _BODY_PADDING)


def _render_breakdown(texts: Texts, outcome: Outcome) -> RenderableType:
    table = Table(box=box.SIMPLE_HEAD, header_style=f"bold {ACCENT}", pad_edge=False)
    table.add_column(texts["result.category"], no_wrap=True)
    table.add_column(texts["result.items"], justify="right")
    table.add_column(texts[outcome.freed_key], justify="right")
    for row in outcome.rows:
        label = Text(texts[row.label_key].format(**row.values))
        if row.needs_admin:
            label.append(f" {texts['admin.tag']}", style=WARNING)
        items = NOT_COUNTED if row.items is None else str(row.items)
        table.add_row(label, items, format_size(row.bytes_freed))
    table.add_section()
    nothing_counted = not outcome.items_counted
    table.add_row(
        Text(texts["result.total"], style="bold"),
        Text(NOT_COUNTED if nothing_counted else str(outcome.items), style="bold"),
        Text(format_size(outcome.bytes_freed), style="bold"),
    )
    return table


def _render_unfinished(texts: Texts, outcome: Outcome) -> RenderableType | None:
    """O que ficou por limpar (sem administrador ou por falha), por grupo, ou None se nada ficou."""
    lines: list[RenderableType] = []
    for label_key, places in (
        ("result.admin", outcome.admin_required),
        ("result.failures", outcome.failures),
    ):
        if not places:
            continue
        if lines:
            lines.append(Text(""))
        lines.append(Text(texts[label_key], style=WARNING))
        lines += [
            Text(f"  {texts.get(place, place)}", style=WARNING, no_wrap=True, overflow="ellipsis")
            for place in places[:MAX_LISTED_PLACES]
        ]
        if len(places) > MAX_LISTED_PLACES:
            more = texts["result.more"].format(count=len(places) - MAX_LISTED_PLACES)
            lines.append(Text(more, style=WARNING))
    return Group(*lines) if lines else None


def _beside(table: RenderableType, notes: RenderableType | None) -> RenderableType:
    """As notas à direita da tabela, a começar ao nível dos títulos das colunas."""
    if notes is None:
        return table
    layout = Table.grid(padding=(0, 0, 0, DETAIL_GAP))
    layout.add_column(no_wrap=True)
    layout.add_column(max_width=DETAIL_WIDTH)
    layout.add_row(table, Group(Text(""), notes))
    return layout


def _render_outcome(texts: Texts, title: str, outcome: Outcome) -> RenderableType:
    body = _beside(_render_breakdown(texts, outcome), _render_unfinished(texts, outcome))
    return Padding(Group(Text(title, style=f"bold {ACCENT}"), body), _BODY_PADDING)


def analysis_text(texts: Texts, key: str, values: Mapping[str, int | str]) -> str:
    """O texto com os valores da verificação; um número é um tamanho, mostrado na maior unidade."""
    shown = {name: format_size(v) if isinstance(v, int) else v for name, v in values.items()}
    return texts[key].format(**shown)


def _status_text(texts: Texts, status: Status | None) -> Text:
    if status is None:
        return Text("")
    return Text(texts[status.value], style=_STATUS_STYLES[status])


def _findings_table(
    texts: Texts, rows: Sequence[tuple[str | None, Finding]], detailed: bool
) -> Table:
    table = Table(box=box.SIMPLE_HEAD, header_style=f"bold {ACCENT}", pad_edge=False, expand=True)
    if detailed:
        table.add_column(texts["analysis.column.area"], overflow="fold", ratio=2)
    table.add_column(texts["analysis.column.check"], overflow="fold", ratio=4)
    table.add_column(texts["analysis.column.result"], overflow="fold", ratio=4)
    table.add_column(texts["analysis.column.reference"], overflow="fold", ratio=4)
    table.add_column(texts["analysis.column.state"], no_wrap=True)
    previous_area = None
    for area, finding in rows:
        label = Text(analysis_text(texts, finding.label_key, finding.values))
        if finding.child:
            label = Text(f"{CHILD_MARK} ", style=DETAIL_STYLE) + label
        if finding.needs_admin:
            label.append(f" {texts['admin.tag']}", style=WARNING)
        result = analysis_text(texts, finding.result_key, finding.values)
        if finding.summary_check_key is not None:
            check = analysis_text(texts, finding.summary_check_key, finding.values)
            result = f"{check} · {result}"
        reference = (
            analysis_text(texts, finding.reference_key, finding.values)
            if finding.reference_key is not None
            else NOT_COUNTED
        )
        table.add_row(
            *([texts[area] if area != previous_area else ""] if area is not None else []),
            label,
            result,
            reference,
            _status_text(texts, finding.status),
        )
        previous_area = area
    return table


def _changes_summary(texts: Texts, comparison: Comparison) -> str:
    return texts["analysis.changes.summary"].format(
        count=len(comparison.changes), date=f"{comparison.since:%Y-%m-%d %H:%M}"
    )


def _render_analysis(
    texts: Texts, title: str, analysis: Analysis, position: int, comparison: Comparison | None
) -> tuple[RenderableType, bool]:
    """O relatório ocupa toda a largura, com os valores, referências e estados na tabela."""
    heading = Text(title, style=f"bold {ACCENT}")
    if any(f.status is not None for f in analysis.findings):
        heading.append("  ")
        heading.append_text(_status_text(texts, analysis.status))
    if comparison is not None:
        heading.append(f"  {_changes_summary(texts, comparison)}", style="dim")
    rows = report_rows(analysis)
    return _render_scrolling(
        heading,
        len(rows),
        position,
        lambda start, end: _findings_table(texts, rows[start:end], analysis.detailed),
    )


def _changes_table(texts: Texts, comparison: Comparison, start: int, end: int) -> Table:
    table = Table(box=box.SIMPLE_HEAD, header_style=f"bold {ACCENT}", pad_edge=False, expand=True)
    for name, ratio in (("area", 2), ("check", 3), ("before", 4), ("after", 4)):
        table.add_column(texts[f"analysis.column.{name}"], overflow="fold", ratio=ratio)
    table.add_column(texts["analysis.column.state"], no_wrap=True)
    for change in comparison.changes[start:end]:
        table.add_row(
            Text(change.area),
            Text(change.check),
            Text(change.before or NOT_COUNTED),
            Text(change.after or NOT_COUNTED),
            _status_text(texts, Status(change.status) if change.status else None),
        )
    return table


def _render_changes(
    texts: Texts, title: str, comparison: Comparison, position: int
) -> tuple[RenderableType, bool]:
    """O que mudou desde a análise anterior, com o valor de antes e o de agora."""
    heading = Text(title, style=f"bold {ACCENT}")
    heading.append(f"  {_changes_summary(texts, comparison)}", style="dim")
    if not comparison.changes:
        nothing = Text(texts["analysis.changes.none"])
        return Padding(Group(heading, Text(""), nothing), _BODY_PADDING), False
    return _render_scrolling(
        heading,
        len(comparison.changes),
        position,
        lambda start, end: _changes_table(texts, comparison, start, end),
    )


def _render_scrolling(
    heading: Text, total: int, position: int, table: Callable[[int, int], Table]
) -> tuple[RenderableType, bool]:
    """As linhas que cabem no ecrã a partir de `position`, e se há mais; `table` desenha as linhas
    de uma posição até outra."""
    position = min(position, max(0, total - 1))
    terminal = shutil.get_terminal_size((WINDOW_COLUMNS, WINDOW_LINES))
    height = max(3, terminal.lines - _HEADER_LINES - _BODY_PADDING[0] - 1 - 1 - _BOTTOM_MARGIN)
    width = max(1, terminal.columns - _BODY_PADDING[1] - _BODY_PADDING[3])
    measuring = Console(width=width)
    capacity = max(1, height - 2)
    if position and total <= capacity:
        entire = table(0, total)
        if len(measuring.render_lines(entire, pad=False)) <= height:
            position = 0
    count = min(capacity, total - position)
    body = table(position, position + count)
    while count > 1 and len(measuring.render_lines(body, pad=False)) > height:
        count -= 1
        body = table(position, position + count)
    scrollable = position > 0 or position + count < total
    if scrollable:
        heading.append(f"  {position + 1}–{position + count}/{total}", style="dim")
    return Padding(Group(heading, body), _BODY_PADDING), scrollable


def _confirm_content_lines() -> int:
    """As linhas de conteúdo do quadro que o corpo comporta na altura real do terminal."""
    reserved = (
        _HEADER_LINES
        + 1  # as teclas
        + _BOTTOM_MARGIN
        + _BODY_PADDING[0]
        + _CONFIRM_TITLE_LINES
        + _CONFIRM_GAP_LINES
        + _PANEL_BORDER_LINES
        + 2 * _CONFIRM_PADDING[0]
    )
    return shutil.get_terminal_size((CONFIRM_WIDTH, WINDOW_LINES)).lines - reserved


def _fit_in_panel(warning: list[RenderableType], lines: list[Text]) -> list[RenderableType]:
    """As linhas que cabem por baixo do aviso, com uma linha livre até às teclas; se não couberem
    todas, as últimas são trocadas por «...»."""
    inner_width = CONFIRM_WIDTH - 2 - 2 * _CONFIRM_PADDING[1]
    used = len(Console(width=inner_width).render_lines(Group(*warning), pad=False))
    free = _confirm_content_lines() - used
    if free <= 0:
        return []
    if len(lines) <= free:
        return list(lines)
    return [*lines[: max(free - 1, 0)], Text("  ...", style=WARNING)]


def _render_confirmation(
    texts: Texts, navigation: Navigation, item: MenuItem, confirm_key: str
) -> RenderableType:
    warning: list[RenderableType] = [
        Text(texts[confirm_key].format(**item.description_values), style="bold")
    ]
    skipped = [
        Text(f"  {BULLET} {item_label(texts, other)}", style=WARNING)
        for other in navigation.menu.items
        if item.runs_all
        and not navigation.menu.defer_submenu_batches
        and other.action is not None
        and is_blocked(navigation, other)
        and not blocked_by_missing_administrator(navigation, other)
        and not skipped_in_batch(item, other)
    ]
    if skipped:
        warning += [Text(""), Text(texts["confirm.skipped"], style=WARNING)]
        warning += _fit_in_panel(warning, skipped)
    if navigation.menu.batch is not None:
        if navigation.menu.defer_submenu_batches:
            selected = navigation.marked
            extra = {
                "cleanup.duplicates": "cleanup.confirm.duplicates",
                "cleanup.orphan_caches": "cleanup.confirm.leftovers",
                "cleanup.unknown_folders": "cleanup.confirm.unknown",
                "cleanup.recycle_bin": "cleanup.confirm.recycle",
                "cleanup.android": "cleanup.confirm.android",
                "cleanup.docker": "cleanup.confirm.docker",
                "cleanup.recent_history": "cleanup.confirm.history",
                "cleanup.restore_points": "cleanup.confirm.restore",
                "cleanup.previous_windows": "cleanup.confirm.previous_windows",
            }
            for key, message in extra.items():
                if key in selected:
                    warning.append(Text(texts[message], style=WARNING))
            if "cleanup.node_modules" in selected:
                saved = navigation.subselections["cleanup.node_modules"].item
                message = "cleanup.confirm.node_modules"
                if saved.confirm_key == "node_modules.confirm.active":
                    message = "cleanup.confirm.node_modules_active"
                warning.append(Text(texts[message], style=WARNING))
            if "cleanup.vscode_workspaces" in selected:
                warning.append(Text(texts["cleanup.confirm.vscode"], style=WARNING))
        paths = []
        for other in navigation.menu.items:
            if other.label_key not in navigation.marked:
                continue
            label = item_label(texts, other)
            if not navigation.menu.defer_submenu_batches:
                label = other.description_values.get("path", label)
            paths.append(Text(f"  {BULLET} {label}"))
        fitted = _fit_in_panel([*warning, Text("")], paths)
        if fitted:
            warning += [Text(""), *fitted]
    panel = Panel(
        Group(*warning),
        title=Text(f" {texts['confirm.title']} ", style=f"bold {ACCENT}"),
        border_style=ACCENT,
        box=box.HEAVY,
        padding=_CONFIRM_PADDING,
        width=CONFIRM_WIDTH,
    )
    title = Text(item_label(texts, item), style=f"bold {ACCENT}")
    if navigation.menu.defer_submenu_batches:
        title.append(_marked_summary(texts, navigation))
    return Padding(Group(title, Text(""), panel), _BODY_PADDING)


def _menu_hints(navigation: Navigation) -> tuple[tuple[str, str], ...]:
    """As teclas do menu; as tabelas juntam as das colunas (1 a N), que só nelas funcionam."""
    columns = column_count(navigation.menu)
    if navigation.report is not None:
        toggle = ("ENTER", "hint.ignore_toggle")
        return (*HINTS[:2], toggle, HINTS[3], (f"1-{columns}", SORT_HINT_KEY))
    if navigation.menu.batch is not None:
        hints = (*BATCH_HINTS[:4], ("ENTER", navigation.menu.batch_hint), BATCH_HINTS[-1])
        if navigation.menu.defer_submenu_batches:
            hints = (*BATCH_HINTS[:4], ("ENTER", "hint.open_or_clean"), BATCH_HINTS[-1])
        elif len(navigation.menus) > 1 and navigation.menus[-2].defer_submenu_batches:
            hints = (*BATCH_HINTS[:4], ("ENTER", "hint.accept_selection"), BATCH_HINTS[-1])
        preview = (("V", "hint.preview"),) if navigation.item.preview is not None else ()
        return (*hints, *preview, (f"1-{columns}", SORT_HINT_KEY))
    if navigation.item.preview is not None:
        return (*HINTS, ("V", "hint.preview"), (f"1-{columns}", SORT_HINT_KEY))
    return (*HINTS, (f"1-{columns}", SORT_HINT_KEY)) if columns else HINTS


def _frame(
    texts: Texts,
    navigation: Navigation,
    body: RenderableType,
    hints: tuple[tuple[str, str], ...] = HINTS,
) -> RenderableType:
    # O cabeçalho no topo e as teclas na penúltima linha, por mais que o corpo cresça ou encolha
    layout = Layout()
    layout.split_column(
        Layout(_render_header(texts, navigation.administrator), size=_HEADER_LINES),
        Layout(body),
        Layout(_render_hints(texts, hints), size=1),
        Layout(Text(" "), size=_BOTTOM_MARGIN),
    )
    return layout


def render_screen(texts: Texts, navigation: Navigation) -> RenderableType:
    if navigation.notice is not None:
        return _frame(texts, navigation, _render_notice(texts, navigation.notice), NOTICE_HINTS)
    confirm_key = navigation.chosen.confirm_key
    if navigation.confirming and confirm_key is not None:
        return _frame(
            texts,
            navigation,
            _render_confirmation(texts, navigation, navigation.chosen, confirm_key),
            CONFIRM_HINTS,
        )
    outcome = navigation.outcome
    if outcome is not None:
        title = item_label(texts, navigation.chosen)
        scrollable = False
        if navigation.showing_changes and navigation.comparison is not None:
            body, scrollable = _render_changes(
                texts, title, navigation.comparison, navigation.analysis_position
            )
            scroll = (("↑↓", "hint.scroll"),) if scrollable else ()
            return _frame(texts, navigation, body, (*OUTCOME_HINTS, *scroll))
        if outcome.analysis is not None:
            body, scrollable = _render_analysis(
                texts,
                title,
                with_ignored(outcome.analysis, navigation.ignored),
                navigation.analysis_position,
                navigation.comparison,
            )
        else:
            body = _render_outcome(texts, title, outcome)
        shortcuts = tuple((s.key_label, s.label_key) for s in navigation.item.shortcuts)
        if outcome.analysis is not None and is_analysis(navigation.item):
            if warnings_of(outcome.analysis):
                shortcuts += (("X", "hint.ignore"),)
            if navigation.comparison is not None:
                shortcuts += (("D", "hint.changes"),)
            shortcuts += (("E", "hint.export"),)
        if scrollable:
            shortcuts = (("↑↓", "hint.scroll"), *shortcuts)
        return _frame(texts, navigation, body, (*OUTCOME_HINTS, *shortcuts))
    return _frame(texts, navigation, _render_menu(texts, navigation), _menu_hints(navigation))


def render_progress(
    texts: Texts, navigation: Navigation, step: Step, *, can_cancel: bool = False
) -> RenderableType:
    title = (
        menu_title(texts, navigation.menu)
        if navigation.estimating
        else item_label(texts, navigation.chosen)
    )
    parts = [_render_header(texts, navigation.administrator), _render_progress(texts, title, step)]
    if can_cancel:
        parts += [Text(""), _render_hints(texts, CANCEL_HINTS)]
    return Group(*parts)


def open_display(console: Console, texts: Texts, navigation: Navigation) -> Live:
    return Live(
        render_screen(texts, navigation),
        console=console,
        screen=True,
        auto_refresh=False,  # só se redesenha quando algo muda: a consola clássica pisca se não
    )


def show(display: Live, texts: Texts, navigation: Navigation) -> None:
    display.update(render_screen(texts, navigation), refresh=True)


def show_progress(
    display: Live, texts: Texts, navigation: Navigation, step: Step, *, can_cancel: bool = False
) -> None:
    display.update(render_progress(texts, navigation, step, can_cancel=can_cancel), refresh=True)
