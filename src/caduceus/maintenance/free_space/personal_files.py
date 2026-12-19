"""Deteção e remoção conservadora de duplicados exatos e diretórios vazios."""

import ctypes
import hashlib
import msvcrt
import os
import stat
import struct
import winreg
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.free_space.recycle_bin import fixed_drives
from caduceus.maintenance.log import record_deleted

_FOLDERS = {
    "Desktop": "Desktop",
    "Personal": "Documents",
    "My Pictures": "Pictures",
    "My Video": "Videos",
    "My Music": "Music",
    "{374DE290-123F-4565-9164-5394925E467B}": "Downloads",
}
_EXCLUDED = {
    "appdata",
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "node_modules",
    "onedrive",
    "dropbox",
    "google drive",
    "icloud drive",
    "$recycle.bin",
}
_PROJECT_MARKERS = {
    ".git",
    "pyproject.toml",
    "package.json",
    "cargo.toml",
    "pom.xml",
    "go.mod",
    "composer.json",
    "caduceus-start.lock",
}
_UNSAFE_ATTRIBUTES = 0x2 | 0x4 | 0x400 | 0x1000 | 0x4000 | 0x40000 | 0x400000
_CHUNK = 1024 * 1024
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_invalid = ctypes.c_void_p(-1).value
_create = _kernel.CreateFileW
_create.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_create.restype = wintypes.HANDLE
_close = _kernel.CloseHandle
_close.argtypes = [wintypes.HANDLE]
_close.restype = wintypes.BOOL
_final_path = _kernel.GetFinalPathNameByHandleW
_final_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
_final_path.restype = wintypes.DWORD
_file_info = _kernel.GetFileInformationByHandleEx
_file_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_file_info.restype = wintypes.BOOL
_set_info = _kernel.SetFileInformationByHandle
_set_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_set_info.restype = wintypes.BOOL


@dataclass(frozen=True)
class DuplicateGroup:
    paths: tuple[Path, ...]
    size: int
    digest: str

    @property
    def reclaimable(self) -> int:
        return (len(self.paths) - 1) * self.size


def _excluded_name(path: Path) -> bool:
    name = path.name.casefold()
    return name.startswith((".", "$", "onedrive - ")) or name in _EXCLUDED


def _safe_info(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except OSError:
        return None
    if (
        path.is_symlink()
        or path.is_junction()
        or getattr(info, "st_file_attributes", 0) & _UNSAFE_ATTRIBUTES
    ):
        return None
    return info


def _safe_path(path: Path) -> bool:
    return path.is_absolute() and all(
        _safe_info(part) is not None and not _excluded_name(part) for part in (path, *path.parents)
    )


def _within_roots(path: Path, roots: Sequence[Path]) -> bool:
    return any(
        root in path.parents
        and _safe_path(root)
        and not any(
            _project_directory(parent)
            for parent in path.parents
            if parent == root or root in parent.parents
        )
        for root in roots
    )


def personal_folders() -> tuple[Path, ...]:
    roots: list[Path] = []
    drives = {drive.casefold() for drive in fixed_drives()}
    for key, fallback in _FOLDERS.items():
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as registry:
                value = winreg.QueryValueEx(registry, key)[0]
        except FileNotFoundError:
            value = str(Path.home() / fallback)
        except OSError:
            continue
        if not isinstance(value, str):
            continue
        path = Path(os.path.expandvars(value))
        if path.anchor.casefold() in drives and path.is_dir() and _safe_path(path):
            roots.append(path)
    unique = tuple(dict.fromkeys(roots))
    return tuple(path for path in unique if not any(other in path.parents for other in unique))


def _project_directory(path: Path) -> bool:
    try:
        return any(
            entry.name.casefold() in _PROJECT_MARKERS or entry.suffix.casefold() == ".sln"
            for entry in path.iterdir()
        )
    except OSError:
        return True


def _walk_files(roots: Sequence[Path]) -> Iterator[tuple[Path, int]]:
    pending = list(roots)
    while pending:
        root = pending.pop()
        if not _safe_path(root) or _project_directory(root):
            continue
        try:
            children = list(root.iterdir())
        except OSError:
            continue
        for path in children:
            if _excluded_name(path) or (info := _safe_info(path)) is None:
                continue
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0:
                # Ficheiros comprimidos/esparsos têm um tamanho recuperável diferente do lógico.
                if not getattr(info, "st_file_attributes", 0) & (0x1 | 0x200 | 0x800):
                    yield path, info.st_size


def _only_default_stream(handle: int) -> bool:
    buffer = ctypes.create_string_buffer(65536)
    if not _file_info(handle, 7, buffer, len(buffer)):
        return False
    following, name_length, _, _ = struct.unpack_from("<IIqq", buffer.raw)
    return following == 0 and buffer.raw[24 : 24 + name_length] == "::$DATA".encode("utf-16-le")


def _same_path(handle: int, path: Path) -> bool:
    buffer = ctypes.create_unicode_buffer(32768)
    length = _final_path(handle, buffer, len(buffer), 0)
    resolved = buffer.value.removeprefix("\\\\?\\")
    return bool(
        length
        and length < len(buffer)
        and os.path.normcase(resolved) == os.path.normcase(str(path))
    )


@contextmanager
def _locked_file(path: Path, *, delete: bool = False) -> Iterator[BinaryIO]:
    """Bloqueia alterações e remoção enquanto se verifica o conteúdo pelo mesmo handle."""
    if not _safe_path(path):
        raise OSError("Unsafe path")
    handle = _create(
        str(path),
        0x80000000 | (0x10000 if delete else 0),
        0 if delete else 1,
        None,
        3,
        0x00200000 | 0x08000000,
        None,
    )
    if handle in (None, _invalid):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not _same_path(handle, path):
            raise OSError("Path changed")
        if not _only_default_stream(handle):
            raise OSError("Additional or unverified file streams")
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _close(handle)
        raise
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & (_UNSAFE_ATTRIBUTES | 0x1 | 0x200 | 0x800)
        ):
            raise OSError("Unsafe file")
        yield file


def _digest(file: BinaryIO) -> str:
    file.seek(0)
    digest = hashlib.sha256()
    while chunk := file.read(_CHUNK):
        digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(roots: Sequence[Path]) -> list[DuplicateGroup]:
    sizes: dict[int, list[Path]] = {}
    for path, size in _walk_files(roots):
        sizes.setdefault(size, []).append(path)
    found: list[DuplicateGroup] = []
    for size, paths in sizes.items():
        if len(paths) < 2:
            continue
        hashes: dict[str, list[Path]] = {}
        for path in paths:
            try:
                with _locked_file(path) as file:
                    if os.fstat(file.fileno()).st_size == size:
                        hashes.setdefault(_digest(file), []).append(path)
            except OSError:
                continue
        found.extend(
            DuplicateGroup(
                tuple(sorted(set(copies), key=lambda path: str(path).casefold())), size, digest
            )
            for digest, copies in hashes.items()
            if len(set(copies)) > 1
        )
    return sorted(found, key=lambda group: group.reclaimable, reverse=True)


def _same_contents(first: BinaryIO, second: BinaryIO) -> bool:
    first.seek(0)
    second.seek(0)
    while True:
        part = first.read(_CHUNK)
        if part != second.read(_CHUNK):
            return False
        if not part:
            return True


def _delete_copy(keeper: BinaryIO, path: Path, size: int) -> bool:
    with _locked_file(path, delete=True) as copy:
        if os.fstat(copy.fileno()).st_size != size or not _same_contents(keeper, copy):
            return False
        delete = ctypes.c_ubyte(1)
        return bool(
            _set_info(
                msvcrt.get_osfhandle(copy.fileno()), 4, ctypes.byref(delete), ctypes.sizeof(delete)
            )
        )


def delete_duplicates(groups: Sequence[DuplicateGroup], roots: Sequence[Path]) -> Action:
    def run(report: Report) -> Outcome:
        removed = freed = 0
        failures: list[str] = []
        for index, group in enumerate(groups):
            if len(group.paths) < 2:
                continue
            keeper, *copies = group.paths
            report(Step("cleanup.cleaning.step", index, len(groups), {"path": str(keeper)}))
            try:
                if not all(_within_roots(path, roots) for path in group.paths):
                    raise OSError("Outside selected folders")
                with _locked_file(keeper) as source:
                    if (
                        os.fstat(source.fileno()).st_size != group.size
                        or _digest(source) != group.digest
                    ):
                        raise OSError("Keeper changed")
                    for copy in copies:
                        try:
                            if copy != keeper and _delete_copy(source, copy, group.size):
                                removed += 1
                                freed += group.size
                                record_deleted(copy, group.size)
                            else:
                                failures.append(str(copy))
                        except OSError:
                            failures.append(str(copy))
            except OSError:
                failures.extend(map(str, copies))
        return Outcome(removed, freed, tuple(failures))

    return run


def find_empty_folders(roots: Sequence[Path]) -> list[Path]:
    found: list[Path] = []

    def visit(path: Path, depth: int) -> bool:
        if depth > 200 or not _safe_path(path) or _project_directory(path):
            return False
        try:
            children = list(path.iterdir())
        except OSError:
            return False
        empty = True
        for child in children:
            info = _safe_info(child)
            if info is not None and stat.S_ISDIR(info.st_mode) and visit(child, depth + 1):
                found.append(child)
            else:
                empty = False
        return empty and _empty_directory_handle(path, delete=False)

    for root in roots:
        visit(root, 0)
    return found


def _empty_directory_handle(path: Path, *, delete: bool) -> bool:
    if not _safe_path(path):
        return False
    # BACKUP_SEMANTICS abre um diretório; OPEN_REPARSE_POINT impede seguir uma junção.
    handle = _create(
        str(path),
        (0x10000 if delete else 0) | 0x80,
        0 if delete else 1,
        None,
        3,
        0x02000000 | 0x00200000,
        None,
    )
    if handle in (None, _invalid):
        return False
    try:
        basic = ctypes.create_string_buffer(40)
        if not _same_path(handle, path) or not _file_info(handle, 0, basic, len(basic)):
            return False
        attributes = struct.unpack_from("<I", basic.raw, 32)[0]
        if not attributes & 0x10 or attributes & _UNSAFE_ATTRIBUTES:
            return False
        # ERROR_HANDLE_EOF indica que o diretório não tem streams de dados.
        streams = ctypes.create_string_buffer(65536)
        ctypes.set_last_error(0)
        if _file_info(handle, 7, streams, len(streams)) or ctypes.get_last_error() != 38:
            return False
        if not delete:
            return True
        disposition = ctypes.c_ubyte(1)
        # Os diretórios não vazios são recusados pelo Windows.
        return bool(_set_info(handle, 4, ctypes.byref(disposition), ctypes.sizeof(disposition)))
    finally:
        _close(handle)


def delete_empty_folders(folders: Sequence[Path], roots: Sequence[Path]) -> Action:
    def run(report: Report) -> Outcome:
        ordered = sorted(set(folders), key=lambda path: len(path.parts), reverse=True)
        failures: list[str] = []
        removed = 0
        for index, path in enumerate(ordered):
            report(Step("cleanup.cleaning.step", index, len(ordered), {"path": str(path)}))
            try:
                if not _within_roots(path, roots) or not _empty_directory_handle(path, delete=True):
                    raise OSError("Unsafe path")
                removed += 1
                record_deleted(path, 0)
            except OSError:
                failures.append(str(path))
        return Outcome(removed, 0, tuple(failures))

    return run
