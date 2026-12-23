"""
Tabelas

Os menus que se criam ao abrir, a partir do que o Windows tem agora: os programas de arranque, as
tarefas agendadas, as unidades, os programas (instalados e da Store) e as atualizações.
Cada um devolve um `Menu` com uma opção por linha da tabela.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from caduceus.analysis.findings import Analysis, Finding, warnings_of
from caduceus.config import APP_DATA_EMPTY_MIN_AGE_DAYS, MAX_LISTED_PLACES
from caduceus.controllers.menu_model import AdminNeed, Menu, MenuItem, Percent
from caduceus.maintenance.apps.installed_programs import (
    InstalledProgram,
    list_installed_programs,
    remove_leftover_entry,
    uninstall_program,
)
from caduceus.maintenance.apps.store_apps import (
    StoreApp,
    list_store_apps,
    repair_store_app,
    reset_store_app,
)
from caduceus.maintenance.apps.winget_upgrades import (
    UpgradableApp,
    list_upgradable,
    update_apps,
)
from caduceus.maintenance.disk_usage import DiskUsage, Entry, show_in_explorer
from caduceus.maintenance.free_space import (
    app_versions,
    system_caches,
    temp_and_logs,
)
from caduceus.maintenance.free_space.android_folders import (
    AndroidFolder,
    delete_android_folders,
    find_android_folders,
)
from caduceus.maintenance.free_space.catalog import apps, browsers, developer
from caduceus.maintenance.free_space.cleaner import (
    Location,
    clean_locations,
    estimate_locations,
    idle_locations,
    preview_locations,
)
from caduceus.maintenance.free_space.found_caches import structural_cache_locations
from caduceus.maintenance.free_space.leftover_folders import (
    Leftover,
    delete_leftover_folders,
    find_leftover_folders,
)
from caduceus.maintenance.free_space.node_modules import (
    DELETABLE,
    Project,
    ProjectStatus,
    delete_node_modules,
    find_projects,
)
from caduceus.maintenance.free_space.orphan_caches import Orphan, delete_orphans, find_orphans
from caduceus.maintenance.free_space.personal_files import (
    DuplicateGroup,
    app_data_roots,
    delete_duplicates,
    delete_empty_folders,
    empty_folder_roots,
    find_duplicates,
    find_empty_app_data_folders,
    find_empty_folders,
    personal_folders,
)
from caduceus.maintenance.free_space.run_all import run_all
from caduceus.maintenance.free_space.unknown_folders import (
    UnknownFolder,
    find_unknown_folders,
    recycle_unknown_folders,
)
from caduceus.maintenance.free_space.vscode_workspaces import (
    Workspace,
    delete_workspaces,
    find_deleted_workspaces,
)
from caduceus.maintenance.performance.free_standby import standby_memory_bytes
from caduceus.maintenance.performance.idle_processes import (
    BackgroundProcess,
    find_background_processes,
    free_resources,
)
from caduceus.maintenance.performance.optimize_drives import Drive, list_drives, optimize_drive
from caduceus.maintenance.performance.scheduled_tasks import (
    TaskEntry,
    list_scheduled_tasks,
    toggle_task,
)
from caduceus.maintenance.performance.startup_programs import (
    StartupEntry,
    StartupSource,
    impact_of,
    is_enabled,
    list_startup_entries,
    toggle_startup,
)

_SOURCE_DESCRIPTIONS = {
    StartupSource.RUN_USER: "performance.startup.source.run_user",
    StartupSource.RUN_MACHINE: "performance.startup.source.run_machine",
    StartupSource.RUN_MACHINE_32: "performance.startup.source.run_machine",
    StartupSource.FOLDER_USER: "performance.startup.source.folder_user",
    StartupSource.FOLDER_MACHINE: "performance.startup.source.folder_machine",
    StartupSource.SERVICE: "performance.startup.source.service",
}
_UPDATER_DESCRIPTION = "performance.startup.source.service_updater"


def _description_key(entry: StartupEntry) -> str:
    if entry.source is StartupSource.SERVICE and not entry.needs_safe_mode_off:
        return _UPDATER_DESCRIPTION
    return _SOURCE_DESCRIPTIONS[entry.source]


def _startup_item(entry: StartupEntry) -> MenuItem:
    impact = impact_of(entry.memory_bytes)
    is_service = entry.source is StartupSource.SERVICE
    kind = "performance.startup.type.service" if is_service else "performance.startup.type.program"
    return MenuItem(
        f"startup:{entry.source.value}:{entry.name}",
        label=entry.label,
        action=toggle_startup(entry),
        state=lambda: is_enabled(entry),
        description_key=_description_key(entry),
        description_values={"command": entry.command or "-", "name": entry.name},
        admin=AdminNeed.ALL if entry.needs_admin else None,
        risky=entry.needs_safe_mode_off,
        cells=(entry.memory_bytes, f"performance.impact.{impact}" if impact else None, kind),
        instant=True,
    )


def startup_menu() -> Menu:
    """O menu dos programas de arranque, criado a partir do que o Windows tem registado agora."""
    items = tuple(_startup_item(entry) for entry in list_startup_entries())
    return Menu(
        "performance.startup.title",
        items
        or (
            MenuItem(
                "performance.startup.none", description_key="performance.startup.none.description"
            ),
        ),
        (
            ("performance.startup.column.memory", 9),
            ("performance.startup.column.impact", 6),
            ("performance.startup.column.type", 7),
        ),
    )


def _task_item(entry: TaskEntry) -> MenuItem:
    impact = impact_of(entry.memory_bytes)
    description_key = (
        "performance.tasks.item.protected.description"
        if entry.needs_safe_mode_off
        else "performance.tasks.item.description"
    )
    return MenuItem(
        f"task:{entry.full_name}",
        label=entry.name,
        action=toggle_task(entry),
        state=lambda: entry.enabled,
        description_key=description_key,
        description_values={"command": entry.command or "-", "name": entry.full_name},
        admin=AdminNeed.ALL,
        risky=entry.needs_safe_mode_off,
        cells=(
            entry.memory_bytes,
            f"performance.impact.{impact}" if impact else None,
            f"performance.tasks.{entry.trigger}",
        ),
        instant=True,
    )


def tasks_menu() -> Menu:
    """O menu das tarefas agendadas de arranque, criado a partir do que o Windows tem agora."""
    items = tuple(_task_item(entry) for entry in list_scheduled_tasks())
    return Menu(
        "performance.tasks.title",
        items
        or (
            MenuItem(
                "performance.tasks.none", description_key="performance.tasks.none.description"
            ),
        ),
        (
            ("performance.startup.column.memory", 9),
            ("performance.startup.column.impact", 6),
            ("performance.tasks.column.trigger", 7),
        ),
    )


def _drive_item(drive: Drive) -> MenuItem:
    media_key = f"performance.optimize_drives.media.{drive.media or 'unknown'}"
    return MenuItem(
        f"drive:{drive.letter}",
        label=drive.label,
        action=optimize_drive(drive) if drive.media is not None else None,
        description_key=f"{media_key}.description",
        description_values={"drive": drive.label},
        admin=AdminNeed.ALL,
        cells=(media_key, drive.size_bytes, drive.free_bytes),
        slow=True,
        refreshes_menu=True,
    )


def drives_menu() -> Menu:
    drives = list_drives()
    items = tuple(_drive_item(drive) for drive in drives or ())
    empty_key = (
        "performance.optimize_drives.failed"
        if drives is None
        else "performance.optimize_drives.none"
    )
    return Menu(
        "performance.optimize_drives.title",
        items or (MenuItem(empty_key, description_key=f"{empty_key}.description"),),
        (
            ("performance.optimize_drives.column.type", 8),
            ("performance.optimize_drives.column.size", 9),
            ("performance.optimize_drives.column.free", 9),
        ),
        name_key="performance.optimize_drives.column.name",
        cells_are_estimates=False,
    )


def _repair_reset_options(app: StoreApp | None) -> tuple[MenuItem, MenuItem]:
    if app is None:
        repair = MenuItem("programs.repair", unavailable=True)
        return repair, MenuItem("programs.reset", unavailable=True)
    values = {"name": app.full_name, "version": app.version or "-"}
    repair = MenuItem(
        "programs.repair",
        action=repair_store_app(app),
        description_key="programs.repair.description",
        description_values=values,
    )
    reset = MenuItem(
        "programs.reset",
        action=reset_store_app(app),
        description_key="programs.reset.description",
        description_values=values,
        risky=True,
        confirm_key="programs.reset.confirm",
    )
    return repair, reset


def _uninstall_option(program: InstalledProgram | None) -> MenuItem:
    """Desinstalar. Se o desinstalador já não existe, escolher a opção limpa o resto que ficou no
    registo (e não abre nada); essa limpeza não põe o sistema em risco."""
    if program is None:
        return MenuItem("programs.uninstall", unavailable=True)
    values = {
        "name": program.name,
        "publisher": program.publisher or "-",
        "version": program.version or "-",
        "installed": program.installed_on or "-",
        "command": program.uninstall_command,
        "location": program.install_location or "-",
    }
    if program.has_missing_uninstaller:
        return MenuItem(
            "programs.uninstall",
            action=remove_leftover_entry(program),
            description_key="programs.uninstall.stale.description",
            description_values=values,
            admin=AdminNeed.ALL if program.entry_needs_admin else None,
            confirm_key="programs.uninstall.stale.confirm",
            refreshes_menu=True,
        )
    return MenuItem(
        "programs.uninstall",
        action=uninstall_program(program),
        description_key=(
            "programs.uninstall.protected.description"
            if program.needs_safe_mode_off
            else "programs.uninstall.description"
        ),
        description_values=values,
        risky=program.needs_safe_mode_off,
        refreshes_menu=True,
    )


def _actions_menu(name: str, app: StoreApp | None, program: InstalledProgram | None) -> Menu:
    """As três possibilidades de um programa; as que não se aplicam a ele ficam esbatidas."""
    repair, reset = _repair_reset_options(app)
    return Menu("programs.title", (repair, reset, _uninstall_option(program)), title=name)


def _program_row(program: InstalledProgram) -> MenuItem:
    return MenuItem(
        f"program:{program.hive}:{program.key_path}",
        label=program.name,
        submenu=_actions_menu(program.name, None, program),
        description_key="programs.item.description",
        description_values={
            "name": program.name,
            "publisher": program.publisher or "-",
            "version": program.version or "-",
            "installed": program.installed_on or "-",
        },
        cells=(program.version or None, program.size_bytes),
    )


def _store_row(app: StoreApp) -> MenuItem:
    return MenuItem(
        f"store:{app.full_name}",
        label=app.name,
        submenu=_actions_menu(app.name, app, None),
        description_key="programs.item.store.description",
        description_values={"name": app.full_name, "version": app.version or "-"},
        cells=(app.version or None, None),
    )


def programs_menu() -> Menu:
    """O menu dos programas instalados e das aplicações da Store, criado a partir do que o Windows
    tem registado agora. Cada linha abre o menu com o que se pode fazer com ela."""
    rows = [
        *(_program_row(program) for program in list_installed_programs()),
        *(_store_row(app) for app in list_store_apps()),
    ]
    items = tuple(sorted(rows, key=lambda item: (item.label or "").casefold()))
    return Menu(
        "programs.title",
        items or (MenuItem("programs.none", description_key="programs.none.description"),),
        (("programs.column.version", 14), ("programs.column.size", 9)),
        name_width=22,
        cells_are_estimates=False,
    )


def _update_item(app: UpgradableApp) -> MenuItem:
    return MenuItem(
        f"update:{app.package_id}",
        label=app.name,
        action=update_apps([app]),
        description_key="updates.item.description",
        description_values={
            "name": app.name,
            "id": app.package_id,
            "version": app.version or "-",
            "available": app.available or "-",
        },
        cells=(app.version or None, app.available or None),
        refreshes_menu=True,
    )


def _update_empty_item(failed: bool) -> MenuItem:
    key = "updates.failed" if failed else "updates.none"
    return MenuItem(key, description_key=f"{key}.description")


def updates_menu() -> Menu:
    """O menu das aplicações com atualização, criado a partir do que o winget encontra agora, com
    a opção que as atualiza todas no fim."""
    listed = list_upgradable()
    apps = listed or []
    items = tuple(_update_item(app) for app in apps)
    if apps:
        items += (
            MenuItem(
                "updates.update_all",
                action=update_apps(apps),
                description_key="updates.update_all.description",
                runs_all=True,
                refreshes_menu=True,
            ),
        )
    return Menu(
        "updates.title",
        items or (_update_empty_item(failed=listed is None),),
        (("updates.column.current", 18), ("updates.column.latest", 18)),
        name_width=22,
    )


def _project_item(project: Project) -> MenuItem:
    status = f"node_modules.status.{project.status.value}"
    return MenuItem(
        f"node_modules:{project.root}",
        label=project.name,
        description_key=f"{status}.description",
        description_values={"path": str(project.root)},
        unavailable=project.status not in DELETABLE,
        cells=(project.size_bytes, project.last_used, status),
        refreshes_menu=True,
    )


def _delete_item(projects: Sequence[Project]) -> MenuItem:
    active = any(project.status is ProjectStatus.ACTIVE for project in projects)
    return MenuItem(
        "node_modules.delete",
        action=delete_node_modules(projects),
        confirm_key="node_modules.confirm.active" if active else "node_modules.confirm",
        description_values={"count": str(len(projects))},
    )


def node_modules_menu() -> Menu:
    """Os projetos com node_modules encontrados nos discos fixos, para marcar os que se apagam."""
    projects = {f"node_modules:{p.root}": p for p in find_projects()}
    items = tuple(_project_item(project) for project in projects.values())
    return Menu(
        "node_modules.title",
        items or (MenuItem("node_modules.none", description_key="node_modules.none.description"),),
        (
            ("node_modules.column.size", 9),
            ("node_modules.column.last_used", 11),
            ("node_modules.column.status", 11),
        ),
        name_width=21,
        name_key="node_modules.column.project",
        cells_are_estimates=False,
        unavailable_key="blocked.node_modules",
        batch=lambda marked: _delete_item([projects[item.label_key] for item in marked]),
    )


def _workspace_item(workspace: Workspace) -> MenuItem:
    return MenuItem(
        f"workspace:{workspace.storage.name}",
        label=workspace.project.name,
        description_key="vscode_workspaces.item.description",
        description_values={"path": str(workspace.project)},
        cells=(workspace.size_bytes, workspace.last_used),
        refreshes_menu=True,
    )


def _delete_workspaces_item(workspaces: Sequence[Workspace]) -> MenuItem:
    return MenuItem(
        "vscode_workspaces.delete",
        action=delete_workspaces(workspaces),
        confirm_key="vscode_workspaces.confirm",
        description_values={"count": str(len(workspaces))},
    )


def vscode_workspaces_menu() -> Menu:
    """O que o VS Code guardou de pastas que já não existem, para marcar o que se apaga."""
    workspaces = {f"workspace:{w.storage.name}": w for w in find_deleted_workspaces()}
    items = tuple(_workspace_item(workspace) for workspace in workspaces.values())
    empty = MenuItem("vscode_workspaces.none", description_key="vscode_workspaces.none.description")
    return Menu(
        "vscode_workspaces.title",
        items or (empty,),
        (("node_modules.column.size", 9), ("node_modules.column.last_used", 11)),
        name_width=30,
        name_key="node_modules.column.project",
        cells_are_estimates=False,
        batch=lambda marked: _delete_workspaces_item([workspaces[i.label_key] for i in marked]),
    )


def _cache_menu(title: str, locations: Sequence[Location]) -> Menu:
    groups: dict[str, list[Location]] = {}
    for location in locations:
        groups.setdefault(location.label_key, []).append(location)
    idle = idle_locations(locations)

    def item(key: str, group: list[Location]) -> MenuItem:
        eligible = [replace(location, processes=()) for location in group if location in idle]
        return MenuItem(
            key,
            description_key="cleanup.cache.item",
            cells=(estimate_locations(eligible),),
            preview=preview_menu(lambda: preview_locations(group)),
        )

    def batch(marked: Sequence[MenuItem]) -> MenuItem:
        selected = tuple(location for entry in marked for location in groups[entry.label_key])
        return MenuItem(
            title,
            action=lambda report: clean_locations(selected, report),
            confirm_key="cleanup.selected.confirm",
        )

    return Menu(
        title,
        tuple(item(key, group) for key, group in groups.items()),
        (("node_modules.column.size", 10),),
        name_width=42,
        batch=batch,
    )


def cache_locations() -> tuple[Location, ...]:
    """As caches dos navegadores e das aplicações, com as versões antigas e as caches sem nome na
    lista que há agora."""
    named = (
        *browsers.LOCATIONS,
        *apps.LOCATIONS,
        *app_versions.old_version_locations(),
    )
    # O que as outras opções do menu já limpam não entra outra vez
    others = (*developer.LOCATIONS, *system_caches.LOCATIONS, *temp_and_logs.LOCATIONS)
    return (*named, *structural_cache_locations((*named, *others)))


def caches_menu() -> Menu:
    return _cache_menu("cleanup.cache.title", cache_locations())


def _android_item(folder: AndroidFolder) -> MenuItem:
    return MenuItem(
        f"android:{folder.path}",
        label=f"{'AVD' if folder.kind == 'emulator' else 'NDK'} {folder.name}",
        description_key=f"android.{folder.kind}.description",
        description_values={"path": str(folder.path)},
        cells=(folder.size_bytes, folder.changed),
        refreshes_menu=True,
    )


def _delete_android_item(folders: Sequence[AndroidFolder]) -> MenuItem:
    return MenuItem(
        "android.delete",
        action=delete_android_folders(folders),
        confirm_key="android.confirm",
        description_values={"count": str(len(folders))},
    )


def android_menu() -> Menu:
    """Os emuladores e as versões do NDK, para marcar o que se apaga."""
    folders = {f"android:{f.path}": f for f in find_android_folders()}
    items = tuple(_android_item(folder) for folder in folders.values())
    empty = MenuItem("android.none", description_key="android.none.description")
    return Menu(
        "android.title",
        items or (empty,),
        (("node_modules.column.size", 9), ("android.column.changed", 11)),
        name_width=30,
        name_key="android.column.name",
        cells_are_estimates=False,
        batch=lambda marked: _delete_android_item([folders[i.label_key] for i in marked]),
    )


def _place(path: Path) -> str:
    """O nome com a pasta onde está, para distinguir nomes iguais em sítios diferentes."""
    parent = path.parent
    return path.name if parent == Path(path.anchor) else f"{parent.name}\\{path.name}"


def _copies_list(copies: Sequence[Path]) -> str:
    listed = [f"• {path}" for path in copies[:MAX_LISTED_PLACES]]
    if len(copies) > MAX_LISTED_PLACES:
        listed.append(f"• +{len(copies) - MAX_LISTED_PLACES}")
    return "\n".join(listed)


def duplicate_files_menu() -> Menu:
    roots = personal_folders()
    groups = {
        f"duplicate:{group.digest}:{group.paths!r}": group for group in find_duplicates(roots)
    }

    def copies_preview(group: DuplicateGroup) -> Callable[[], Menu]:
        return preview_menu(lambda: [(path, group.size) for path in group.paths[1:]])

    items = tuple(
        MenuItem(
            key,
            label=_place(group.paths[0]),
            description_key="cleanup.duplicate.item",
            description_values={
                "path": str(group.paths[0]),
                "count": str(len(group.paths) - 1),
                "copies": _copies_list(group.paths[1:]),
            },
            cells=(group.reclaimable, str(len(group.paths) - 1)),
            preview=copies_preview(group),
        )
        for key, group in groups.items()
    )
    return Menu(
        "cleanup.duplicate.title",
        items or (MenuItem("cleanup.selection.none"),),
        (("node_modules.column.size", 10), ("cleanup.duplicate.copies", 8)),
        name_key="cleanup.duplicate.keeper",
        name_width=35,
        cells_are_estimates=False,
        batch=lambda marked: MenuItem(
            "cleanup.duplicates",
            action=delete_duplicates([groups[item.label_key] for item in marked], roots),
            confirm_key="cleanup.selected.confirm",
        ),
    )


def _app_folder(path: Path, roots: Sequence[Path]) -> str:
    """A aplicação a que a pasta pertence: a pasta do primeiro nível onde está."""
    root = next(root for root in roots if root in path.parents)
    app = path.relative_to(root).parts[0]
    return app if app.startswith(".") else f"{root.name}\\{app}"


def _empty_item(key: str, label: str, paths: Sequence[Path]) -> MenuItem:
    if len(paths) == 1:
        return MenuItem(
            key,
            label=label,
            description_key="cleanup.empty.item",
            description_values={"path": str(paths[0])},
            cells=(0, "1"),
        )
    return MenuItem(
        key,
        label=label,
        description_key="cleanup.empty.app_item",
        description_values={"count": str(len(paths)), "days": str(APP_DATA_EMPTY_MIN_AGE_DAYS)},
        cells=(0, str(len(paths))),
        preview=preview_menu(lambda: [(path, 0) for path in paths]),
    )


def empty_folders_menu() -> Menu:
    """As pastas vazias: uma linha por pasta, e nas das aplicações uma linha por aplicação."""
    roots, app_data = empty_folder_roots(), app_data_roots()
    groups = {f"empty:{path}": (_place(path), [path]) for path in find_empty_folders(roots)}
    for path in find_empty_app_data_folders(app_data):
        app = _app_folder(path, app_data)
        groups.setdefault(f"empty-app:{app}", (app, []))[1].append(path)
    items = tuple(_empty_item(key, label, paths) for key, (label, paths) in groups.items())
    return Menu(
        "cleanup.empty.title",
        items or (MenuItem("cleanup.selection.none"),),
        (("node_modules.column.size", 10), ("cleanup.empty.column.count", 8)),
        name_width=42,
        cells_are_estimates=False,
        batch=lambda marked: MenuItem(
            "cleanup.empty_folders",
            action=delete_empty_folders(
                [path for item in marked for path in groups[item.label_key][1]],
                (*roots, *app_data),
            ),
            confirm_key="cleanup.selected.confirm",
        ),
    )


def _unknown_item(folder: UnknownFolder) -> MenuItem:
    return MenuItem(
        f"unknown:{folder.path}",
        label=_place(folder.path),
        description_key="cleanup.unknown.item",
        description_values={"path": str(folder.path)},
        cells=(folder.size, folder.last_used, f"cleanup.unknown.holds.{folder.holds or 'none'}"),
        preview=preview_menu(
            lambda: preview_locations(
                (Location(str(folder.path), "cleanup.unknown_folders", min_age_hours=0),)
            )
        ),
    )


def _recycle_item(folders: Sequence[UnknownFolder]) -> MenuItem:
    return MenuItem(
        "cleanup.unknown_folders",
        action=recycle_unknown_folders(folders),
        confirm_key="cleanup.unknown.confirm",
        description_values={"count": str(len(folders))},
    )


def unknown_folders_menu() -> Menu:
    """As pastas sem programa instalado, para marcar o que vai para a reciclagem."""
    folders = {f"unknown:{folder.path}": folder for folder in find_unknown_folders()}
    items = tuple(_unknown_item(folder) for folder in folders.values())
    return Menu(
        "cleanup.unknown.title",
        items or (MenuItem("cleanup.selection.none"),),
        (
            ("node_modules.column.size", 10),
            ("node_modules.column.last_used", 11),
            ("cleanup.unknown.column.holds", 10),
        ),
        name_width=36,
        cells_are_estimates=False,
        batch=lambda marked: _recycle_item([folders[item.label_key] for item in marked]),
    )


def _delete_leftovers_item(orphans: Sequence[Orphan], leftovers: Sequence[Leftover]) -> MenuItem:
    stages = []
    if orphans:
        stages.append(("cleanup.orphan.caches", False, delete_orphans(orphans)))
    if leftovers:
        stages.append(("cleanup.leftover.result", True, delete_leftover_folders(leftovers)))
    return MenuItem(
        "cleanup.orphan_caches", action=run_all(stages), confirm_key="cleanup.selected.confirm"
    )


def orphan_caches_menu() -> Menu:
    """As caches de aplicações desinstaladas e as pastas inteiras de software que já não está."""
    orphans = {f"orphan:{orphan.category}": orphan for orphan in find_orphans()}
    leftovers = {f"leftover:{item.path}": item for item in find_leftover_folders()}
    items = tuple(
        MenuItem(
            key,
            label=orphan.evidence.name,
            description_key="cleanup.orphan.item",
            description_values={"path": orphan.evidence.install_location},
            cells=(orphan.size,),
        )
        for key, orphan in orphans.items()
    )
    items += tuple(
        MenuItem(
            key,
            label=_place(leftover.path),
            description_key="cleanup.leftover.item",
            description_values={"path": str(leftover.path)},
            cells=(leftover.size,),
        )
        for key, leftover in leftovers.items()
    )
    return Menu(
        "cleanup.orphan.title",
        items or (MenuItem("cleanup.selection.none"),),
        (("node_modules.column.size", 10),),
        name_width=42,
        cells_are_estimates=False,
        batch=lambda marked: _delete_leftovers_item(
            [orphans[i.label_key] for i in marked if i.label_key in orphans],
            [leftovers[i.label_key] for i in marked if i.label_key in leftovers],
        ),
    )


_STANDBY_KEY = "performance.standby"


def _process_item(process: BackgroundProcess) -> MenuItem:
    state = "frozen" if process.frozen else "background"
    return MenuItem(
        f"process:{process.path}",
        label=Path(process.path).name,
        description_key=f"performance.processes.{state}.description",
        # Sem a chave «path»: a confirmação lista os nomes, que são mais fáceis de reconhecer
        description_values={"executable": process.path, "count": str(len(process.process_ids))},
        cells=(
            process.memory_bytes,
            Percent(process.cpu_percent),
            Percent(process.gpu_percent),
            f"performance.processes.state.{state}",
        ),
        refreshes_menu=True,
    )


def free_resources_menu() -> Menu:
    """A memória em standby e os programas bloqueados ou em segundo plano, para marcar."""
    processes = {f"process:{p.path}": p for p in find_background_processes()}
    standby = MenuItem(
        _STANDBY_KEY,
        description_key="performance.standby.description",
        admin=AdminNeed.ALL,
        cells=(standby_memory_bytes(), None, None, "performance.processes.state.cache"),
        refreshes_menu=True,
    )
    return Menu(
        "performance.processes.title",
        (standby, *(_process_item(process) for process in processes.values())),
        (
            ("performance.startup.column.memory", 9),
            ("performance.processes.column.cpu", 4),
            ("performance.processes.column.gpu", 4),
            ("performance.processes.column.state", 10),
        ),
        name_width=24,
        name_key="performance.processes.column.name",
        cells_are_estimates=False,
        batch_hint="hint.free",
        batch=lambda marked: MenuItem(
            "performance.free_standby",
            action=free_resources(
                [processes[i.label_key] for i in marked if i.label_key in processes],
                standby=any(i.label_key == _STANDBY_KEY for i in marked),
            ),
            confirm_key="performance.processes.confirm",
        ),
    )


_MAX_LISTED_ENTRIES = 300


def _file_item(
    path: Path, size: int, label: str, kind: tuple[str, ...] = ("disk_usage.kind.file",)
) -> MenuItem:
    return MenuItem(
        f"file:{path}",
        label=label,
        action=show_in_explorer(path),
        description_key="disk_usage.file.description",
        description_values={"path": str(path)},
        cells=(size, *kind),
        instant=True,
        read_only=True,
    )


def _usage_item(usage: DiskUsage, entry: Entry, label: str) -> MenuItem:
    if not entry.is_folder:
        return _file_item(entry.path, entry.size_bytes, label)
    return MenuItem(
        f"folder:{entry.path}",
        label=label,
        submenu_loader=lambda: _folder_menu(usage, entry.path),
        description_key="disk_usage.folder.description",
        description_values={"path": str(entry.path)},
        cells=(entry.size_bytes, "disk_usage.kind.folder"),
    )


def _usage_menu(items: Sequence[MenuItem], title: str | None = None) -> Menu:
    empty = MenuItem("disk_usage.empty", description_key="disk_usage.empty.description")
    return Menu(
        "disk_usage.title",
        tuple(items[:_MAX_LISTED_ENTRIES]) or (empty,),
        (("disk_usage.column.size", 9), ("disk_usage.column.kind", 6)),
        name_width=34,
        name_key="disk_usage.column.name",
        cells_are_estimates=False,
        title=title,
    )


def _folder_menu(usage: DiskUsage, folder: Path) -> Menu:
    items = [_usage_item(usage, entry, entry.path.name) for entry in usage.children(folder)]
    return _usage_menu(items, title=str(folder))


def drives_usage_menu(usage: DiskUsage, drives: Callable[[], Sequence[str]]) -> Callable[[], Menu]:
    """O que se abre depois de medir: uma linha por disco, com o que ocupa."""

    def build() -> Menu:
        entries = [Entry(Path(d), usage.size_of(Path(d)), is_folder=True) for d in drives()]
        return _usage_menu([_usage_item(usage, entry, str(entry.path)) for entry in entries])

    return build


def preview_menu(find: Callable[[], Sequence[tuple[Path, int]]]) -> Callable[[], Menu]:
    """O que uma limpeza apagaria agora, do que mais ocupa para o que menos ocupa."""

    def build() -> Menu:
        items = tuple(
            _file_item(path, size, path.name, kind=())
            for path, size in find()[:_MAX_LISTED_ENTRIES]
        )
        empty = MenuItem("preview.empty", description_key="preview.empty.description")
        return Menu(
            "preview.title",
            items or (empty,),
            (("disk_usage.column.size", 9),),
            name_width=42,
            name_key="disk_usage.column.name",
            cells_are_estimates=False,
        )

    return build


def _warning_label(texts: Mapping[str, str], area: str | None, finding: Finding) -> str:
    values = {name: str(value) for name, value in finding.values.items()}
    label = texts.get(finding.label_key, finding.label_key).format(**values)
    return label if area is None else f"{texts.get(area, area)} · {label}"


def warnings_menu(analysis: Analysis, ignored: frozenset[str], texts: Mapping[str, str]) -> Menu:
    """Os avisos de um relatório, cada um a dizer se conta ou se está ignorado."""
    items = tuple(
        MenuItem(
            finding.warning_id,
            label=_warning_label(texts, area, finding),
            description_key="warning.description",
            cells=("warning.ignored" if finding.warning_id in ignored else "warning.shown",),
        )
        for area, finding in warnings_of(analysis)
    )
    return Menu(
        "warning.title",
        items,
        (("warning.column.state", 8),),
        name_width=48,
        name_key="warning.column.name",
        cells_are_estimates=False,
    )
