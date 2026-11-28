"""
Menus

Estrutura dos menus, só dados: que menus existem e que opções cada um tem. Os textos vêm dos
ficheiros de idiomas, pelas chaves aqui indicadas. Juntar um menu ou uma opção é juntar dados. Os
menus que se criam ao abrir (as tabelas) estão em `tables.py`.
"""

from caduceus.analysis.devices import analyze_devices
from caduceus.analysis.disk import analyze_disk
from caduceus.analysis.hardware import analyze_hardware
from caduceus.analysis.memory import analyze_memory
from caduceus.analysis.programs import analyze_programs
from caduceus.analysis.security import analyze_security
from caduceus.analysis.stability import analyze_stability
from caduceus.analysis.startup import analyze_startup
from caduceus.analysis.system import analyze_system
from caduceus.config import APP_CRASH_WINDOW_DAYS, STABILITY_WINDOW_DAYS
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem, Shortcut
from caduceus.controllers.tables import (
    drives_menu,
    programs_menu,
    startup_menu,
    tasks_menu,
    updates_menu,
)
from caduceus.maintenance.admin import restart_as_administrator
from caduceus.maintenance.free_space.app_caches import clean_app_caches, estimate_app_caches
from caduceus.maintenance.free_space.browser_caches import (
    clean_browser_caches,
    estimate_browser_caches,
)
from caduceus.maintenance.free_space.components import clean_components
from caduceus.maintenance.free_space.developer_caches import (
    clean_developer_caches,
    estimate_developer_caches,
)
from caduceus.maintenance.free_space.hibernation import (
    is_hibernation_on,
    turn_off_hibernation,
    turn_on_hibernation,
)
from caduceus.maintenance.free_space.icon_cache import clean_icon_cache, estimate_icon_cache
from caduceus.maintenance.free_space.previous_windows import (
    clean_previous_windows,
    estimate_previous_windows,
)
from caduceus.maintenance.free_space.recent_history import clear_recent_history
from caduceus.maintenance.free_space.recycle_bin import empty_recycle_bin, estimate_recycle_bin
from caduceus.maintenance.free_space.restore_points import clean_restore_points
from caduceus.maintenance.free_space.system_caches import (
    clean_system_caches,
    estimate_system_caches,
)
from caduceus.maintenance.free_space.temp_and_logs import (
    clean_temp_and_logs,
    estimate_temp_and_logs,
)
from caduceus.maintenance.performance.free_standby import free_standby_memory
from caduceus.maintenance.performance.power_plan import (
    active_plan,
    balanced_is_active,
    high_performance_is_active,
    set_balanced,
    set_high_performance,
)

HIBERNATION_MENU = Menu(
    "cleanup.hibernation.title",
    (
        MenuItem(
            "cleanup.hibernation.off",
            action=turn_off_hibernation,
            description_key="cleanup.hibernation.off.description",
            admin=AdminNeed.ALL,
            risky=True,
            confirm_key="cleanup.hibernation.confirm",
        ),
        MenuItem(
            "cleanup.hibernation.on",
            action=turn_on_hibernation,
            description_key="cleanup.hibernation.on.description",
            admin=AdminNeed.ALL,
            risky=True,
        ),
    ),
)

CLEANUP_MENU = Menu(
    "cleanup.title",
    (
        MenuItem(
            "cleanup.temp_and_logs",
            action=clean_temp_and_logs,
            description_key="cleanup.temp_and_logs.description",
            admin=AdminNeed.SOME,
            estimate=estimate_temp_and_logs,
        ),
        MenuItem(
            "cleanup.system_caches",
            action=clean_system_caches,
            description_key="cleanup.system_caches.description",
            admin=AdminNeed.SOME,
            estimate=estimate_system_caches,
        ),
        MenuItem(
            "cleanup.icon_cache",
            action=clean_icon_cache,
            description_key="cleanup.icon_cache.description",
            estimate=estimate_icon_cache,
            slow=True,
        ),
        MenuItem(
            "cleanup.browser_caches",
            action=clean_browser_caches,
            description_key="cleanup.browser_caches.description",
            estimate=estimate_browser_caches,
        ),
        MenuItem(
            "cleanup.app_caches",
            action=clean_app_caches,
            description_key="cleanup.app_caches.description",
            estimate=estimate_app_caches,
        ),
        MenuItem(
            "cleanup.developer_caches",
            action=clean_developer_caches,
            description_key="cleanup.developer_caches.description",
            estimate=estimate_developer_caches,
        ),
        MenuItem(
            "cleanup.components",
            action=clean_components,
            description_key="cleanup.components.description",
            admin=AdminNeed.ALL,
            slow=True,
        ),
        MenuItem(
            "cleanup.restore_points",
            action=clean_restore_points,
            description_key="cleanup.restore_points.description",
            admin=AdminNeed.ALL,
            risky=True,
            confirm_key="cleanup.restore_points.confirm",
        ),
        MenuItem(
            "cleanup.previous_windows",
            action=clean_previous_windows,
            description_key="cleanup.previous_windows.description",
            admin=AdminNeed.ALL,
            risky=True,
            confirm_key="cleanup.previous_windows.confirm",
            estimate=estimate_previous_windows,
            slow=True,
        ),
        MenuItem(
            "cleanup.recent_history",
            action=clear_recent_history,
            description_key="cleanup.recent_history.description",
        ),
        # A reciclagem fica por último, para esvaziar também o que as limpezas anteriores lá deixem
        MenuItem(
            "cleanup.recycle_bin",
            action=empty_recycle_bin,
            description_key="cleanup.recycle_bin.description",
            estimate=estimate_recycle_bin,
        ),
        MenuItem(
            "cleanup.hibernation",
            HIBERNATION_MENU,
            state=is_hibernation_on,
            description_key="cleanup.hibernation.description",
            admin=AdminNeed.ALL,
            risky=True,
        ),
        MenuItem(
            "cleanup.fast",
            description_key="cleanup.fast.description",
            admin=AdminNeed.SOME,
            runs_all=True,
            skips_slow=True,
        ),
        MenuItem(
            "cleanup.all",
            description_key="cleanup.all.description",
            admin=AdminNeed.SOME,
            confirm_key="cleanup.all.confirm",
            runs_all=True,
        ),
    ),
)

POWER_PLAN_MENU = Menu(
    "performance.power_plan.title",
    (
        MenuItem(
            "performance.power_plan.balanced",
            action=set_balanced,
            state=balanced_is_active,
            description_key="performance.power_plan.balanced.description",
            instant=True,
        ),
        MenuItem(
            "performance.power_plan.high",
            action=set_high_performance,
            state=high_performance_is_active,
            description_key="performance.power_plan.high.description",
            instant=True,
        ),
    ),
)

PERFORMANCE_MENU = Menu(
    "performance.title",
    (
        MenuItem(
            "performance.startup",
            submenu_loader=startup_menu,
            description_key="performance.startup.description",
        ),
        MenuItem(
            "performance.tasks",
            submenu_loader=tasks_menu,
            description_key="performance.tasks.description",
            admin=AdminNeed.ALL,
        ),
        MenuItem(
            "performance.power_plan",
            POWER_PLAN_MENU,
            value=active_plan,
            description_key="performance.power_plan.description",
        ),
        MenuItem(
            "performance.free_standby",
            action=free_standby_memory,
            description_key="performance.free_standby.description",
            admin=AdminNeed.ALL,
            instant=True,
        ),
        MenuItem(
            "performance.optimize_drives",
            submenu_loader=drives_menu,
            description_key="performance.optimize_drives.description",
            admin=AdminNeed.ALL,
            slow=True,
        ),
    ),
)


PROGRAMS_MENU = Menu(
    "programs.menu.title",
    (
        MenuItem(
            "programs.updates",
            submenu_loader=updates_menu,
            description_key="programs.updates.description",
        ),
        MenuItem(
            "programs.installed",
            submenu_loader=programs_menu,
            description_key="programs.installed.description",
        ),
    ),
)

MAINTENANCE_MENU = Menu(
    "maintenance.title",
    (
        MenuItem(
            "maintenance.cleanup",
            CLEANUP_MENU,
            description_key="maintenance.cleanup.description",
        ),
        MenuItem(
            "maintenance.performance",
            PERFORMANCE_MENU,
            description_key="maintenance.performance.description",
        ),
        MenuItem(
            "maintenance.programs",
            PROGRAMS_MENU,
            description_key="maintenance.programs.description",
        ),
    ),
)

SAFE_MODE_MENU = Menu(
    "settings.safe_mode.title",
    (
        MenuItem(
            "setting.on",
            description_key="settings.safe_mode.on.description",
            choice=("safe_mode", True),
        ),
        MenuItem(
            "setting.off",
            description_key="settings.safe_mode.off.description",
            choice=("safe_mode", False),
        ),
    ),
)

SETTINGS_MENU = Menu(
    "settings.title",
    (
        MenuItem(
            "settings.safe_mode",
            SAFE_MODE_MENU,
            description_key="settings.safe_mode.description",
            setting="safe_mode",
        ),
        MenuItem(
            "menu.restart_admin",
            action=restart_as_administrator,
            description_key="menu.restart_admin.description",
            only_without_admin=True,
            instant=True,
        ),
    ),
)

# As estimativas das limpezas, pela ordem do menu, que a análise do disco soma sem limpar nada
_CLEANUP_ESTIMATES = tuple(
    (item.label_key, item.estimate) for item in CLEANUP_MENU.items if item.estimate is not None
)

ANALYSIS_CHECKS_MENU = Menu(
    "analysis.one_by_one.title",
    (
        MenuItem(
            "analysis.disk",
            action=analyze_disk(_CLEANUP_ESTIMATES),
            description_key="analysis.disk.description",
            admin=AdminNeed.SOME,
            shortcuts=(
                Shortcut(
                    Key.LETTER_C,
                    "C",
                    "hint.go_cleanup",
                    ("menu.maintenance", "maintenance.cleanup"),
                ),
            ),
        ),
        MenuItem(
            "analysis.startup",
            action=analyze_startup,
            description_key="analysis.startup.description",
            shortcuts=(
                Shortcut(
                    Key.LETTER_S,
                    "S",
                    "hint.go_startup",
                    ("menu.maintenance", "maintenance.performance", "performance.startup"),
                ),
            ),
        ),
        MenuItem(
            "analysis.memory",
            action=analyze_memory,
            description_key="analysis.memory.description",
            admin=AdminNeed.SOME,
        ),
        MenuItem(
            "analysis.programs",
            action=analyze_programs,
            description_key="analysis.programs.description",
            shortcuts=(
                Shortcut(
                    Key.LETTER_U,
                    "U",
                    "hint.go_updates",
                    ("menu.maintenance", "maintenance.programs", "programs.updates"),
                ),
                Shortcut(
                    Key.LETTER_I,
                    "I",
                    "hint.go_installed",
                    ("menu.maintenance", "maintenance.programs", "programs.installed"),
                ),
            ),
        ),
        MenuItem(
            "analysis.security",
            action=analyze_security,
            description_key="analysis.security.description",
            admin=AdminNeed.SOME,
        ),
        MenuItem(
            "analysis.stability",
            action=analyze_stability,
            description_key="analysis.stability.description",
            description_values={
                "days": str(STABILITY_WINDOW_DAYS),
                "crash_days": str(APP_CRASH_WINDOW_DAYS),
            },
        ),
        MenuItem(
            "analysis.devices",
            action=analyze_devices,
            description_key="analysis.devices.description",
        ),
        MenuItem(
            "analysis.system",
            action=analyze_system,
            description_key="analysis.system.description",
        ),
        MenuItem(
            "analysis.hardware",
            action=analyze_hardware,
            description_key="analysis.hardware.description",
        ),
    ),
)

ANALYSIS_MENU = Menu(
    "analysis.title",
    (
        MenuItem(
            "analysis.one_by_one",
            ANALYSIS_CHECKS_MENU,
            description_key="analysis.one_by_one.description",
        ),
        MenuItem("analysis.quick", description_key="analysis.quick.description"),
        MenuItem("analysis.full", description_key="analysis.full.description"),
    ),
)

MAIN_MENU = Menu(
    "menu.title",
    (
        MenuItem("menu.scan", ANALYSIS_MENU, description_key="menu.scan.description"),
        MenuItem(
            "menu.maintenance",
            MAINTENANCE_MENU,
            description_key="menu.maintenance.description",
        ),
        MenuItem(
            "menu.settings",
            SETTINGS_MENU,
            description_key="menu.settings.description",
        ),
        MenuItem("menu.exit", quits=True),
    ),
)
