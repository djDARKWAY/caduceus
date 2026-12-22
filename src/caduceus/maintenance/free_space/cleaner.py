"""
Limpeza de pastas

O motor comum às ações que apagam ficheiros: recebe uma lista de locais, apaga o que está dentro
deles e devolve o resultado. Regras: nunca apaga a própria pasta do local, nunca segue atalhos nem
junções (e recusa um local que seja um, ou esteja dentro de um), salta os ficheiros em uso ou
protegidos, ignora o que for mais recente do que a idade mínima do local, e salta os locais que
exigem administrador quando o Caduceus não o é. Num local marcado como `whole`, cada pasta apaga-se
inteira ou nada.
"""

import contextlib
import glob
import os
import shutil
import stat
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from caduceus.config import CLEANUP_MIN_AGE_HOURS
from caduceus.maintenance.actions import Outcome, Report, Row, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.log import record_deleted
from caduceus.maintenance.powershell import json_records, run_powershell

_SECONDS_PER_HOUR = 3600
_LINK_OR_OFFLINE = 0x400 | 0x1000 | 0x40000 | 0x400000
_LOADABLE = (".exe", ".dll", ".node")


@dataclass(frozen=True)
class Location:
    path: str
    label_key: str
    pattern: str = "*"
    min_age_hours: int = CLEANUP_MIN_AGE_HOURS
    needs_admin: bool = False
    files_only: bool = False
    keep: tuple[str, ...] = ()  # nomes que nunca se apagam (sem distinguir maiúsculas)
    processes: tuple[str, ...] = ()  # só se limpa com estas aplicações fechadas
    whole: bool = False  # cada pasta apaga-se inteira ou nada, seja qual for a idade


def running_process_names() -> set[str] | None:
    records = json_records(
        run_powershell(
            "$ErrorActionPreference = 'Stop'; "
            "ConvertTo-Json -InputObject @(Get-Process | Select-Object ProcessName) -Compress"
        )
    )
    if records is None:
        return None
    return {str(record.get("ProcessName", "")).casefold() for record in records}


def idle_locations(locations: Sequence[Location]) -> tuple[Location, ...]:
    if not any(location.processes for location in locations):
        return tuple(locations)
    running = running_process_names()
    return tuple(
        location
        for location in locations
        if not location.processes
        or (
            running is not None
            and not any(name.casefold() in running for name in location.processes)
        )
    )


@dataclass(frozen=True)
class _Stats:
    items: int = 0
    bytes_freed: int = 0

    def __add__(self, other: "_Stats") -> "_Stats":
        return _Stats(self.items + other.items, self.bytes_freed + other.bytes_freed)


def _delete_file(path: Path) -> bool:
    try:
        path.unlink()
    except PermissionError:
        try:
            path.chmod(stat.S_IWRITE)
            path.unlink()
        except OSError:
            return False
    except OSError:
        return False
    return True


def _remove_file(path: Path, info: os.stat_result, cutoff: float | None) -> _Stats:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1 or _too_recent(info, cutoff):
        return _Stats()
    if _delete_file(path):
        return _Stats(items=1, bytes_freed=info.st_size)
    return _Stats()


def _remove_directory(path: Path, cutoff: float | None) -> _Stats:
    # `scandir` dá o tipo e o tamanho de cada entrada na própria listagem, sem mais chamadas ao
    # sistema por ficheiro. A lista fecha-se antes de apagar, para não mudar a pasta que se lê
    with os.scandir(path) as listing:
        children = list(listing)
    stats = _Stats()
    for child in children:
        stats += _remove_entry(child, cutoff)
    # A pasta fica quando ainda tem ficheiros (em uso, protegidos ou recentes)
    with contextlib.suppress(OSError):
        path.rmdir()
    return stats


def _remove_entry(entry: os.DirEntry[str], cutoff: float | None) -> _Stats:
    try:
        info = entry.stat(follow_symlinks=False)
        if (
            entry.is_symlink()
            or entry.is_junction()
            or getattr(info, "st_file_attributes", 0) & _LINK_OR_OFFLINE
        ):
            return _Stats()
        if stat.S_ISDIR(info.st_mode):
            return _remove_directory(Path(entry.path), cutoff)
        return _remove_file(Path(entry.path), info, cutoff)
    except OSError:
        return _Stats()


def _remove(path: Path, cutoff: float | None) -> _Stats:
    """Apaga uma entrada do local (um ficheiro ou uma pasta com tudo o que tem dentro)."""
    try:
        if _is_behind_a_link(path):
            return _Stats()
        if path.is_dir():
            return _remove_directory(path, cutoff)
        return _remove_file(path, path.lstat(), cutoff)
    except OSError:
        return _Stats()


def _cutoff(location: Location, now: float) -> float | None:
    if location.whole or not location.min_age_hours:
        return None
    return now - location.min_age_hours * _SECONDS_PER_HOUR


def _is_behind_a_link(folder: Path) -> bool:
    """Verdadeiro se a pasta, ou uma das que a contêm, é um atalho ou junção: o que lá está
    pertence a outro sítio, e quem os pode criar pode apontá-los para fora do local de limpeza."""
    return any(
        path.is_symlink()
        or path.is_junction()
        or getattr(path.lstat(), "st_file_attributes", 0) & _LINK_OR_OFFLINE
        for path in (folder, *folder.parents)
    )


def _too_recent(info: os.stat_result, cutoff: float | None) -> bool:
    return cutoff is not None and info.st_mtime > cutoff


def _entry_size(entry: os.DirEntry[str], cutoff: float | None) -> int:
    try:
        info = entry.stat(follow_symlinks=False)
        if (
            entry.is_symlink()
            or entry.is_junction()
            or getattr(info, "st_file_attributes", 0) & _LINK_OR_OFFLINE
        ):
            return 0
        if stat.S_ISDIR(info.st_mode):
            return _directory_size(entry.path, cutoff)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            return 0
    except OSError:
        return 0  # o que não se consegue ler não conta para a estimativa
    return 0 if _too_recent(info, cutoff) else info.st_size


def _directory_size(path: str, cutoff: float | None) -> int:
    checkpoint()
    try:
        with os.scandir(path) as listing:
            return sum(_entry_size(entry, cutoff) for entry in listing)
    except OSError:
        return 0


def folder_size(path: Path, cutoff: float | None = None) -> int:
    """Bytes de um ficheiro ou pasta, só de leitura e sem seguir atalhos nem junções."""
    try:
        info = path.lstat()
        if (
            path.is_symlink()
            or path.is_junction()
            or getattr(info, "st_file_attributes", 0) & _LINK_OR_OFFLINE
        ):
            return 0
        if stat.S_ISDIR(info.st_mode):
            return _directory_size(str(path), cutoff)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            return 0
    except OSError:
        return 0
    return 0 if _too_recent(info, cutoff) else info.st_size


def _retry_as_writable(function: Callable[[str], object], path: str, _: BaseException) -> None:
    with contextlib.suppress(OSError):
        os.chmod(path, stat.S_IWRITE)
        function(path)


def _is_loaded(path: str) -> bool:
    """O Windows recusa abrir para escrita um executável ou uma biblioteca que está carregada."""
    try:
        if not os.stat(path).st_mode & stat.S_IWRITE:
            os.chmod(path, stat.S_IWRITE)  # um ficheiro só de leitura também a recusaria
        with open(path, "rb+"):
            return False
    except OSError:
        return True


def is_in_use(folder: Path) -> bool:
    """Se há um programa a correr de dentro da pasta, ou uma biblioteca dela carregada."""
    for current, folders, files in os.walk(f"\\\\?\\{folder}"):
        folders[:] = [n for n in folders if not os.path.isjunction(os.path.join(current, n))]
        if any(
            _is_loaded(os.path.join(current, name))
            for name in files
            if name.lower().endswith(_LOADABLE)
        ):
            return True
    return False


def delete_whole_folder(folder: Path) -> tuple[int, Path | None] | None:
    """Apaga a pasta inteira ou nada. Devolve os bytes apagados e o que sobrou, se sobrou algo, ou
    None se está em uso."""
    # O Windows deixa mudar o nome a uma pasta com um programa a correr lá dentro, por isso esse
    # caso verifica-se antes. Com um ficheiro de dados aberto, é a mudança de nome que é recusada
    if is_in_use(folder):
        return None
    aside = folder.with_name(f"{folder.name}.caduceus-delete")
    try:
        os.rename(folder, aside)
    except OSError:
        return None
    size = folder_size(aside)
    shutil.rmtree(f"\\\\?\\{aside}", onexc=_retry_as_writable)
    if aside.exists():
        return size - folder_size(aside), aside
    return size, None


def _remove_whole(folder: Path) -> tuple[_Stats, Path | None]:
    """Apaga a pasta inteira ou nada. Devolve o que apagou e o que ficou, se ficou algo."""
    try:
        if _is_behind_a_link(folder):
            return _Stats(), None
    except OSError:
        return _Stats(), folder
    deleted = delete_whole_folder(folder)
    if deleted is None:
        return _Stats(), folder
    size, leftover = deleted
    return _Stats(items=0 if leftover else 1, bytes_freed=size), leftover


def _roots(location: Location) -> list[Path]:
    """As pastas do local: o caminho com as variáveis expandidas, ou as que um `*` encontra."""
    expanded = os.path.expandvars(location.path)
    if not Path(expanded).is_absolute():
        return []  # uma variável em falta não pode redirecionar a limpeza para a pasta atual
    if "*" not in expanded:
        return [Path(expanded)]
    return [Path(match) for match in sorted(glob.glob(expanded))]


def subfolders(folder: Path) -> list[Path]:
    """As pastas diretamente dentro de `folder`, sem atalhos nem junções."""
    if not folder.is_absolute():
        return []  # uma variável em falta não pode apontar a procura para a pasta atual
    try:
        with os.scandir(folder) as listing:
            return [
                Path(entry.path)
                for entry in listing
                if entry.is_dir(follow_symlinks=False) and not entry.is_junction()
            ]
    except OSError:
        return []


def cleaned_folders(locations: Sequence[Location]) -> tuple[str, ...]:
    """As pastas que os locais esvaziam por inteiro, em minúsculas e terminadas em separador."""
    return tuple(
        str(root).casefold() + os.sep
        for location in locations
        if location.pattern == "*"
        for root in _roots(location)
    )


# As pastas de cache que as aplicações baseadas no Chromium guardam dentro de cada perfil. A `Code
# Cache` já inclui a `Code Cache\js`
_CHROMIUM_CACHE_FOLDERS = ("Cache", "Code Cache", "GPUCache")


def chromium_caches(profile_folder: str, label_key: str) -> tuple[Location, ...]:
    """Os locais de cache de um perfil de uma aplicação baseada no Chromium."""
    return tuple(
        Location(rf"{profile_folder}\{folder}", label_key) for folder in _CHROMIUM_CACHE_FOLDERS
    )


def estimate_locations(locations: Sequence[Location]) -> int:
    """Quanto `clean_locations` libertaria agora, pelas mesmas regras e sem apagar nada."""
    admin = is_admin()
    now = time.time()
    total = 0
    for location in idle_locations(locations):
        if location.needs_admin and not admin:
            continue
        cutoff = _cutoff(location, now)
        for root in _roots(location):
            try:
                entries = _entries_to_clean(location, root, admin)
            except (_NeedsAdministrator, _Refused):
                continue
            total += sum(folder_size(entry, cutoff) for entry in entries or ())
    return total


def preview_locations(locations: Sequence[Location]) -> list[tuple[Path, int]]:
    """O que `clean_locations` apagaria agora e quanto ocupa cada entrada, pelas mesmas regras."""
    admin = is_admin()
    now = time.time()
    found: dict[Path, int] = {}
    for location in idle_locations(locations):
        if location.needs_admin and not admin:
            continue
        cutoff = _cutoff(location, now)
        for root in _roots(location):
            try:
                entries = _entries_to_clean(location, root, admin)
            except (_NeedsAdministrator, _Refused):
                continue
            for entry in entries or ():
                size = folder_size(entry, cutoff)
                if size:
                    found[entry] = size
    return sorted(found.items(), key=lambda pair: pair[1], reverse=True)


class _NeedsAdministrator(Exception):
    """O local só se limpa como administrador."""


class _Refused(Exception):
    """O local não se limpa: não se consegue ler, ou é (ou está dentro de) um atalho ou junção."""


def _entries_to_clean(location: Location, root: Path, admin: bool) -> list[Path] | None:
    """As entradas do local que a limpeza apaga, ou None se a pasta não existe."""
    needs_admin = location.needs_admin and not admin
    try:
        if not root.is_dir():
            return None
        if needs_admin:
            raise _NeedsAdministrator
        if _is_behind_a_link(root):
            raise _Refused
        kept = {name.casefold() for name in location.keep}
        with os.scandir(root) as listing:
            return [
                Path(entry.path)
                for entry in listing
                if fnmatch(entry.name, location.pattern)
                and entry.name.casefold() not in kept
                and (not location.files_only or entry.is_file(follow_symlinks=False))
            ]
    except PermissionError as error:
        # Sem administrador, até ver se a pasta existe pode ser negado
        raise (_NeedsAdministrator if needs_admin else _Refused) from error
    except OSError as error:
        raise _Refused from error


def clean_locations(locations: Sequence[Location], report: Report) -> Outcome:
    admin = is_admin()
    now = time.time()
    admin_required: list[str] = []
    failures: list[str] = []
    work: list[tuple[Path, float | None, Location]] = []
    totals: dict[str, _Stats] = {}
    admin_categories: set[str] = set()
    idle = idle_locations(locations)
    for location in locations:
        if location not in idle:
            # Uma linha por local, mesmo que o `*` encontre várias pastas
            with contextlib.suppress(OSError):
                if any(root.is_dir() for root in _roots(location)):
                    failures.append(os.path.expandvars(location.path))
            continue
        cutoff = _cutoff(location, now)
        for root in _roots(location):
            try:
                entries = _entries_to_clean(location, root, admin)
            except _NeedsAdministrator:
                admin_required.append(str(root))
                continue
            except _Refused:
                failures.append(str(root))
                continue
            if entries is None:
                continue
            totals.setdefault(location.label_key, _Stats())
            if location.needs_admin:
                admin_categories.add(location.label_key)
            work += [(entry, cutoff, location) for entry in entries]

    for done, (entry, cutoff, location) in enumerate(work):
        report(Step("cleanup.cleaning.step", done, len(work), {"path": str(entry)}))
        if location.whole and os.path.isdir(entry):
            removed, left = _remove_whole(entry)
            if left:
                failures.append(str(left))
        else:
            removed = _remove(entry, cutoff)
        if removed.items or removed.bytes_freed:
            record_deleted(entry, removed.bytes_freed)
        totals[location.label_key] += removed
    # Vários locais podem partilhar a mesma pasta, que só se indica uma vez
    return _outcome(
        totals,
        admin_categories,
        tuple(dict.fromkeys(failures)),
        tuple(dict.fromkeys(admin_required)),
    )


def _outcome(
    totals: dict[str, _Stats],
    admin_categories: set[str],
    failures: tuple[str, ...],
    admin_required: tuple[str, ...],
) -> Outcome:
    overall = sum(totals.values(), _Stats())
    rows = tuple(
        Row(key, stats.items, stats.bytes_freed, needs_admin=key in admin_categories)
        for key, stats in totals.items()
    )
    return Outcome(overall.items, overall.bytes_freed, failures, admin_required, rows)
