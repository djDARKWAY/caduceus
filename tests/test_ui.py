import io
import winreg
from dataclasses import replace

import pytest
from rich.console import Console

from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped
from caduceus.config import SELECTED_STYLE, WINDOW_LINES
from caduceus.controllers import tables
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem, item_label
from caduceus.controllers.menus import (
    ANALYSIS_CHECKS_MENU,
    ANALYSIS_MENU,
    CLEANUP_MENU,
    MAIN_MENU,
    PERFORMANCE_MENU,
    SETTINGS_MENU,
)
from caduceus.controllers.navigation import Navigation, complete, press
from caduceus.controllers.tables import programs_menu, startup_menu, updates_menu
from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.apps.installed_programs import InstalledProgram
from caduceus.maintenance.apps.winget_upgrades import UpgradableApp
from caduceus.maintenance.performance import power_plan
from caduceus.maintenance.performance.optimize_drives import Drive
from caduceus.maintenance.performance.startup_programs import StartupEntry, StartupSource
from caduceus.settings import Settings
from caduceus.ui import render
from caduceus.ui.i18n import load_texts
from caduceus.ui.palette import ACCENT, WARNING
from caduceus.ui.render import format_estimate, format_size


@pytest.fixture(autouse=True)
def fictitious_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    """As listas dos menus são fictícias, para os testes não dependerem do que a máquina tem."""
    startup = [
        StartupEntry(f"app{n}", f"App {n:02}", rf"C:\Apps\app{n}.exe", StartupSource.RUN_USER, None)
        for n in range(25)
    ]
    programs = [
        InstalledProgram(
            f"Program {n:02}",
            "Maker",
            "1.0",
            "",
            (n + 1) * 1024,
            rf"C:\Apps\un{n}.exe",
            winreg.HKEY_CURRENT_USER,
            f"Software\\CaduceusTests\\program{n}",
        )
        for n in range(25)
    ]
    upgrades = [UpgradableApp(f"Program {n:02}", f"Maker.P{n}", "1.0", "2.0") for n in range(25)]
    monkeypatch.setattr(tables, "list_startup_entries", lambda: startup)
    monkeypatch.setattr(tables, "list_installed_programs", lambda: programs)
    monkeypatch.setattr(tables, "list_store_apps", list)
    monkeypatch.setattr(tables, "list_upgradable", lambda: upgrades)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (1023, "1023 B"),
        (1536, "1.5 KB"),
        (5 * 1024**2, "5.0 MB"),
        (2 * 1024**3, "2.0 GB"),
        (3 * 1024**4, "3.0 TB"),
    ],
)
def test_sizes_are_shown_in_the_largest_fitting_unit(size: int, expected: str) -> None:
    assert format_size(size) == expected


@pytest.mark.parametrize(
    ("estimate", "expected"),
    [(None, "—"), (0, "0 B"), (1536, "~1.5 KB"), (2 * 1024**3, "~2.0 GB")],
)
def test_the_estimated_gain_is_shown_as_approximate_or_unknown(
    estimate: int | None, expected: str
) -> None:
    assert format_estimate(estimate) == expected


def test_an_option_blocked_by_safe_mode_is_shown_dimmed_even_when_selected() -> None:
    texts = load_texts("en")
    item = PERFORMANCE_MENU.items[0]

    assert render._render_option(texts, item, True, Settings(), blocked=True).style == "dim"
    assert render._render_option(texts, item, True, Settings()).style == SELECTED_STYLE


def test_an_option_created_at_runtime_shows_its_own_name() -> None:
    texts = load_texts("en")
    item = MenuItem("startup:run_user:Example", label="Example app")

    assert item_label(texts, item) == "Example app"
    assert item_label(texts, MenuItem("menu.exit")) == texts["menu.exit"]


@pytest.mark.parametrize(
    ("count", "index", "expected"),
    [(5, 4, range(0, 5)), (30, 0, range(0, 10)), (30, 15, range(10, 20)), (30, 29, range(20, 30))],
)
def test_the_list_scrolls_to_keep_the_selected_row_visible(
    count: int, index: int, expected: range
) -> None:
    assert render._visible_rows(count, index) == expected


def screen_lines(navigation: Navigation, height: int = WINDOW_LINES) -> list[str]:
    console = Console(width=120, height=height, record=True, file=io.StringIO())
    console.print(render.render_screen(load_texts("en"), navigation))
    return console.export_text().splitlines()


def test_the_power_plan_option_shows_the_current_plan_beside_its_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(power_plan, "_active_scheme", lambda: power_plan._BALANCED)
    index = next(
        i
        for i, item in enumerate(PERFORMANCE_MENU.items)
        if item.label_key == "performance.power_plan"
    )
    navigation = Navigation(menus=(PERFORMANCE_MENU,), selected=(index,))

    line = next(line for line in screen_lines(navigation) if "Power plan" in line)
    assert line.lstrip().startswith("Power plan BALANCED")

    submenu = screen_lines(press(navigation, Key.ENTER))
    assert any("BALANCED ON" in line for line in submenu)
    assert any("HIGH OFF" in line for line in submenu)

    monkeypatch.setattr(power_plan, "_active_scheme", lambda: power_plan._HIGH)
    line = next(line for line in screen_lines(navigation) if "Power plan" in line)
    assert line.lstrip().startswith("Power plan HIGH")


@pytest.mark.parametrize("selected", [0, 12, 24])
def test_the_run_all_options_stay_visible_while_only_the_table_scrolls(selected: int) -> None:
    programs = Navigation(menus=(MAIN_MENU, updates_menu()), selected=(0, selected))
    cleanup = Navigation(menus=(MAIN_MENU, CLEANUP_MENU), selected=(0, selected % 5))

    for navigation, pinned in (
        (programs, ["► UPDATE ALL"]),
        (cleanup, ["► CLEAN SELECTED"]),
    ):
        lines = screen_lines(navigation)

        assert len(lines) == WINDOW_LINES
        for text in pinned:
            assert any(text in line for line in lines)


def test_the_pinned_options_come_after_the_last_row_of_the_table_and_the_cursor_reaches_them() -> (
    None
):
    programs = Navigation(menus=(MAIN_MENU, updates_menu()), selected=(0, 24))
    last_row = press(programs, Key.DOWN)

    assert last_row.item.runs_all
    lines = screen_lines(last_row)
    assert any("Program 24" in line for line in lines)  # a tabela mostra o seu fim
    assert not any("Program 00" in line for line in lines)


def test_the_run_all_options_share_the_same_style_and_name_case() -> None:
    texts = load_texts("en")

    assert render._pinned_style(False) == f"bold {ACCENT}"
    for key in ("cleanup.selected", "updates.update_all"):
        assert texts[key] == texts[key].upper()


def test_cleanup_menu_shows_the_size_of_only_marked_actions() -> None:
    navigation = Navigation(
        menus=(CLEANUP_MENU,),
        estimates={"cleanup.temp_and_caches": 5 * 1024**2, "cleanup.caches": 9 * 1024**2},
    )
    marked = press(navigation, Key.SPACE)
    lines = screen_lines(marked)
    selected = next(line for line in lines if "CLEAN SELECTED" in line)
    assert "~5.0 MB" in selected and "9.0 MB" not in selected
    assert any("[x] Clean Windows temp" in line for line in lines)


def test_the_drive_table_shows_media_type_size_and_free_space(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drive = Drive("C", "Windows", "drive0", "SSD", 2 * 1024**3, 1024**3)
    monkeypatch.setattr(tables, "list_drives", lambda: [drive])
    navigation = Navigation(menus=(tables.drives_menu(),))

    lines = screen_lines(navigation)

    assert any(
        all(heading in line for heading in ("Drive", "Type", "Size", "Free")) for line in lines
    )
    row = next(line for line in lines if "C: Windows" in line and "2.0 GB" in line)
    assert "SSD" in row and "1.0 GB" in row and "~" not in row


def test_restart_as_administrator_is_shown_only_without_administrator() -> None:
    def settings(administrator: bool) -> str:
        navigation = Navigation(
            menus=(MAIN_MENU, SETTINGS_MENU), selected=(2, 0), administrator=administrator
        )
        return "\n".join(screen_lines(navigation))

    without = settings(administrator=False)
    with_admin = settings(administrator=True)

    assert "Restart as administrator" in without
    assert "Restart as administrator" not in with_admin


def test_a_text_cell_without_a_translation_is_shown_as_it_is() -> None:
    items = (MenuItem("store.item", label="Some App", cells=("0.20.65.0",)),)
    table = Menu("programs.title", items, (("programs.column.version", 14),))

    lines = screen_lines(Navigation(menus=(MAIN_MENU, table), selected=(0, 0)))

    assert any("Some App" in line and "0.20.65.0" in line for line in lines)


def test_the_sort_key_appears_in_the_controls_of_the_tables_only() -> None:
    programs = Navigation(menus=(MAIN_MENU, programs_menu()), selected=(0, 0))

    assert "1-3 Sort" in screen_lines(programs)[-2]
    assert "Sort" not in screen_lines(Navigation())[-2]


def test_the_sorted_column_shows_the_direction_in_its_title() -> None:
    programs = Navigation(menus=(MAIN_MENU, programs_menu()), selected=(0, 0))
    by_size = press(press(programs, Key.COLUMN_3), Key.COLUMN_3)

    assert any("Size ▼" in line for line in screen_lines(by_size))
    assert not any("▲" in line or "▼" in line for line in screen_lines(programs))


def test_the_controls_stay_above_a_free_last_line_whatever_the_screen_shows() -> None:
    main_menu = Navigation()
    startup_list = Navigation(menus=(MAIN_MENU, startup_menu()), selected=(0, 0))
    scrolled = replace(startup_list, selected=(0, len(startup_list.menu.items) - 1))
    programs_list = Navigation(menus=(MAIN_MENU, programs_menu()), selected=(0, 0))

    for navigation in (main_menu, startup_list, scrolled, programs_list):
        lines = screen_lines(navigation)

        assert lines[-2].startswith("  ↑ Up")
        assert not lines[-1].strip()
        assert len(lines) == WINDOW_LINES


def test_an_area_report_shows_its_state_and_reference_without_side_notes() -> None:
    analysis = Analysis(
        (
            Finding(
                "analysis.disk.free",
                "analysis.disk.free.result",
                Status.ATTENTION,
                {
                    "drive": "C:",
                    "free": 15 * 1024**3,
                    "size": 100 * 1024**3,
                    "percent": "15",
                    "attention": "20",
                    "problem": "10",
                },
                reference_key="analysis.reference.low_percent",
            ),
            Finding(
                "analysis.disk.health", "analysis.disk.health.healthy", Status.OK, {"name": "SSD"}
            ),
            Finding("analysis.disk.hibernation", "setting.off"),
        ),
        ("analysis.disk.suggestion.space",),
    )
    navigation = Navigation(
        menus=(MAIN_MENU, ANALYSIS_MENU, ANALYSIS_CHECKS_MENU), selected=(0, 0, 0)
    )
    report = complete(navigation, Outcome(0, 0, analysis=analysis))

    lines = screen_lines(report)
    text = "\n".join(lines)

    assert any(line.strip() == "Disk and cleanup  ATTENTION" for line in lines)
    assert "Free space on C:" in text and "15.0 GB of 100.0 GB (15%)" in text
    assert "Health of SSD" in text and "Healthy" in text
    assert "Reference" in text and "<20%" in text and "<10%" in text
    assert "What you can do:" not in text and "Why:" not in text
    assert lines[-2].strip() == "ENTER Back   C Cleanup   X Ignore   E Save"
    assert len(lines) == WINDOW_LINES


def test_pc_analysis_offers_one_by_one_quick_and_full_and_one_by_one_has_every_area() -> None:
    assert [item.label_key for item in ANALYSIS_MENU.items] == [
        "analysis.one_by_one",
        "analysis.quick",
        "analysis.full",
    ]
    assert [item.label_key for item in ANALYSIS_CHECKS_MENU.items] == [
        "analysis.disk",
        "analysis.startup",
        "analysis.memory",
        "analysis.programs",
        "analysis.security",
        "analysis.stability",
        "analysis.devices",
        "analysis.network",
        "analysis.system",
        "analysis.hardware",
    ]
    assert all(item.action is not None for item in ANALYSIS_CHECKS_MENU.items)
    assert ANALYSIS_MENU.items[-1].action is not None


def test_report_details_are_indented_and_stay_under_their_check() -> None:
    analysis = Analysis(
        grouped(
            [Finding("analysis.stability.crashes", "analysis.count", Status.OK, {"count": "2"})]
            + as_children(
                [
                    Finding(
                        "analysis.stability.crash_program",
                        "analysis.count",
                        values={"name": "game.exe", "count": "2"},
                    )
                ]
            ),
            [Finding("analysis.stability.bugchecks", "analysis.count", Status.OK, {"count": "0"})],
        )
    )
    navigation = Navigation(
        menus=(MAIN_MENU, ANALYSIS_MENU, ANALYSIS_CHECKS_MENU), selected=(0, 0, 5)
    )

    lines = screen_lines(complete(navigation, Outcome(0, 0, analysis=analysis)))

    crashes = next(i for i, line in enumerate(lines) if "Program crashes" in line)
    assert "└ game.exe" in lines[crashes + 1]  # o detalhe vem logo a seguir, recuado
    assert "Blue screens" in lines[crashes + 2]


def test_full_report_sorts_across_areas_shows_reference_and_scrolls_to_the_last_check() -> None:
    regular = Analysis(
        tuple(
            Finding(
                "analysis.devices.device",
                "analysis.devices.disabled",
                Status.OK,
                {"name": f"Device {n:02}"},
            )
            for n in range(35)
        )
    )
    problem = Analysis(
        (
            Finding(
                "analysis.disk.free",
                "analysis.disk.free.result",
                Status.PROBLEM,
                {
                    "drive": "C:",
                    "free": 5 * 1024**3,
                    "size": 100 * 1024**3,
                    "percent": "5",
                    "attention": "20",
                    "problem": "10",
                },
                reference_key="analysis.reference.low_percent",
            ),
        )
    )
    analysis = Analysis(
        (), areas=(("analysis.devices", regular), ("analysis.disk", problem)), detailed=True
    )
    navigation = Navigation(menus=(MAIN_MENU, ANALYSIS_MENU), selected=(0, 2))
    report = complete(navigation, Outcome(0, 0, analysis=analysis))
    text = "\n".join(screen_lines(report))
    assert "Area" in text and "Reference" in text
    assert text.index("Free space on C:") < text.index("Device 00")
    assert "<20%" in text and "<10%" in text
    assert "Scroll" in text and "What you can do:" not in text
    for _ in range(35):
        report = press(report, Key.DOWN)
    assert "Device 34" in "\n".join(screen_lines(report))
    assert press(report, Key.ENTER).outcome is None


def test_an_area_with_shortcuts_shows_their_keys_in_the_controls_and_the_others_do_not() -> None:
    programs = next(i for i in ANALYSIS_CHECKS_MENU.items if i.label_key == "analysis.programs")
    memory = next(i for i in ANALYSIS_CHECKS_MENU.items if i.label_key == "analysis.memory")
    report = Outcome(0, 0, analysis=Analysis(()))

    def controls(item: MenuItem) -> str:
        index = ANALYSIS_CHECKS_MENU.items.index(item)
        navigation = Navigation(
            menus=(MAIN_MENU, ANALYSIS_MENU, ANALYSIS_CHECKS_MENU), selected=(0, 0, index)
        )
        return screen_lines(complete(navigation, report))[-2].strip()

    assert controls(programs) == "ENTER Back   U Updates   I Programs   E Save"
    assert controls(memory) == "ENTER Back   E Save"


@pytest.mark.parametrize(
    ("need", "expected"), [(AdminNeed.ALL, WARNING), (AdminNeed.SOME, ""), (None, "")]
)
def test_only_the_options_that_fully_need_administrator_are_highlighted(
    need: AdminNeed | None, expected: str
) -> None:
    item = MenuItem("option", admin=need)

    assert render._render_option(load_texts("en"), item, False, Settings()).style == expected


def test_an_option_that_opens_a_list_shows_an_arrow_instead_of_a_gain() -> None:
    menu = Menu(
        "cleanup.title",
        (
            MenuItem("a", label="estimated", estimate=lambda: None),
            MenuItem("b", label="picker", submenu_loader=lambda: Menu("x", ())),
        ),
    )
    console = Console(width=132, file=io.StringIO(), record=True)

    console.print(render._render_menu(load_texts("en"), Navigation(menus=(menu,))))

    lines = console.export_text().splitlines()
    assert "→" in next(line for line in lines if "picker" in line)
    assert "—" in next(line for line in lines if "estimated" in line)
