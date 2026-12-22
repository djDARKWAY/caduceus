from collections.abc import Sequence
from dataclasses import replace

import pytest

from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem
from caduceus.controllers.menus import (
    ANALYSIS_MENU,
    CLEANUP_MENU,
    MAIN_MENU,
    MAINTENANCE_MENU,
    PERFORMANCE_MENU,
    SAFE_MODE_MENU,
    SETTINGS_MENU,
)
from caduceus.controllers.navigation import (
    Navigation,
    complete,
    display_order,
    finish_estimates,
    press,
    selected_size,
)
from caduceus.maintenance.actions import Action, Outcome, Report
from caduceus.maintenance.free_space.previous_windows import clean_previous_windows
from caduceus.maintenance.free_space.recycle_bin import empty_recycle_bin
from caduceus.settings import Settings

SCAN, MAINTENANCE, _SETTINGS, EXIT = range(4)
WINDOWS_OLD_OPTION = next(
    index for index, item in enumerate(CLEANUP_MENU.items) if item.action is clean_previous_windows
)
RECYCLE_BIN_OPTION = next(
    index for index, item in enumerate(CLEANUP_MENU.items) if item.action is empty_recycle_bin
)
RISKY_OPTIONS = {index for index, item in enumerate(CLEANUP_MENU.items) if item.risky}


def press_all(*keys: Key, safe_mode: bool = False) -> Navigation:
    """Carrega as teclas, dando por calculadas as estimativas que o menu da limpeza pede."""
    navigation = Navigation(settings=Settings(safe_mode=safe_mode))
    for key in keys:
        navigation = press(navigation, key)
        if navigation.estimating:
            navigation = finish_estimates(navigation, {})
    return navigation


def open_temp_files_action() -> Navigation:
    return press_all(*CLEANUP_PATH, Key.SPACE, Key.ENTER, Key.ENTER)


def test_down_on_the_last_option_goes_to_the_first() -> None:
    selectable = [item for item in MAIN_MENU.items if not item.only_without_admin]

    assert press_all(*[Key.DOWN] * len(selectable)).index == 0


def test_up_on_the_first_option_goes_to_the_last() -> None:
    assert press_all(Key.UP).index == len(MAIN_MENU.items) - 1


def test_enter_on_manual_maintenance_opens_its_menu() -> None:
    navigation = press_all(*[Key.DOWN] * MAINTENANCE, Key.ENTER)
    assert navigation.menu is MAINTENANCE_MENU
    assert navigation.index == 0


def test_enter_on_free_up_space_opens_the_cleanup_menu() -> None:
    navigation = press_all(*[Key.DOWN] * MAINTENANCE, Key.ENTER, Key.ENTER)
    assert navigation.menu is CLEANUP_MENU


def test_backspace_returns_to_the_previous_menu_with_its_selection() -> None:
    navigation = press_all(*[Key.DOWN] * MAINTENANCE, Key.ENTER, Key.BACK)
    assert navigation.menu is MAIN_MENU
    assert navigation.index == MAINTENANCE


def test_backspace_on_the_main_menu_changes_nothing() -> None:
    assert press_all(Key.BACK) == press_all()


def test_option_without_a_screen_shows_a_notice_that_only_backspace_closes() -> None:
    menu = Menu("unfinished", (MenuItem("unfinished.option"),))
    navigation = press(Navigation(menus=(menu,)), Key.ENTER)
    assert navigation.notice
    assert press(navigation, Key.BACK).notice is None
    for key in (Key.OTHER, Key.ENTER, Key.UP, Key.DOWN):
        assert press(navigation, key) == navigation
    assert press(navigation, Key.QUIT).finished
    assert press(navigation, Key.BACK).menu is menu


def test_full_analysis_asks_for_confirmation_before_running() -> None:
    navigation = press_all(Key.ENTER, Key.DOWN, Key.DOWN, Key.ENTER)
    assert navigation.menu is ANALYSIS_MENU and navigation.confirming
    assert navigation.running is None
    assert press(navigation, Key.BACK).running is None
    assert press(navigation, Key.ENTER).running is ANALYSIS_MENU.items[-1].action


def test_cleanup_requires_marking_and_confirmation() -> None:
    unmarked = press_all(*CLEANUP_PATH, Key.ENTER)
    assert unmarked.running is None and not unmarked.confirming
    assert open_temp_files_action().running is not None


def test_a_finished_action_shows_its_outcome_until_enter_is_pressed() -> None:
    outcome = Outcome(items=2, bytes_freed=100)

    navigation = complete(open_temp_files_action(), outcome)
    assert navigation.running is None
    assert navigation.outcome is outcome

    dismissed = press(navigation, Key.ENTER)
    assert dismissed.outcome is None
    assert dismissed.menu is CLEANUP_MENU


def test_enter_on_exit_finishes() -> None:
    assert press_all(*[Key.DOWN] * EXIT, Key.ENTER).finished


def test_quit_finishes_from_any_menu() -> None:
    navigation = press_all(*[Key.DOWN] * MAINTENANCE, Key.ENTER, Key.QUIT)
    assert navigation.finished


def test_other_keys_change_nothing() -> None:
    assert press_all(Key.OTHER) == press_all()


@pytest.mark.parametrize("key", [Key.UP, Key.DOWN, Key.BACK, Key.QUIT, Key.OTHER])
def test_only_enter_leaves_the_outcome_screen(key: Key) -> None:
    navigation = complete(open_temp_files_action(), Outcome(items=2, bytes_freed=100))

    assert press(navigation, key) == navigation


def open_windows_old_confirmation() -> Navigation:
    return press_all(
        *[Key.DOWN] * MAINTENANCE,
        Key.ENTER,
        Key.ENTER,
        *[Key.DOWN] * WINDOWS_OLD_OPTION,
        Key.SPACE,
        Key.ENTER,
    )


def test_an_action_with_a_warning_asks_for_confirmation_before_running() -> None:
    navigation = open_windows_old_confirmation()

    assert navigation.confirming
    assert navigation.running is None


def test_enter_confirms_and_runs_the_action() -> None:
    navigation = press(open_windows_old_confirmation(), Key.ENTER)

    assert not navigation.confirming
    assert navigation.running is not None
    assert navigation.marked == {"cleanup.previous_windows"}


def test_backspace_cancels_the_confirmation_without_running_anything() -> None:
    navigation = press(open_windows_old_confirmation(), Key.BACK)

    assert not navigation.confirming
    assert navigation.running is None
    assert navigation.menu is CLEANUP_MENU


@pytest.mark.parametrize("key", [Key.UP, Key.DOWN, Key.QUIT, Key.OTHER])
def test_only_enter_and_backspace_answer_the_confirmation(key: Key) -> None:
    navigation = open_windows_old_confirmation()

    assert press(navigation, key) == navigation


CLEANUP_PATH = (*[Key.DOWN] * MAINTENANCE, Key.ENTER, Key.ENTER)
SETTINGS_PATH = (*[Key.DOWN] * _SETTINGS, Key.ENTER)


def test_safe_mode_is_on_by_default() -> None:
    assert Navigation().settings.safe_mode


def test_with_safe_mode_on_the_cursor_skips_the_risky_options_in_both_directions() -> None:
    first = press_all(*CLEANUP_PATH, safe_mode=True)
    visited_down = [first.index]
    navigation = first
    for _ in range(len(CLEANUP_MENU.items)):
        navigation = press(navigation, Key.DOWN)
        visited_down.append(navigation.index)
    visited_up = [first.index]
    navigation = first
    for _ in range(len(CLEANUP_MENU.items)):
        navigation = press(navigation, Key.UP)
        visited_up.append(navigation.index)

    assert not RISKY_OPTIONS & set(visited_down + visited_up)
    assert len(set(visited_down)) == len(CLEANUP_MENU.items) - len(RISKY_OPTIONS)


def test_with_safe_mode_off_the_cursor_reaches_windows_old() -> None:
    navigation = press_all(*CLEANUP_PATH, *[Key.DOWN] * WINDOWS_OLD_OPTION)

    assert navigation.index == WINDOWS_OLD_OPTION


def test_a_blocked_option_does_nothing_even_if_the_state_points_at_it() -> None:
    at_windows_old = replace(
        press_all(*CLEANUP_PATH, safe_mode=True), selected=(1, 0, WINDOWS_OLD_OPTION)
    )

    assert press(at_windows_old, Key.ENTER) == at_windows_old


def test_safe_mode_does_not_block_the_harmless_actions() -> None:
    navigation = press_all(*CLEANUP_PATH, Key.SPACE, Key.ENTER, Key.ENTER, safe_mode=True)

    assert navigation.running is not None


def test_the_recycle_bin_requires_confirmation_even_with_safe_mode_on() -> None:
    # Com o Modo seguro ligado, o cursor salta as opÃ§Ãµes arriscadas que vÃªm antes
    moves = RECYCLE_BIN_OPTION - len([i for i in RISKY_OPTIONS if i < RECYCLE_BIN_OPTION])
    navigation = press_all(*CLEANUP_PATH, *[Key.DOWN] * moves, Key.SPACE, Key.ENTER, safe_mode=True)

    assert navigation.confirming
    assert navigation.running is None
    assert press(navigation, Key.ENTER).running is not None


def test_the_recycle_bin_is_the_last_cleanup_so_it_also_empties_what_the_others_leave() -> None:
    actions = [item.action for item in CLEANUP_MENU.items if item.action is not None]

    assert actions[-1] is empty_recycle_bin


def test_with_safe_mode_off_windows_old_asks_for_confirmation() -> None:
    navigation = press_all(
        *CLEANUP_PATH, *[Key.DOWN] * WINDOWS_OLD_OPTION, Key.SPACE, Key.ENTER, safe_mode=False
    )

    assert navigation.confirming


def test_enter_on_the_safe_mode_setting_opens_the_on_and_off_options() -> None:
    opened = press_all(*SETTINGS_PATH, safe_mode=True)

    options = press(opened, Key.ENTER)

    assert options.menu is SAFE_MODE_MENU
    assert options.settings.safe_mode


def test_choosing_off_and_then_on_changes_safe_mode_and_returns_to_the_settings() -> None:
    options = press(press_all(*SETTINGS_PATH, safe_mode=True), Key.ENTER)

    off = press(press(options, Key.DOWN), Key.ENTER)
    on_again = press(press(off, Key.ENTER), Key.ENTER)  # o submenu abre no ON

    assert not off.settings.safe_mode
    assert off.menu is SETTINGS_MENU
    assert on_again.settings.safe_mode
    assert on_again.menu is SETTINGS_MENU


def test_opening_the_cleanup_menu_asks_for_the_estimates_and_ignores_keys_meanwhile() -> None:
    navigation = Navigation()
    for key in (*[Key.DOWN] * MAINTENANCE, Key.ENTER, Key.ENTER):
        navigation = press(navigation, key)

    assert navigation.estimating
    assert press(navigation, Key.BACK) == navigation

    estimated = finish_estimates(navigation, {"cleanup.caches": 5})
    assert not estimated.estimating
    assert estimated.estimates == {"cleanup.caches": 5}


def test_finishing_a_new_estimate_keeps_the_others() -> None:
    navigation = finish_estimates(press_all(*CLEANUP_PATH), {"cleanup.caches": 5, "cleanup.x": 7})

    updated = finish_estimates(navigation, {"cleanup.caches": 0})

    assert updated.estimates == {"cleanup.caches": 0, "cleanup.x": 7}


def test_after_an_action_estimates_are_refreshed_and_marks_cleared() -> None:
    finished = complete(open_temp_files_action(), Outcome(items=2, bytes_freed=100))

    updated = press(finished, Key.ENTER)
    assert "cleanup.temp_and_caches" in updated.to_estimate
    assert not updated.marked


def open_run_all(safe_mode: bool) -> Navigation:
    return press_all(*CLEANUP_PATH, Key.LETTER_A, Key.UP, Key.ENTER, safe_mode=safe_mode)


@pytest.mark.parametrize("safe_mode", [True, False])
def test_running_all_cleanups_always_asks_for_confirmation(safe_mode: bool) -> None:
    navigation = open_run_all(safe_mode)

    assert navigation.confirming
    assert navigation.running is None


@pytest.mark.parametrize("safe_mode", [True, False])
def test_cancelling_the_confirmation_of_run_all_runs_nothing(safe_mode: bool) -> None:
    navigation = press(open_run_all(safe_mode), Key.BACK)

    assert not navigation.confirming
    assert navigation.running is None


def test_confirming_run_all_starts_one_combined_action() -> None:
    navigation = press(open_run_all(safe_mode=False), Key.ENTER)

    assert navigation.running is not None
    assert not navigation.confirming


@pytest.mark.parametrize("safe_mode", [True, False])
def test_cleanup_runs_only_marked_actions_allowed_by_safe_mode(safe_mode: bool) -> None:
    added = {"cleanup.recent_history", "cleanup.previous_windows", "cleanup.temp_and_caches"}

    def cleanup(_report: Report) -> Outcome:
        return Outcome(0, 0)

    items = tuple(
        replace(item, action=cleanup) for item in CLEANUP_MENU.items if item.label_key in added
    )
    menu = replace(CLEANUP_MENU, items=items)
    navigation = Navigation(menus=(menu,), settings=Settings(safe_mode=safe_mode))
    navigation = press(navigation, Key.LETTER_A)
    navigation = press(navigation, Key.SPACE)  # remove the first row
    running = press(press(navigation, Key.ENTER), Key.ENTER)

    assert running.running is not None
    expected = {"cleanup.recent_history"}
    if not safe_mode:
        expected.add("cleanup.previous_windows")
    assert {row.label_key for row in running.running(lambda _: None).rows} == expected


def test_submenu_selection_is_deferred_and_combined_with_other_cleanups() -> None:
    ran: list[str] = []

    def action(name: str) -> Action:
        def run(_report: Report) -> Outcome:
            ran.append(name)
            return Outcome(1, 0)

        return run

    def choose(marked: Sequence[MenuItem]) -> MenuItem:
        return MenuItem("child", action=action(",".join(item.label_key for item in marked)))

    child = Menu(
        "child", (MenuItem("one", cells=(10,)), MenuItem("two", cells=(20,))), batch=choose
    )
    menu = replace(
        CLEANUP_MENU,
        items=(
            MenuItem("direct", action=action("direct")),
            MenuItem("child", submenu=child),
            MenuItem("cleanup.selected", runs_all=True),
        ),
    )
    navigation = Navigation(menus=(menu,), estimates={"direct": 25})
    for key in (Key.SPACE, Key.DOWN, Key.ENTER, Key.SPACE, Key.DOWN, Key.SPACE, Key.ENTER):
        navigation = press(navigation, key)
    assert navigation.menu is menu
    assert selected_size(navigation) == (55, 0)
    assert not ran and navigation.running is None
    reopened = press(navigation, Key.ENTER)
    assert reopened.marked == {"one", "two"}
    navigation = press(press(reopened, Key.SPACE), Key.BACK)
    assert selected_size(navigation) == (55, 0)
    navigation = press(press(navigation, Key.DOWN), Key.ENTER)
    assert navigation.confirming and not ran
    running = press(navigation, Key.ENTER)
    assert running.running is not None
    running.running(lambda _: None)
    assert ran == ["direct", "one,two"]


def test_fast_run_all_skips_the_slow_cleanups() -> None:
    ran: list[str] = []

    def action_named(name: str) -> Action:
        def action(_report: Report) -> Outcome:
            ran.append(name)
            return Outcome(items=0, bytes_freed=0)

        return action

    menu = Menu(
        "test",
        (
            MenuItem("quick", action=action_named("quick")),
            MenuItem("slow", action=action_named("slow"), slow=True),
            MenuItem("fast", runs_all=True, skips_slow=True),
        ),
    )

    navigation = press(Navigation(menus=(menu,), selected=(2,)), Key.ENTER)
    assert navigation.running is not None
    navigation.running(lambda _: None)

    assert ran == ["quick"]


def test_after_run_all_every_estimate_is_calculated_again() -> None:
    finished = complete(open_run_all(safe_mode=False), Outcome(items=0, bytes_freed=0))

    assert len(press(finished, Key.ENTER).to_estimate) == sum(
        item.estimate is not None for item in CLEANUP_MENU.items
    )


def test_safe_mode_blocks_a_risky_option_before_its_submenu_opens() -> None:
    submenu = Menu("sub", (MenuItem("inside"),))
    navigation = Navigation(
        menus=(Menu("test", (MenuItem("risky", submenu, risky=True),)),),
        settings=Settings(safe_mode=True),
    )

    assert press(navigation, Key.ENTER) == navigation


def blocked_by_admin_menu(administrator: bool) -> Navigation:
    def option(label: str, admin: AdminNeed | None) -> MenuItem:
        return MenuItem(label, label=label, action=lambda _report: Outcome(0, 0), admin=admin)

    items = (option("a", None), option("b", AdminNeed.ALL), option("c", AdminNeed.SOME))
    return Navigation(
        menus=(MAIN_MENU, Menu("performance.title", items)),
        selected=(0, 0),
        settings=Settings(safe_mode=False),
        administrator=administrator,
    )


def test_without_administrator_the_cursor_skips_what_needs_it_and_never_opens_a_result() -> None:
    navigation = blocked_by_admin_menu(administrator=False)

    visited = [navigation.index]
    for _ in range(3):
        navigation = press(navigation, Key.DOWN)
        visited.append(navigation.index)

    assert visited == [0, 2, 0, 2]
    assert press(replace(navigation, selected=(0, 1)), Key.ENTER).running is None


def test_with_administrator_everything_can_be_selected() -> None:
    navigation = blocked_by_admin_menu(administrator=True)

    assert press(navigation, Key.DOWN).index == 1


def instant_menu(outcome: Outcome) -> Navigation:
    item = MenuItem("startup:test", label="Example", action=lambda _report: outcome, instant=True)
    return Navigation(
        menus=(MAIN_MENU, Menu("performance.startup.title", (item,))), selected=(0, 0)
    )


def test_an_instant_action_that_works_goes_straight_back_to_the_list() -> None:
    running = press(instant_menu(Outcome(0, 0)), Key.ENTER)
    assert running.running is not None

    done = complete(running, Outcome(0, 0))

    assert done.running is None
    assert done.outcome is None


def test_an_instant_action_that_goes_wrong_shows_its_result() -> None:
    running = press(instant_menu(Outcome(0, 0)), Key.ENTER)

    done = complete(running, Outcome(0, 0, admin_required=("Example",)))

    assert done.outcome is not None


def test_a_menu_created_when_it_is_opened_is_loaded_on_every_entry() -> None:
    loaded: list[str] = []

    def loader() -> Menu:
        loaded.append("loaded")
        return Menu("performance.startup.title", (MenuItem("performance.startup.none"),))

    parent = Menu("performance.title", (MenuItem("performance.startup", submenu_loader=loader),))
    navigation = Navigation(menus=(MAIN_MENU, parent), selected=(0, 0))

    opened = press(navigation, Key.ENTER)
    reopened = press(press(opened, Key.BACK), Key.ENTER)

    assert opened.menu.title_key == "performance.startup.title"
    assert reopened.menu.title_key == "performance.startup.title"
    assert loaded == ["loaded", "loaded"]


def list_menu(*risky: bool) -> Navigation:
    def option(index: int, is_risky: bool) -> MenuItem:
        return MenuItem(
            f"startup:{index}",
            label=str(index),
            action=lambda _report: Outcome(0, 0),
            risky=is_risky,
        )

    items = tuple(option(index, is_risky) for index, is_risky in enumerate(risky))
    startup = MenuItem("performance.startup", submenu=Menu("performance.startup.title", items))
    parent = Menu("performance.title", (startup,))
    settings = Settings(safe_mode=True)
    return Navigation(menus=(MAIN_MENU, parent), selected=(0, 0), settings=settings)


def test_with_safe_mode_on_the_cursor_skips_the_options_that_need_it_off() -> None:
    navigation = press(list_menu(False, True, True, False), Key.ENTER)

    visited = [navigation.index]
    for _ in range(4):
        navigation = press(navigation, Key.DOWN)
        visited.append(navigation.index)

    assert visited == [0, 3, 0, 3, 0]


def test_a_list_where_everything_needs_safe_mode_off_stays_closed_and_says_why() -> None:
    navigation = list_menu(True, True)

    opened = press(navigation, Key.ENTER)

    assert opened.menu == navigation.menu
    assert opened.notice == "notice.nothing_selectable"


def settings_at_restart(administrator: bool) -> Navigation:
    restart = next(i for i, item in enumerate(SETTINGS_MENU.items) if item.only_without_admin)
    return Navigation(
        menus=(MAIN_MENU, SETTINGS_MENU), selected=(_SETTINGS, restart), administrator=administrator
    )


def test_restart_as_administrator_is_offered_only_without_administrator() -> None:
    without = press(settings_at_restart(administrator=False), Key.ENTER)
    with_admin = settings_at_restart(administrator=True)

    assert without.running is not None
    assert press(with_admin, Key.ENTER) == with_admin


def test_when_the_restart_goes_ahead_the_app_closes_without_a_result() -> None:
    running = press(settings_at_restart(administrator=False), Key.ENTER)

    done = complete(running, Outcome(0, 0, quit_after=True))

    assert done.finished
    assert done.closes_console
    assert done.outcome is None


def test_when_the_user_declines_the_windows_prompt_a_notice_is_shown() -> None:
    running = press(settings_at_restart(administrator=False), Key.ENTER)

    done = complete(running, Outcome(0, 0, notice="notice.restart_cancelled"))

    assert not done.finished
    assert done.notice == "notice.restart_cancelled"


def test_after_an_uninstall_the_list_is_created_again_without_the_program() -> None:
    installed = ["Alpha", "Beta", "Gamma"]

    def program(name: str) -> MenuItem:
        def uninstall(_report: Report) -> Outcome:
            installed.remove(name)
            return Outcome(1, 0)

        return MenuItem(f"program:{name}", label=name, action=uninstall, refreshes_menu=True)

    def loader() -> Menu:
        return Menu("programs.title", tuple(program(name) for name in installed))

    parent = Menu("maintenance.title", (MenuItem("apps.programs", submenu_loader=loader),))
    start = Navigation(menus=(MAIN_MENU, parent), selected=(0, 0))
    navigation = press(press(start, Key.ENTER), Key.DOWN)
    running = press(navigation, Key.ENTER)
    assert running.running is not None
    done = complete(running, running.running(lambda _step: None))

    back = press(done, Key.ENTER)

    assert [item.label for item in back.menu.items] == ["Alpha", "Gamma"]
    assert back.item.label == "Gamma"


def test_without_administrator_the_scheduled_tasks_cannot_even_be_opened() -> None:
    position = next(
        i for i, item in enumerate(PERFORMANCE_MENU.items) if item.label_key == "performance.tasks"
    )
    navigation = Navigation(
        menus=(MAIN_MENU, PERFORMANCE_MENU), selected=(0, position), administrator=False
    )

    assert press(navigation, Key.ENTER) == navigation


def test_without_administrator_what_needs_it_is_not_shown_at_all() -> None:
    navigation = blocked_by_admin_menu(administrator=False)

    assert display_order(navigation) == [0, 2]
    assert display_order(press(navigation, Key.COLUMN_1)) == [0, 2]


def test_with_administrator_what_needs_it_is_shown() -> None:
    assert display_order(blocked_by_admin_menu(administrator=True)) == [0, 1, 2]
