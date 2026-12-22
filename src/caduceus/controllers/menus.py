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
from caduceus.analysis.network import analyze_network
from caduceus.analysis.programs import analyze_programs
from caduceus.analysis.quick import analyze_quick
from caduceus.analysis.security import analyze_security, analyze_security_quick
from caduceus.analysis.stability import analyze_stability
from caduceus.analysis.startup import analyze_startup
from caduceus.analysis.system import analyze_system
from caduceus.config import (
    APP_CRASH_WINDOW_DAYS,
    APP_DATA_EMPTY_MIN_AGE_DAYS,
    DNS_TEST_NAME,
    PING_HOST,
    STABILITY_WINDOW_DAYS,
    UNKNOWN_FOLDER_MIN_AGE_DAYS,
)
from caduceus.controllers.keys import Key
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem, Shortcut
from caduceus.controllers.tables import (
    android_menu,
    cache_locations,
    caches_menu,
    drives_menu,
    drives_usage_menu,
    duplicate_files_menu,
    empty_folders_menu,
    free_resources_menu,
    node_modules_menu,
    orphan_caches_menu,
    preview_menu,
    programs_menu,
    startup_menu,
    tasks_menu,
    unknown_folders_menu,
    updates_menu,
    vscode_workspaces_menu,
)
from caduceus.maintenance.admin import restart_as_administrator
from caduceus.maintenance.disk_usage import DiskUsage
from caduceus.maintenance.free_space import (
    recent_history,
    system_caches,
    temp_and_logs,
)
from caduceus.maintenance.free_space.cleaner import (
    clean_locations,
    estimate_locations,
    preview_locations,
)
from caduceus.maintenance.free_space.components import clean_components
from caduceus.maintenance.free_space.developer_caches import (
    clean_developer_caches,
    estimate_developer_caches,
    preview_developer_caches,
)
from caduceus.maintenance.free_space.docker_cleanup import clean_docker, estimate_docker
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
from caduceus.maintenance.log import open_logs
from caduceus.maintenance.performance.power_plan import (
    active_plan,
    balanced_is_active,
    high_performance_is_active,
    set_balanced,
    set_high_performance,
)
from caduceus.maintenance.repair.network import flush_dns, reset_network
from caduceus.maintenance.repair.windows_files import repair_windows
from caduceus.maintenance.reports import open_reports

_TEMP_AND_CACHES = (*temp_and_logs.LOCATIONS, *system_caches.LOCATIONS)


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
            "cleanup.temp_and_caches",
            action=lambda report: clean_locations(_TEMP_AND_CACHES, report),
            description_key="cleanup.temp_and_caches.description",
            preview=preview_menu(lambda: preview_locations(_TEMP_AND_CACHES)),
            seconds=40,
            admin=AdminNeed.SOME,
            estimate=lambda: estimate_locations(_TEMP_AND_CACHES),
        ),
        MenuItem(
            "cleanup.caches",
            submenu_loader=caches_menu,
            description_key="cleanup.caches.description",
            preview=preview_menu(lambda: preview_locations(cache_locations())),
            seconds=30,
            estimate=lambda: estimate_locations(cache_locations()),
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
            "cleanup.android",
            submenu_loader=android_menu,
            description_key="cleanup.android.description",
        ),
        MenuItem(
            "cleanup.duplicates",
            submenu_loader=duplicate_files_menu,
            description_key="cleanup.duplicates.description",
        ),
        MenuItem(
            "cleanup.docker",
            action=clean_docker,
            estimate=estimate_docker,
            description_key="cleanup.docker.description",
            slow=True,
        ),
        MenuItem(
            "cleanup.orphan_caches",
            submenu_loader=orphan_caches_menu,
            description_key="cleanup.orphan_caches.description",
        ),
        MenuItem(
            "cleanup.unknown_folders",
            submenu_loader=unknown_folders_menu,
            description_key="cleanup.unknown_folders.description",
            description_values={"days": str(UNKNOWN_FOLDER_MIN_AGE_DAYS)},
        ),
        MenuItem(
            "cleanup.empty_folders",
            submenu_loader=empty_folders_menu,
            description_key="cleanup.empty_folders.description",
            description_values={"days": str(APP_DATA_EMPTY_MIN_AGE_DAYS)},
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
            always_estimate=True,  # as pastas desconhecidas apagam para a reciclagem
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
            submenu_loader=free_resources_menu,
            description_key="performance.free_standby.description",
            admin=AdminNeed.SOME,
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

REPAIR_MENU = Menu(
    "repair.title",
    (
        MenuItem(
            "repair.windows",
            action=repair_windows,
            description_key="repair.windows.description",
            admin=AdminNeed.ALL,
            confirm_key="repair.windows.confirm",
        ),
        MenuItem(
            "repair.dns",
            action=flush_dns,
            description_key="repair.dns.description",
        ),
        MenuItem(
            "repair.network",
            action=reset_network,
            description_key="repair.network.description",
            admin=AdminNeed.ALL,
            risky=True,
            confirm_key="repair.network.confirm",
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
        MenuItem(
            "maintenance.repair",
            REPAIR_MENU,
            description_key="maintenance.repair.description",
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

AUTO_REPORTS_MENU = Menu(
    "settings.auto_reports.title",
    (
        MenuItem(
            "setting.on",
            description_key="settings.auto_reports.on.description",
            choice=("auto_reports", True),
        ),
        MenuItem(
            "setting.off",
            description_key="settings.auto_reports.off.description",
            choice=("auto_reports", False),
        ),
    ),
)

REPORTS_MENU = Menu(
    "settings.reports.title",
    (
        MenuItem(
            "settings.auto_reports",
            AUTO_REPORTS_MENU,
            description_key="settings.auto_reports.description",
            setting="auto_reports",
        ),
        MenuItem(
            "settings.reports.open",
            action=open_reports,
            description_key="settings.reports.open.description",
            instant=True,
            read_only=True,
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
            "settings.reports",
            REPORTS_MENU,
            description_key="settings.reports.description",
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

_REPAIR_SHORTCUT = Shortcut(
    Key.LETTER_R, "R", "hint.go_repair", ("menu.maintenance", "maintenance.repair")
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
    ("analysis.network", analyze_network),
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
            shortcuts=(_REPAIR_SHORTCUT,),
        ),
        MenuItem(
            "analysis.devices",
            action=analyze_devices,
            description_key="analysis.devices.description",
        ),
        MenuItem(
            "analysis.network",
            action=analyze_network,
            description_key="analysis.network.description",
            description_values={"host": PING_HOST, "name": DNS_TEST_NAME},
            shortcuts=(_REPAIR_SHORTCUT,),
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
                _REPAIR_SHORTCUT,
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
            # Duas áreas podem ter o mesmo atalho, que só aparece uma vez
            shortcuts=tuple(
                dict.fromkeys(s for item in ANALYSIS_CHECKS_MENU.items for s in item.shortcuts)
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
