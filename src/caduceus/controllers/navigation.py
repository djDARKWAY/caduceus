"""
Navegação

Lógica pura da navegação nos menus: dado o estado e uma tecla, devolve o novo estado. Um menu com
estimativas (o da limpeza) calcula-as ao abrir e, depois de cada ação, só as do que se limpou (e as
que se calculam sempre). Uma opção que exige um administrador que não há não aparece; uma bloqueada
pelo Modo seguro, ou que não se aplica ao que o menu descreve, aparece mas o cursor salta-a. Com o
resultado de uma ação no ecrã, só o ENTER faz alguma coisa (volta ao menu); com um pedido de
confirmação, só o ENTER (confirma) e o BACKSPACE (cancela); com um aviso, só o BACKSPACE (volta).
Depois de uma ação que muda a lista
(desinstalar um programa), a lista volta a criar-se quando o utilizador sai do resultado ou do
aviso, mesmo que a ação esteja no submenu de uma linha da tabela (volta-se então à tabela, que
mantém a ordenação de antes de se entrar na linha). Num relatório da análise, o D mostra o que mudou
desde o anterior e o E pede à aplicação que o guarde. Nas tabelas, as teclas 1 a N (as colunas)
ordenam a coluna e, ao repetir, invertem a ordem: texto de A a Z, números por ordem crescente, e o
que não tem valor fica no fim. A ordenação só muda a ordem em que as opções aparecem
(`display_order`): o menu mantém a sua, que é a que «ALL CLEANUPS» segue. Não lê teclas, não
desenha e não corre ações: quando uma opção tem ação, o estado fica com `running` e é a aplicação
que a corre e depois chama `complete`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from caduceus.analysis.findings import Analysis, report_rows, warnings_of
from caduceus.analysis.history import Comparison
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import (
    AdminNeed,
    Menu,
    MenuItem,
    Shortcut,
    is_analysis,
    item_label,
)
from caduceus.controllers.menus import MAIN_MENU
from caduceus.controllers.tables import warnings_menu
from caduceus.maintenance.actions import Action, Outcome
from caduceus.maintenance.free_space.run_all import run_all
from caduceus.settings import Settings

NOT_AVAILABLE_NOTICE = "notice.not_available"
NOTHING_SELECTABLE_NOTICE = "notice.nothing_selectable"
SETTINGS_NOT_SAVED_NOTICE = "notice.settings_not_saved"


@dataclass(frozen=True)
class Sort:
    column: int  # a coluna ordenada, a contar do zero
    descending: bool = False


@dataclass(frozen=True)
class Subselection:
    keys: frozenset[str]
    item: MenuItem


@dataclass(frozen=True)
class Navigation:
    menus: tuple[Menu, ...] = (MAIN_MENU,)
    selected: tuple[int, ...] = (0,)
    notice: str | None = None  # chave do texto do aviso no ecrã, se houver
    confirming: bool = False
    to_estimate: tuple[str, ...] = ()  # chaves das opções cuja estimativa falta calcular
    estimates: Mapping[str, int | None] = field(default_factory=dict)
    settings: Settings = field(default_factory=Settings)
    administrator: bool = True  # falso quando o Caduceus não corre como administrador
    running: Action | None = None
    outcome: Outcome | None = None
    finished: bool = False
    closes_console: bool = False  # ao sair, fecha também a consola (ao reabrir como administrador)
    texts: Mapping[str, str] = field(default_factory=dict)  # para ordenar o texto que se vê
    sort: Sort | None = None  # a coluna ordenada do menu aberto, se houver
    parent_sorts: tuple[Sort | None, ...] = ()  # a ordenação de cada menu por onde se entrou
    marked: frozenset[str] = frozenset()  # chaves das linhas marcadas, nos menus com `batch`
    parent_marked: tuple[frozenset[str], ...] = ()
    subselections: Mapping[str, Subselection] = field(default_factory=dict)
    durations: Mapping[str, int] = field(default_factory=dict)  # segundos medidos de cada limpeza
    parent_estimates: tuple[
        Mapping[str, int | None], ...
    ] = ()  # as de cada menu por onde se entrou
    ignored: frozenset[str] = frozenset()  # os avisos da análise que o utilizador ignora
    report: Outcome | None = None  # o relatório a que se volta ao sair da lista dos seus avisos
    analysis_position: int = 0  # primeira linha visível no relatório de análise
    analyzed_at: datetime | None = None  # quando se fez a análise mostrada
    comparison: Comparison | None = None  # o que mudou desde a anterior, se a houve
    showing_changes: bool = False
    export_requested: bool = False  # a aplicação guarda o relatório mostrado e desliga isto

    @property
    def estimating(self) -> bool:
        return bool(self.to_estimate)

    @property
    def menu(self) -> Menu:
        return self.menus[-1]

    @property
    def index(self) -> int:
        return self.selected[-1]

    @property
    def item(self) -> MenuItem:
        return self.menu.items[self.index]

    @property
    def chosen(self) -> MenuItem:
        """A opção que o ENTER corre: a das linhas marcadas, se as houver, ou a do cursor."""
        if self.menu.batch is None or not self.marked:
            return self.item
        return self.menu.batch(
            [
                self.subselections[i.label_key].item
                if self.menu.defer_submenu_batches and i.label_key in self.subselections
                else i
                for i in self.menu.items
                if i.label_key in self.marked
            ]
        )


def selection_size(navigation: Navigation, item: MenuItem) -> int | None:
    if navigation.menu.defer_submenu_batches:
        if item.label_key in navigation.subselections:
            cells = navigation.subselections[item.label_key].item.cells
            return cells[0] if cells and isinstance(cells[0], int) else None
        return navigation.estimates.get(item.label_key)
    return item.cells[0] if item.cells and isinstance(item.cells[0], int) else None


def selected_size(navigation: Navigation) -> tuple[int, int]:
    sizes = [
        selection_size(navigation, item)
        for item in navigation.menu.items
        if item.label_key in navigation.marked
    ]
    return sum(size for size in sizes if size is not None), sum(size is None for size in sizes)


def _estimable(menu: Menu) -> tuple[str, ...]:
    return tuple(item.label_key for item in menu.items if item.estimate is not None)


def has_state_column(menu: Menu) -> bool:
    return any(item.state is not None for item in menu.items)


def column_count(menu: Menu) -> int:
    """As colunas da tabela do menu (o nome, o estado se houver, e as células), ou 0 se o menu não
    é uma tabela."""
    if menu.columns:
        return 1 + has_state_column(menu) + len(menu.columns)
    if _estimable(menu):
        return 2  # a tabela das estimativas: a ação e o ganho
    return 0


def _sort_value(navigation: Navigation, item: MenuItem, column: int) -> int | str | None:
    """O valor da opção na coluna, ou None se não se conhece (essas ficam no fim)."""
    menu = navigation.menu
    if column == 0:
        return item_label(navigation.texts, item).casefold()
    if not menu.columns:
        return (
            selection_size(navigation, item)
            if menu.defer_submenu_batches
            else navigation.estimates.get(item.label_key)
        )
    if has_state_column(menu):
        if column == 1:
            return item.state() if item.state is not None else False
        column -= 1
    cell = item.cells[column - 1] if column - 1 < len(item.cells) else None
    if isinstance(cell, str):
        return navigation.texts.get(cell, cell).casefold()
    return cell.toordinal() if isinstance(cell, date) else cell


def display_order(navigation: Navigation) -> list[int]:
    """Os índices das opções do menu pela ordem em que aparecem. Sem ordenação, é a do menu; com
    ela, a da coluna escolhida, com a opção que corre tudo sempre em último. As que só funcionam
    como administrador não aparecem sem ele."""
    items = navigation.menu.items
    shown = [
        i for i, item in enumerate(items) if not blocked_by_missing_administrator(navigation, item)
    ]
    sort = navigation.sort
    if sort is None:
        return shown
    valued: list[tuple[int | str, int]] = []
    unknown: list[int] = []
    for index in shown:
        item = items[index]
        if item.runs_all:
            continue
        value = _sort_value(navigation, item, sort.column)
        if value is None:
            unknown.append(index)
        else:
            valued.append((value, index))
    valued.sort(key=lambda pair: pair[0], reverse=sort.descending)
    runs_all = [index for index in shown if items[index].runs_all]
    return [index for _value, index in valued] + unknown + runs_all


def blocked_by_safe_mode(navigation: Navigation, item: MenuItem) -> bool:
    return item.risky and navigation.settings.safe_mode


def blocked_by_missing_administrator(navigation: Navigation, item: MenuItem) -> bool:
    """As opções que só funcionam como administrador não aparecem sem ele: não fariam nada."""
    return item.admin is AdminNeed.ALL and not navigation.administrator


def blocked_by_present_administrator(navigation: Navigation, item: MenuItem) -> bool:
    """Reabrir como administrador não faz sentido quando já se é."""
    return item.only_without_admin and navigation.administrator


def is_blocked(navigation: Navigation, item: MenuItem) -> bool:
    return (
        blocked_by_safe_mode(navigation, item)
        or blocked_by_missing_administrator(navigation, item)
        or blocked_by_present_administrator(navigation, item)
        or item.unavailable
    )


def skipped_in_batch(batch: MenuItem, item: MenuItem) -> bool:
    return batch.skips_slow and (item.slow or item.risky)


def _action_for(navigation: Navigation, item: MenuItem) -> Action | None:
    """A ação da opção; a que corre tudo junta as do menu que o Modo seguro deixa correr."""
    if not item.runs_all or item.action is not None:
        return item.action
    return run_all(
        [
            (other.label_key, other.admin is not None, other.action)
            for other in navigation.menu.items
            if other.action is not None
            and not is_blocked(navigation, other)
            and not skipped_in_batch(item, other)
        ]
    )


def _move(navigation: Navigation, step: int) -> Navigation:
    """Passa à opção seguinte (ou anterior), pela ordem mostrada, que não esteja bloqueada: essas
    nunca se selecionam."""
    items = navigation.menu.items
    order = display_order(navigation)
    position = order.index(navigation.index)
    for _ in order:
        position = (position + step) % len(order)
        if not is_blocked(navigation, items[order[position]]):
            return replace(navigation, selected=(*navigation.selected[:-1], order[position]))
    return navigation


def _sort(navigation: Navigation, column: int) -> Navigation:
    """Ordena a coluna de A a Z (ou por ordem crescente); a mesma tecla outra vez inverte. O cursor
    vai para a primeira opção que se pode escolher na nova ordem."""
    if column >= column_count(navigation.menu):
        return navigation
    current = navigation.sort
    descending = current is not None and current.column == column and not current.descending
    sorted_navigation = replace(navigation, sort=Sort(column, descending))
    items = sorted_navigation.menu.items
    first = next(
        (
            i
            for i in display_order(sorted_navigation)
            if not is_blocked(sorted_navigation, items[i])
        ),
        sorted_navigation.index,
    )
    return replace(sorted_navigation, selected=(*navigation.selected[:-1], first))


def _open(navigation: Navigation, submenu: Menu) -> Navigation:
    free = [i for i, other in enumerate(submenu.items) if not is_blocked(navigation, other)]
    # Uma lista com linhas para marcar abre mesmo com todas bloqueadas: o estado diz porquê
    if not free and submenu.batch is None:
        return replace(navigation, notice=NOTHING_SELECTABLE_NOTICE)
    previous = (
        navigation.subselections.get(navigation.item.label_key)
        if navigation.menu.defer_submenu_batches
        else None
    )
    marked = frozenset(
        i.label_key
        for i in submenu.items
        if previous and i.label_key in previous.keys and not is_blocked(navigation, i) and i.cells
    )
    return replace(
        navigation,
        menus=(*navigation.menus, submenu),
        selected=(*navigation.selected, free[0] if free else 0),
        to_estimate=_estimable(submenu),
        estimates={},
        sort=None,
        parent_sorts=(*navigation.parent_sorts, navigation.sort),
        parent_estimates=(*navigation.parent_estimates, navigation.estimates),
        parent_marked=(*navigation.parent_marked, navigation.marked),
        marked=marked,
        subselections={} if submenu.defer_submenu_batches else navigation.subselections,
    )


def _enter(navigation: Navigation) -> Navigation:
    item = navigation.item
    if item.quits:
        return replace(navigation, finished=True)
    if item.choice is not None:
        setting, value = item.choice
        return _back(replace(navigation, settings=navigation.settings.with_value(setting, value)))
    if is_blocked(navigation, item):
        return navigation
    if item.action is not None or item.runs_all:
        if item.confirm_key is not None:
            return replace(navigation, confirming=True)
        return replace(navigation, running=_action_for(navigation, item))
    submenu = item.submenu_loader() if item.submenu_loader is not None else item.submenu
    if submenu is not None:
        return _open(navigation, submenu)
    return replace(navigation, notice=NOT_AVAILABLE_NOTICE)


def _back(navigation: Navigation) -> Navigation:
    if len(navigation.menus) == 1:
        return navigation
    return replace(
        navigation,
        menus=navigation.menus[:-1],
        selected=navigation.selected[:-1],
        sort=navigation.parent_sorts[-1] if navigation.parent_sorts else None,
        marked=navigation.parent_marked[-1] if navigation.parent_marked else frozenset(),
        parent_marked=navigation.parent_marked[:-1],
        subselections={} if navigation.menu.defer_submenu_batches else navigation.subselections,
        parent_sorts=navigation.parent_sorts[:-1],
        estimates=navigation.parent_estimates[-1] if navigation.parent_estimates else {},
        parent_estimates=navigation.parent_estimates[:-1],
    )


def _table_level(navigation: Navigation) -> int | None:
    """O nível da tabela que a opção escolhida muda (a que se criou ao abrir): o do menu aberto, ou
    o de cima, quando a opção está no submenu de uma linha da tabela."""
    if not navigation.item.refreshes_menu:
        return None
    for level in range(len(navigation.menus) - 2, -1, -1):
        if navigation.menus[level].items[navigation.selected[level]].submenu_loader is not None:
            return level + 1
    return None


def _reloads_menu(navigation: Navigation) -> bool:
    return _table_level(navigation) is not None


def _shortcut(navigation: Navigation, key: Key) -> Shortcut | None:
    """O atalho que a tecla aciona no relatório mostrado, se a opção do relatório o tiver."""
    return next((s for s in navigation.item.shortcuts if s.key is key), None)


def _jump_to_loader(shortcut: Shortcut) -> bool:
    """Se o atalho acaba num menu que se cria ao abrir (que pode demorar)."""
    menu: Menu | None = MAIN_MENU
    target: MenuItem | None = None
    for label_key in shortcut.path:
        target = next((i for i in menu.items if i.label_key == label_key), None) if menu else None
        menu = target.submenu if target is not None else None
    return target is not None and target.submenu_loader is not None


def _jump(navigation: Navigation, shortcut: Shortcut) -> Navigation:
    """Sai do relatório e abre o menu do atalho, como se o utilizador o tivesse escolhido a partir
    do menu principal (recuar passa por cada menu do caminho)."""
    jumped = replace(
        navigation,
        menus=(MAIN_MENU,),
        selected=(0,),
        outcome=None,
        notice=None,
        confirming=False,
        to_estimate=(),
        estimates={},
        sort=None,
        parent_sorts=(),
        parent_estimates=(),
        marked=frozenset(),
        parent_marked=(),
        subselections={},
    )
    for label_key in shortcut.path:
        index = next(i for i, item in enumerate(jumped.menu.items) if item.label_key == label_key)
        jumped = _enter(replace(jumped, selected=(*jumped.selected[:-1], index)))
    return jumped


def loads_menu(navigation: Navigation, key: Key) -> bool:
    """Se a tecla faz criar uma lista (abrir uma tabela, ou voltar a criá-la depois de uma ação),
    que pode demorar: a aplicação mostra o carregamento antes de chamar `press`."""
    if navigation.estimating or navigation.confirming or key is Key.QUIT:
        return False
    if navigation.outcome is not None:
        if navigation.notice is not None or navigation.showing_changes:
            return False
        shortcut = _shortcut(navigation, key)
        if shortcut is not None:
            return _jump_to_loader(shortcut)
        return key is Key.ENTER and _reloads_menu(navigation)
    if navigation.notice is not None:
        return key is Key.BACK and _reloads_menu(navigation)
    item = navigation.item
    if key is Key.LETTER_V:
        return item.preview is not None and not is_blocked(navigation, item)
    return key is Key.ENTER and item.submenu_loader is not None and not is_blocked(navigation, item)


def _reload(navigation: Navigation) -> Navigation:
    """Volta a criar a lista depois de uma ação que a muda, com o cursor na mesma posição da lista
    mostrada (e a mesma ordenação)."""
    table_level = _table_level(navigation)
    if table_level is None:
        return navigation
    while len(navigation.menus) > table_level + 1:
        navigation = _back(navigation)  # sai do submenu da linha, de volta à tabela
    parent = navigation.menus[-2].items[navigation.selected[-2]]
    assert parent.submenu_loader is not None  # garantido por `_table_level`
    position = display_order(navigation).index(navigation.index)
    reloaded = replace(
        navigation, menus=(*navigation.menus[:-1], parent.submenu_loader()), marked=frozenset()
    )
    order = display_order(reloaded)
    index = order[min(position, len(order) - 1)]
    reloaded = replace(reloaded, selected=(*navigation.selected[:-1], index))
    return _move(reloaded, 1) if is_blocked(reloaded, reloaded.item) else reloaded


def cancel_loading(navigation: Navigation) -> Navigation:
    """O ecrã depois de cancelar o carregamento de uma lista: o mesmo de antes, exceto quando a
    lista se voltava a criar depois de uma ação. Essa ficou desatualizada, por isso sai-se dela."""
    if navigation.outcome is None and navigation.notice is None:
        return navigation
    table_level = _table_level(navigation)
    if table_level is None:
        return navigation
    while len(navigation.menus) > table_level:
        navigation = _back(navigation)
    return replace(navigation, outcome=None, notice=None)


def _answer_confirmation(navigation: Navigation, key: Key) -> Navigation:
    if key is Key.ENTER:
        action = _action_for(navigation, navigation.chosen)
        return replace(navigation, confirming=False, running=action)
    if key is Key.BACK:
        return replace(navigation, confirming=False)
    return navigation


def _markable(navigation: Navigation, item: MenuItem) -> bool:
    if navigation.menu.defer_submenu_batches:
        return not is_blocked(navigation, item) and (
            item.action is not None or item.label_key in navigation.subselections
        )
    return bool(item.cells) and not is_blocked(navigation, item)


def _mark(navigation: Navigation, key: Key) -> Navigation:
    """O espaço marca ou desmarca a linha do cursor, o A marca todas (ou nenhuma, se já estão todas)
    e o ENTER pede confirmação para as marcadas; sem nenhuma, não faz nada."""
    markable = frozenset(i.label_key for i in navigation.menu.items if _markable(navigation, i))
    if key is Key.LETTER_A:
        marked = frozenset() if navigation.marked == markable else markable
        return replace(navigation, marked=marked)
    if key is Key.SPACE:
        return replace(
            navigation, marked=navigation.marked ^ (markable & {navigation.item.label_key})
        )
    if navigation.menu.defer_submenu_batches and (
        navigation.item.submenu_loader or navigation.item.submenu
    ):
        return _enter(navigation)
    if len(navigation.menus) > 1 and navigation.menus[-2].defer_submenu_batches:
        # Aceita a seleção do submenu sem apagar nada; a confirmação é única no menu principal.
        parent = _back(navigation)
        key_name = parent.item.label_key
        saved = dict(navigation.subselections)
        marked = parent.marked - {key_name}
        if navigation.marked:
            size, unknown = selected_size(navigation)
            chosen = replace(
                navigation.chosen, label_key=key_name, cells=(None if unknown else size,)
            )
            saved[key_name] = Subselection(navigation.marked, chosen)
            marked |= {key_name}
        else:
            saved.pop(key_name, None)
        return replace(parent, subselections=saved, marked=marked)
    return replace(navigation, confirming=bool(navigation.marked))


def _open_warnings(navigation: Navigation, outcome: Outcome, analysis: Analysis) -> Navigation:
    menu = warnings_menu(analysis, navigation.ignored, navigation.texts)
    return replace(_open(replace(navigation, outcome=None), menu), report=outcome)


def _review_warnings(navigation: Navigation, report: Outcome, key: Key) -> Navigation:
    """Na lista dos avisos de um relatório, o ENTER ignora ou repõe o aviso do cursor e o BACKSPACE
    volta ao relatório."""
    if key is Key.BACK:
        return replace(_back(navigation), outcome=report, report=None)
    if key is Key.ENTER or key is Key.SPACE:
        assert report.analysis is not None  # só um relatório com avisos abre esta lista
        ignored = navigation.ignored ^ {navigation.item.label_key}
        menu = warnings_menu(report.analysis, ignored, navigation.texts)
        return replace(navigation, ignored=ignored, menus=(*navigation.menus[:-1], menu))
    if key.column is not None:
        return _sort(navigation, key.column)
    if key is Key.UP or key is Key.DOWN:
        return _move(navigation, -1 if key is Key.UP else 1)
    return navigation


def _navigate(navigation: Navigation, key: Key) -> Navigation:
    if navigation.report is not None:
        return _review_warnings(navigation, navigation.report, key)
    preview = navigation.item.preview
    if key is Key.LETTER_V and preview is not None and not is_blocked(navigation, navigation.item):
        return _open(navigation, preview())
    if navigation.menu.batch is not None and key in (Key.SPACE, Key.LETTER_A, Key.ENTER):
        return _mark(navigation, key)
    if key.column is not None:
        return _sort(navigation, key.column)
    if key is Key.UP:
        return _move(navigation, -1)
    if key is Key.DOWN:
        return _move(navigation, 1)
    if key is Key.ENTER:
        return _enter(navigation)
    if key is Key.BACK:
        return _back(navigation)
    return navigation


def _scroll(navigation: Navigation, key: Key, count: int) -> Navigation:
    position = navigation.analysis_position + (-1 if key is Key.UP else 1)
    return replace(navigation, analysis_position=max(0, min(position, count - 1)))


def _browse_changes(navigation: Navigation, comparison: Comparison, key: Key) -> Navigation:
    if key in (Key.ENTER, Key.BACK, Key.LETTER_D):
        return replace(navigation, showing_changes=False, analysis_position=0)
    if key in (Key.UP, Key.DOWN):
        return _scroll(navigation, key, len(comparison.changes))
    return navigation


def press(navigation: Navigation, key: Key) -> Navigation:
    if navigation.estimating:
        return navigation
    if navigation.outcome is not None:
        if navigation.notice is not None:  # um aviso por cima do relatório, a que se volta
            return replace(navigation, notice=None) if key is Key.BACK else navigation
        if navigation.showing_changes and navigation.comparison is not None:
            return _browse_changes(navigation, navigation.comparison, key)
        shortcut = _shortcut(navigation, key)
        if shortcut is not None:
            return _jump(navigation, shortcut)
        analysis = navigation.outcome.analysis
        if analysis is not None and is_analysis(navigation.item):
            if key is Key.LETTER_X and warnings_of(analysis):
                return _open_warnings(navigation, navigation.outcome, analysis)
            if key is Key.LETTER_D and navigation.comparison is not None:
                return replace(navigation, showing_changes=True, analysis_position=0)
            if key is Key.LETTER_E:
                return replace(navigation, export_requested=True)
        if analysis is not None and key in (Key.UP, Key.DOWN):
            return _scroll(navigation, key, len(report_rows(analysis)))
        if key is not Key.ENTER:
            return navigation
        if navigation.menu.defer_submenu_batches:
            stale = tuple(
                item.label_key
                for item in navigation.menu.items
                if item.estimate is not None
                and (item.label_key in navigation.marked or item.always_estimate)
            )
            return replace(
                navigation,
                outcome=None,
                marked=frozenset(),
                subselections={},
                to_estimate=stale,
            )
        # Só se volta a estimar o que acabou de ser limpo: o resto da tabela mantém-se
        item = navigation.item
        again = _estimable(navigation.menu) if item.runs_all else (item.label_key,)
        again = tuple(key for key in again if key in _estimable(navigation.menu))
        return _reload(replace(navigation, outcome=None, to_estimate=again, analysis_position=0))
    if navigation.confirming:
        return _answer_confirmation(navigation, key)
    if key is Key.QUIT:
        return replace(navigation, finished=True)
    if navigation.notice is not None:
        return _reload(replace(navigation, notice=None)) if key is Key.BACK else navigation
    return _navigate(navigation, key)


def finish_estimates(navigation: Navigation, estimates: Mapping[str, int | None]) -> Navigation:
    return replace(navigation, to_estimate=(), estimates={**navigation.estimates, **estimates})


def complete(navigation: Navigation, outcome: Outcome) -> Navigation:
    if outcome.quit_after:
        return replace(navigation, running=None, finished=True, closes_console=True)
    if outcome.notice is not None:
        return replace(navigation, running=None, notice=outcome.notice)
    went_wrong = bool(outcome.failures or outcome.admin_required)
    opens = navigation.item.opens
    if opens is not None and not went_wrong:
        return _open(replace(navigation, running=None), opens())
    if navigation.item.instant and not (went_wrong or outcome.rows):
        return replace(navigation, running=None)
    return replace(
        navigation,
        running=None,
        outcome=outcome,
        analysis_position=0,
        analyzed_at=None,
        comparison=None,
    )
