from collections.abc import Iterator

import pytest

from caduceus.analysis.findings import Analysis
from caduceus.controllers import tables
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import Menu, MenuItem
from caduceus.controllers.menus import (
    ANALYSIS_CHECKS_MENU,
    ANALYSIS_MENU,
    CLEANUP_MENU,
    MAIN_MENU,
    MAINTENANCE_MENU,
    PERFORMANCE_MENU,
    PROGRAMS_MENU,
    REPAIR_MENU,
)
from caduceus.controllers.navigation import (
    Navigation,
    complete,
    finish_estimates,
    loads_menu,
    press,
)
from caduceus.maintenance.actions import Outcome


@pytest.fixture(autouse=True)
def fictitious_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    """As listas que os atalhos abrem são fictícias, para os testes não dependerem do PC."""
    monkeypatch.setattr(tables, "list_startup_entries", list)
    monkeypatch.setattr(tables, "list_installed_programs", list)
    monkeypatch.setattr(tables, "list_store_apps", list)
    monkeypatch.setattr(tables, "list_upgradable", list)


def report(label_key: str) -> Navigation:
    """O relatório de uma área da análise, aberto como depois de a escolher no menu."""
    index = [item.label_key for item in ANALYSIS_CHECKS_MENU.items].index(label_key)
    navigation = Navigation(
        menus=(MAIN_MENU, ANALYSIS_MENU, ANALYSIS_CHECKS_MENU), selected=(0, 0, index)
    )
    return complete(navigation, Outcome(0, 0, analysis=Analysis(())))


def test_the_disk_report_opens_the_cleanup_menu_and_asks_for_its_estimates() -> None:
    jumped = press(report("analysis.disk"), Key.LETTER_C)

    assert jumped.menu is CLEANUP_MENU
    assert jumped.outcome is None
    assert jumped.estimating  # as estimativas calculam-se como ao abrir o menu à mão


def test_going_back_from_a_shortcut_passes_through_every_menu_on_the_way() -> None:
    jumped = finish_estimates(press(report("analysis.disk"), Key.LETTER_C), {})

    back_once = press(jumped, Key.BACK)
    back_twice = press(back_once, Key.BACK)

    assert back_once.menu is MAINTENANCE_MENU
    assert back_twice.menu is MAIN_MENU


def test_the_startup_report_opens_the_startup_programs() -> None:
    startup = report("analysis.startup")

    jumped = press(startup, Key.LETTER_S)

    assert loads_menu(startup, Key.LETTER_S)  # a lista cria-se ao abrir, e mostra o carregamento
    assert jumped.menu.title_key == "performance.startup.title"
    assert press(jumped, Key.BACK).menu is PERFORMANCE_MENU


def test_the_programs_report_opens_the_updates_with_u_and_the_installed_programs_with_i() -> None:
    programs = report("analysis.programs")

    updates = press(programs, Key.LETTER_U)
    installed = press(programs, Key.LETTER_I)

    assert updates.menu.title_key == "updates.title"
    assert installed.menu.title_key == "programs.title"
    assert press(updates, Key.BACK).menu is PROGRAMS_MENU
    assert loads_menu(programs, Key.LETTER_U) and loads_menu(programs, Key.LETTER_I)


@pytest.mark.parametrize("area", ["analysis.stability", "analysis.network"])
def test_the_stability_and_network_reports_open_the_repair_menu(area: str) -> None:
    assert press(report(area), Key.LETTER_R).menu is REPAIR_MENU


def test_a_shortcut_to_a_menu_that_is_not_created_on_opening_does_not_show_the_loading() -> None:
    assert not loads_menu(report("analysis.disk"), Key.LETTER_C)


@pytest.mark.parametrize(
    ("area", "key"),
    [
        ("analysis.memory", Key.LETTER_C),  # a memória não tem atalhos
        ("analysis.disk", Key.LETTER_U),  # e cada área só tem os seus
        ("analysis.startup", Key.LETTER_I),
        ("analysis.programs", Key.LETTER_S),
    ],
)
def test_a_key_that_is_not_a_shortcut_of_the_report_does_nothing(area: str, key: Key) -> None:
    shown = report(area)

    assert press(shown, key) == shown
    assert not loads_menu(shown, key)


def test_enter_still_closes_the_report_of_an_area_that_has_shortcuts() -> None:
    closed = press(report("analysis.programs"), Key.ENTER)

    assert closed.outcome is None and closed.menu is ANALYSIS_CHECKS_MENU


def _items_along(path: tuple[str, ...]) -> Iterator[MenuItem]:
    menu: Menu | None = MAIN_MENU
    for label_key in path:
        assert menu is not None, f"{label_key} não está num submenu fixo"
        item = next(item for item in menu.items if item.label_key == label_key)
        yield item
        menu = item.submenu


def test_every_shortcut_path_leads_through_existing_options_to_a_menu() -> None:
    shortcuts = [shortcut for item in ANALYSIS_CHECKS_MENU.items for shortcut in item.shortcuts]

    assert shortcuts
    for shortcut in shortcuts:
        *_, last = _items_along(shortcut.path)
        assert last.submenu is not None or last.submenu_loader is not None
    # Duas áreas podem partilhar um atalho, mas uma tecla leva sempre ao mesmo sítio
    assert len({shortcut.key for shortcut in shortcuts}) == len(set(shortcuts))
