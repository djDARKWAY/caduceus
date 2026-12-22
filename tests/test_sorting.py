from dataclasses import replace

from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import Menu, MenuItem
from caduceus.controllers.menus import CLEANUP_MENU, MAIN_MENU
from caduceus.controllers.navigation import (
    Navigation,
    column_count,
    complete,
    display_order,
    loads_menu,
    press,
)
from caduceus.maintenance.actions import Outcome, Report

MAINTENANCE = 1
SIZE_COLUMNS = (("programs.column.size", 9),)


def table(*rows: tuple[str, int | None]) -> Navigation:
    """Uma tabela com duas colunas, o nome e o tamanho (como a dos programas instalados)."""
    items = tuple(MenuItem(f"program:{name}", label=name, cells=(size,)) for name, size in rows)
    return Navigation(
        menus=(MAIN_MENU, Menu("programs.title", items, SIZE_COLUMNS)), selected=(0, 0)
    )


def shown(navigation: Navigation) -> list[str | None]:
    return [navigation.menu.items[index].label for index in display_order(navigation)]


def test_size_sort_keeps_unknown_last() -> None:
    navigation = table(("Beta", 300), ("Alpha", None), ("Gamma", 100), ("Delta", 200))

    up = press(navigation, Key.COLUMN_2)
    down = press(up, Key.COLUMN_2)
    up_again = press(down, Key.COLUMN_2)

    assert shown(up) == ["Gamma", "Delta", "Beta", "Alpha"]
    assert shown(down) == ["Beta", "Delta", "Gamma", "Alpha"]
    assert shown(up_again) == shown(up)


def test_name_sort_ignores_case_and_reverses() -> None:
    navigation = table(("beta", 1), ("Alpha", 2), ("gamma", 3))

    up = press(navigation, Key.COLUMN_1)
    down = press(up, Key.COLUMN_1)

    assert shown(up) == ["Alpha", "beta", "gamma"]
    assert shown(down) == ["gamma", "beta", "Alpha"]


def test_new_column_starts_ascending() -> None:
    navigation = table(("beta", 1), ("Alpha", 2))
    sized_down = press(press(navigation, Key.COLUMN_2), Key.COLUMN_2)

    named = press(sized_down, Key.COLUMN_1)

    assert shown(named) == ["Alpha", "beta"]


def test_missing_column_key_does_nothing() -> None:
    navigation = table(("Alpha", 1))

    assert press(navigation, Key.COLUMN_3) == navigation


def test_column_keys_only_work_in_tables() -> None:
    main_menu = Navigation()

    assert column_count(MAIN_MENU) == 0
    assert press(main_menu, Key.COLUMN_1) == main_menu


def test_cursor_follows_the_shown_order() -> None:
    at_gamma = press(table(("Beta", 300), ("Alpha", None), ("Gamma", 100)), Key.COLUMN_2)

    assert shown(at_gamma) == ["Gamma", "Beta", "Alpha"]
    assert at_gamma.item.label == "Gamma"
    assert press(at_gamma, Key.DOWN).item.label == "Beta"
    assert press(at_gamma, Key.UP).item.label == "Alpha"


def test_sorting_keeps_the_menu_order() -> None:
    navigation = table(("Beta", 300), ("Alpha", 100))

    sorted_up = press(navigation, Key.COLUMN_2)

    assert sorted_up.menu is navigation.menu


def test_state_and_text_columns_sort() -> None:
    def option(name: str, enabled: bool, trigger: str) -> MenuItem:
        return MenuItem(f"task:{name}", label=name, state=lambda: enabled, cells=(trigger,))

    items = (
        option("A", False, "performance.tasks.boot"),
        option("B", True, "performance.tasks.logon"),
    )
    menu = Menu("performance.tasks.title", items, (("performance.tasks.column.trigger", 7),))
    texts = {"performance.tasks.boot": "Startup", "performance.tasks.logon": "Logon"}
    navigation = Navigation(menus=(MAIN_MENU, menu), selected=(0, 0), texts=texts)

    assert column_count(menu) == 3
    assert shown(press(navigation, Key.COLUMN_2)) == ["A", "B"]
    assert shown(press(press(navigation, Key.COLUMN_2), Key.COLUMN_2)) == ["B", "A"]
    assert shown(press(navigation, Key.COLUMN_3)) == ["B", "A"]  # Logon vem antes de Startup


def test_run_all_stays_last_when_sorting() -> None:
    estimates = {item.label_key: index for index, item in enumerate(CLEANUP_MENU.items)}
    navigation = Navigation(
        menus=(MAIN_MENU, CLEANUP_MENU), selected=(MAINTENANCE, 0), estimates=estimates
    )

    sorted_down = press(press(navigation, Key.COLUMN_2), Key.COLUMN_2)

    run_all = [i for i, item in enumerate(CLEANUP_MENU.items) if item.runs_all]
    assert display_order(sorted_down)[-len(run_all) :] == run_all
    assert display_order(sorted_down)[0] != 0
    assert sorted_down.menu is CLEANUP_MENU


def test_leaving_the_table_forgets_the_sort() -> None:
    sorted_up = press(table(("Beta", 1), ("Alpha", 2)), Key.COLUMN_1)

    assert press(sorted_up, Key.BACK).sort is None


def test_uninstall_keeps_sort_and_position() -> None:
    installed: dict[str, int] = {"A": 300, "B": 100, "C": 200}

    def program(name: str, size: int) -> MenuItem:
        def uninstall(_report: Report) -> Outcome:
            del installed[name]
            return Outcome(1, 0)

        return MenuItem(
            f"program:{name}", label=name, action=uninstall, cells=(size,), refreshes_menu=True
        )

    def loader() -> Menu:
        items = tuple(program(name, size) for name, size in installed.items())
        return Menu("programs.title", items, SIZE_COLUMNS)

    parent = Menu("maintenance.title", (MenuItem("programs.uninstall", submenu_loader=loader),))
    opened = press(Navigation(menus=(MAIN_MENU, parent), selected=(0, 0)), Key.ENTER)
    by_size = press(opened, Key.COLUMN_2)  # mostrado: B, C, A
    running = press(by_size, Key.ENTER)  # o cursor foi para B, a primeira mostrada
    assert running.running is not None
    done = complete(running, running.running(lambda _step: None))

    back = press(done, Key.ENTER)

    assert shown(back) == ["C", "A"]
    assert back.item.label == "C"


def test_sorting_moves_cursor_to_first_row() -> None:
    estimates = {
        item.label_key: index
        for index, item in enumerate(CLEANUP_MENU.items)
        if item.estimate is not None
    }
    navigation = Navigation(
        menus=(MAIN_MENU, CLEANUP_MENU), selected=(MAINTENANCE, 4), estimates=estimates
    )

    sorted_down = press(press(navigation, Key.COLUMN_2), Key.COLUMN_2)

    assert sorted_down.index == display_order(sorted_down)[0]


def test_update_all_stays_last_in_any_sort() -> None:
    def update_all(_report: Report) -> Outcome:
        return Outcome(2, 0)

    def app(name: str, version: str) -> MenuItem:
        return MenuItem(f"update:{name}", label=name, action=update_all, cells=(version, "9"))

    items = (
        app("A", "3"),
        app("B", "1"),
        MenuItem("updates.update_all", action=update_all, runs_all=True),
    )
    menu = Menu("programs.title", items, (("c", 8), ("l", 8)))
    navigation = Navigation(menus=(MAIN_MENU, menu), selected=(0, 0))

    by_version = press(navigation, Key.COLUMN_2)

    assert [menu.items[i].label_key for i in display_order(by_version)][-1] == "updates.update_all"
    assert press(replace(navigation, selected=(0, 2)), Key.ENTER).running is update_all


def test_list_loading_is_announced() -> None:
    def loader() -> Menu:
        return Menu("programs.title", ())

    parent = Menu("maintenance.title", (MenuItem("programs.uninstall", submenu_loader=loader),))
    closed = Navigation(menus=(MAIN_MENU, parent), selected=(0, 0))

    assert loads_menu(closed, Key.ENTER)
    assert not loads_menu(closed, Key.DOWN)
    assert not loads_menu(Navigation(), Key.ENTER)  # o menu principal não cria listas
