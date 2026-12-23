import json
import re
from pathlib import Path

import pytest

from caduceus.controllers.menu_model import Menu
from caduceus.controllers.menus import MAIN_MENU
from caduceus.maintenance.free_space.catalog import apps, browsers, developer, software_names
from caduceus.ui.assets import NAME_WIDTH
from caduceus.ui.render import CONFIRM_HINTS, HINTS, NOTICE_HINTS, OUTCOME_HINTS, VERSION_LABEL

LOCALES_DIR = Path(__file__).parent.parent / "src" / "caduceus" / "ui" / "locales"
LANGUAGES = sorted(path.stem for path in LOCALES_DIR.glob("*.json"))
PLACEHOLDER = re.compile(r"\{\w+\}")


def read_locale(language: str) -> dict[str, str]:
    """Lê o ficheiro tal como está, sem o completar com o inglês."""
    texts: dict[str, str] = json.loads((LOCALES_DIR / f"{language}.json").read_text("utf-8"))
    return texts


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


def menu_text_keys(menu: Menu) -> set[str]:
    keys = {menu.title_key}
    for item in menu.items:
        keys.add(item.label_key)
        if item.admin is not None:
            keys.add(item.admin.value)
        if item.description_key is not None:
            keys.add(item.description_key)
        if item.confirm_key is not None:
            keys.add(item.confirm_key)
        if item.submenu is not None:
            keys |= menu_text_keys(item.submenu)
    return keys


@pytest.mark.parametrize("language", LANGUAGES)
def test_translation_has_the_same_keys_as_english(language: str) -> None:
    # O nome de um programa vem do catálogo: um idioma pode traduzi-lo, mas não é obrigado
    assert read_locale(language).keys() - software_names().keys() == read_locale("en").keys()


def test_each_software_name_lives_in_one_place() -> None:
    programs = (*apps.SOFTWARE, *browsers.SOFTWARE, *developer.SOFTWARE)
    keys = [program.label_key for program in programs]

    assert len(keys) == len(set(keys))
    assert not set(keys) & read_locale("en").keys()


@pytest.mark.parametrize("language", LANGUAGES)
def test_translation_keeps_placeholders(language: str) -> None:
    translated = read_locale(language)
    for key, text in read_locale("en").items():
        assert placeholders(translated[key]) == placeholders(text), key


@pytest.mark.parametrize("language", LANGUAGES)
def test_tagline_fits_beside_the_version(language: str) -> None:
    tagline = read_locale(language)["app.tagline"]
    assert len(tagline) + 1 + len(VERSION_LABEL) <= NAME_WIDTH


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_text_the_screens_use_exists(language: str) -> None:
    texts = read_locale(language)
    used = menu_text_keys(MAIN_MENU) | {
        text_key for _, text_key in HINTS + OUTCOME_HINTS + CONFIRM_HINTS + NOTICE_HINTS
    }
    used |= {
        "app.tagline",
        "notice.not_available",
        "notice.caduceus_update",
        "cleanup.recycle_bin.step",
        "cleanup.cleaning.step",
        "action.step",
        "estimate.step",
        "setting.on",
        "setting.off",
        "table.action",
        "table.gain",
        "confirm.title",
        "confirm.skipped",
        "result.more",
        "notice.settings_not_saved",
    }
    used |= {"result.items", "result.freed"}
    used |= {"result.admin", "result.failures", "result.category", "result.total", "admin.tag"}
    used |= {
        "cleanup.components.step",
        "cleanup.windows_old.step",
        "cleanup.install_leftovers.result",
        "cleanup.install_leftovers.setup_running",
        "cleanup.crash_dumps.live_kernel",
        "cleanup.restore_points.step",
    }
    used |= {
        "performance.startup.title",
        "performance.startup.column.memory",
        "performance.startup.column.impact",
        "performance.startup.none",
        "performance.startup.none.description",
        "performance.startup.source.run_user",
        "performance.startup.source.run_machine",
        "performance.startup.source.folder_user",
        "performance.startup.source.folder_machine",
        "performance.startup.source.service",
        "performance.startup.source.service_updater",
        "notice.restart_cancelled",
        "notice.nothing_selectable",
        "performance.tasks.description",
        "performance.tasks.title",
        "performance.tasks.column.trigger",
        "performance.tasks.logon",
        "performance.tasks.boot",
        "performance.tasks.none",
        "performance.tasks.none.description",
        "performance.tasks.item.description",
        "performance.tasks.item.protected.description",
        "blocked.safe_mode",
        "mode.normal",
        "mode.administrator",
        "performance.impact.low",
        "performance.impact.medium",
        "performance.impact.high",
        "table.program",
        "table.state",
        "hint.sort",
        "programs.title",
        "programs.column.version",
        "updates.title",
        "updates.column.current",
        "updates.column.latest",
        "updates.none",
        "updates.none.description",
        "updates.failed",
        "updates.failed.description",
        "updates.item.description",
        "updates.step",
        "updates.update_all",
        "updates.update_all.description",
        "programs.column.size",
        "programs.none",
        "programs.none.description",
        "programs.item.description",
        "programs.item.store.description",
        "category.updated_app",
        "programs.repair",
        "programs.repair.description",
        "programs.repair.step",
        "category.repaired_app",
        "programs.reset",
        "programs.reset.description",
        "programs.reset.confirm",
        "programs.reset.step",
        "category.reset_app",
        "programs.uninstall",
        "programs.uninstall.description",
        "programs.uninstall.protected.description",
        "programs.uninstall.stale.description",
        "programs.uninstall.stale.confirm",
        "programs.uninstall.backup.step",
        "programs.uninstall.step",
        "category.removed_entry",
        "category.uninstalled_program",
        "notice.program_still_installed",
        "notice.uninstall_cancelled",
        "notice.uninstaller_not_opened",
        "loading.step",
        "blocked.unavailable",
        "performance.power_plan.balanced",
        "performance.power_plan.balanced.description",
        "performance.power_plan.high.description",
        "performance.power_plan.high",
        "performance.power_plan.other",
    }
    assert all(texts.get(key) for key in used)


ANALYSIS_DIR = Path(__file__).parent.parent / "src" / "caduceus" / "analysis"
TEXT_KEY = re.compile(r'"((?:analysis|setting)\.[a-z_.]+)"')


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_analysis_text_exists(language: str) -> None:
    texts = read_locale(language)
    used = {
        key
        for source in ANALYSIS_DIR.glob("*.py")
        for key in TEXT_KEY.findall(source.read_text("utf-8"))
    }

    assert used
    assert [key for key in sorted(used) if not texts.get(key)] == []
