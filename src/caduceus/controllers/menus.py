"""
Menus

Estrutura dos menus, só dados: que menus existem e que opções cada um tem. Os textos vêm dos
ficheiros de idiomas, pelas chaves aqui indicadas. Juntar um menu ou uma opção é juntar dados. Os
menus que se criam ao abrir (as tabelas) estão em `tables.py`.
"""

from collections.abc import Sequence

from caduceus.analysis.devices import analyze_devices
from caduceus.analysis.disk import analyze_disk
from caduceus.analysis.hardware import analyze_hardware
from caduceus.analysis.memory import analyze_memory
from caduceus.analysis.programs import analyze_programs
from caduceus.analysis.quick import analyze_quick
from caduceus.analysis.security import analyze_security, analyze_security_quick
from caduceus.analysis.stability import analyze_stability
from caduceus.analysis.startup import analyze_startup
from caduceus.analysis.system import analyze_system
from caduceus.config import APP_CRASH_WINDOW_DAYS, STABILITY_WINDOW_DAYS
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem, Shortcut
from caduceus.controllers.tables import (
    app_caches_menu,
    browser_caches_menu,
    drives_menu,
    drives_usage_menu,
    duplicate_files_menu,
    empty_folders_menu,
    node_modules_menu,
    orphan_caches_menu,
    preview_menu,
    programs_menu,
    startup_menu,
    tasks_menu,
    updates_menu,
    vscode_workspaces_menu,
)
from caduceus.maintenance.admin import restart_as_administrator
from caduceus.maintenance.disk_usage import DiskUsage
from caduceus.maintenance.free_space import (
    app_caches,
    browser_caches,
    icon_cache,
    recent_history,
    system_caches,
    temp_and_logs,
)
from caduceus.maintenance.free_space.app_caches import estimate_app_caches
from caduceus.maintenance.free_space.browser_caches import (
    estimate_browser_caches,
)
from caduceus.maintenance.free_space.cleaner import preview_locations
from caduceus.maintenance.free_space.components import clean_components
from caduceus.maintenance.free_space.developer_caches import (
    clean_developer_caches,
    estimate_developer_caches,
    preview_developer_caches,
)
from caduceus.maintenance.free_space.docker_cleanup import (
    clean_docker_cache,
    clean_docker_images,
    estimate_docker_cache,
    estimate_docker_images,
)
from caduceus.maintenance.free_space.icon_cache import clean_icon_cache, estimate_icon_cache
from caduceus.maintenance.free_space.previous_windows import (
    clean_previous_windows,
    estimate_previous_windows,
)
from caduceus.maintenance.free_space.recent_history import clear_recent_history
from caduceus.maintenance.free_space.recycle_bin import (
    empty_recycle_bin,
    estimate_recycle_bin,
    fixed_drives,
)
from caduceus.maintenance.free_space.restore_points import clean_restore_points
from caduceus.maintenance.free_space.run_all import run_all
from caduceus.maintenance.free_space.system_caches import (
    clean_system_caches,
    estimate_system_caches,
)
from caduceus.maintenance.free_space.temp_and_logs import (
    clean_temp_and_logs,
    estimate_temp_and_logs,
)
from caduceus.maintenance.log import open_logs
from caduceus.maintenance.performance.free_standby import free_standby_memory
from caduceus.maintenance.performance.power_plan import (
    active_plan,
    balanced_is_active,
    high_performance_is_active,
    set_balanced,
    set_high_performance,
)


def _selected_cleanup(items: Sequence[MenuItem]) -> MenuItem:
    return MenuItem(
        "cleanup.selected",
        runs_all=True,
        action=run_all(
            [
                (item.label_key, item.admin is not None, item.action)
                for item in items
                if item.action is not None
            ]
        ),
        confirm_key="cleanup.selected.confirm",
    )


CLEANUP_MENU = Menu(
    "cleanup.title",
    (
        MenuItem(
            "cleanup.temp_and_logs",
            action=clean_temp_and_logs,
            description_key="cleanup.temp_and_logs.description",
            preview=preview_menu(lambda: preview_locations(temp_and_logs.LOCATIONS)),
            seconds=20,
            admin=AdminNeed.SOME,
            estimate=estimate_temp_and_logs,
        ),
        MenuItem(
            "cleanup.system_caches",
            action=clean_system_caches,
            description_key="cleanup.system_caches.description",
            preview=preview_menu(lambda: preview_locations(system_caches.LOCATIONS)),
            seconds=20,
            admin=AdminNeed.SOME,
            estimate=estimate_system_caches,
        ),
        MenuItem(
            "cleanup.icon_cache",
            action=clean_icon_cache,
            description_key="cleanup.icon_cache.description",
            preview=preview_menu(lambda: preview_locations(icon_cache.LOCATIONS)),
            seconds=10,
            estimate=estimate_icon_cache,
            slow=True,
        ),
        MenuItem(
            "cleanup.browser_caches",
            submenu_loader=browser_caches_menu,
            description_key="cleanup.browser_caches.description",
            preview=preview_menu(lambda: preview_locations(browser_caches.LOCATIONS)),
            seconds=15,
            estimate=estimate_browser_caches,
        ),
        MenuItem(
            "cleanup.app_caches",
            submenu_loader=app_caches_menu,
            description_key="cleanup.app_caches.description",
            preview=preview_menu(lambda: preview_locations(app_caches.LOCATIONS)),
            seconds=15,
            estimate=estimate_app_caches,
        ),
        MenuItem(
            "cleanup.developer_caches",
            action=clean_developer_caches,
            description_key="cleanup.developer_caches.description",
            preview=preview_menu(preview_developer_caches),
            seconds=60,
            estimate=estimate_developer_caches,
            slow=True,
        ),
        MenuItem(
            "cleanup.node_modules",
            submenu_loader=node_modules_menu,
            description_key="cleanup.node_modules.description",
        ),
        MenuItem(
            "cleanup.vscode_workspaces",
            submenu_loader=vscode_workspaces_menu,
            description_key="cleanup.vscode_workspaces.description",
        ),
        MenuItem(
            "cleanup.duplicates",
            submenu_loader=duplicate_files_menu,
            description_key="cleanup.duplicates.description",
        ),
        MenuItem(
            "cleanup.docker_images",
            action=clean_docker_images,
            estimate=estimate_docker_images,
            description_key="cleanup.docker_images.description",
            slow=True,
        ),
        MenuItem(
            "cleanup.docker_cache",
            action=clean_docker_cache,
            estimate=estimate_docker_cache,
            description_key="cleanup.docker_cache.description",
            slow=True,
        ),
        MenuItem(
            "cleanup.orphan_caches",
            submenu_loader=orphan_caches_menu,
            description_key="cleanup.orphan_caches.description",
        ),
        MenuItem(
            "cleanup.empty_folders",
            submenu_loader=empty_folders_menu,
            description_key="cleanup.empty_folders.description",
        ),
        MenuItem(
            "cleanup.components",
            action=clean_components,
            description_key="cleanup.components.description",
            seconds=600,
            admin=AdminNeed.ALL,
            slow=True,
        ),
        MenuItem(
            "cleanup.restore_points",
            action=clean_restore_points,
            description_key="cleanup.restore_points.description",
            seconds=30,
            admin=AdminNeed.ALL,
            risky=True,
            confirm_key="cleanup.restore_points.confirm",
        ),
        MenuItem(
            "cleanup.previous_windows",
            action=clean_previous_windows,
            description_key="cleanup.previous_windows.description",
            seconds=300,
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
            preview=preview_menu(lambda: preview_locations(recent_history.LOCATIONS)),
            seconds=5,
        ),
        # A reciclagem fica por último, para esvaziar também o que as limpezas anteriores lá deixem
        MenuItem(
            "cleanup.recycle_bin",
            action=empty_recycle_bin,
            description_key="cleanup.recycle_bin.description",
            seconds=10,
            estimate=estimate_recycle_bin,
        ),
        MenuItem(
            "cleanup.selected",
            description_key="cleanup.selected.description",
            runs_all=True,
        ),
    ),
    batch=_selected_cleanup,
    defer_submenu_batches=True,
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

_DISK_USAGE = DiskUsage()

MAINTENANCE_MENU = Menu(
    "maintenance.title",
    (
        MenuItem(
            "maintenance.cleanup",
            CLEANUP_MENU,
            description_key="maintenance.cleanup.description",
        ),
        MenuItem(
            "maintenance.disk_usage",
            action=_DISK_USAGE.scan_fixed_drives,
            opens=drives_usage_menu(_DISK_USAGE, fixed_drives),
            description_key="maintenance.disk_usage.description",
            read_only=True,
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
            "settings.logs",
            action=open_logs,
            description_key="settings.logs.description",
            instant=True,
            read_only=True,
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

# As áreas da análise rápida: sem os programas (o winget demora) e sem o que é lento em cada uma
_QUICK_ESTIMATES = tuple(
    (item.label_key, item.estimate)
    for item in CLEANUP_MENU.items
    if item.estimate is not None and not item.slow and not item.risky
)
_QUICK_AREAS = (
    ("analysis.disk", analyze_disk(_QUICK_ESTIMATES)),
    ("analysis.startup", analyze_startup),
    ("analysis.memory", analyze_memory),
    ("analysis.security", analyze_security_quick),
    ("analysis.stability", analyze_stability),
    ("analysis.devices", analyze_devices),
    ("analysis.system", analyze_system),
    ("analysis.hardware", analyze_hardware),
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
        MenuItem(
            "analysis.quick",
            action=analyze_quick(_QUICK_AREAS),
            description_key="analysis.quick.description",
            admin=AdminNeed.SOME,
            shortcuts=(
                Shortcut(
                    Key.LETTER_C,
                    "C",
                    "hint.go_cleanup",
                    ("menu.maintenance", "maintenance.cleanup"),
                ),
                Shortcut(
                    Key.LETTER_S,
                    "S",
                    "hint.go_startup",
                    ("menu.maintenance", "maintenance.performance", "performance.startup"),
                ),
            ),
        ),
        MenuItem(
            "analysis.full",
            action=analyze_quick(
                tuple(
                    (item.label_key, item.action)
                    for item in ANALYSIS_CHECKS_MENU.items
                    if item.action is not None
                ),
                detailed=True,
            ),
            description_key="analysis.full.description",
            confirm_key="analysis.full.confirm",
            admin=AdminNeed.SOME,
            shortcuts=tuple(
                shortcut for item in ANALYSIS_CHECKS_MENU.items for shortcut in item.shortcuts
            ),
        ),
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
