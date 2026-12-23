"""
Duplicados e pastas vazias

Deteção e remoção conservadora. Os duplicados procuram-se só nas pastas pessoais, e só entre
ficheiros do utilizador com o mesmo nome e o mesmo conteúdo. As pastas vazias procuram-se nas
pastas pessoais, nos discos fixos, no AppData e no resto do perfil; de cada árvore de pastas
vazias mostra-se só a de cima. No AppData e no resto do perfil só contam as que estão vazias há
algum tempo.
"""

import ctypes
import hashlib
import msvcrt
import os
import re
import stat
import struct
import time
import winreg
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from caduceus.config import APP_DATA_EMPTY_MIN_AGE_DAYS
from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.cancellation import checkpoint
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
# Dados de aplicações, dependências e pastas sincronizadas: nunca se procura dentro delas
_EXCLUDED_ANYWHERE = {
    "appdata",
    "node_modules",
    "onedrive",
    "dropbox",
    "google drive",
    "icloud drive",
    "$recycle.bin",
}
# Nos duplicados também não se entra nas pastas do Windows e dos programas
_EXCLUDED = _EXCLUDED_ANYWHERE | {"windows", "program files", "program files (x86)", "programdata"}
# Na raiz dos discos, o que é do Windows. «Users» tem os perfis: os do utilizador atual entram
# pelas pastas pessoais, e os dos outros não se tocam
_SYSTEM_ROOT_FOLDERS = {
    "windows",
    "windows.old",
    "users",
    "recovery",
    "system volume information",
    "perflogs",
    "documents and settings",
    "config.msi",
    "msocache",
}
# Dentro de Program Files e ProgramData, o que o Windows e os seus instaladores gerem
_WINDOWS_OWNED = {
    "common files",
    "ficheiros comuns",
    "package cache",
    "packages",
    "reference assemblies",
    "modifiablewindowsapps",
    "internet explorer",
    "usoprivate",
    "usoshared",
    "regid.1991-06.com.microsoft",
    "msbuild",
    "dotnet",
    "installshield installation information",
    "uninstall information",
    "ssh",
}
_PROGRAM_FOLDER_VARIABLES = ("ProgramFiles", "ProgramFiles(x86)", "ProgramData")
# No primeiro nível do AppData, o que o Windows e os instaladores contam encontrar, mesmo vazio
APP_DATA_KEPT = frozenset(
    {
        "comms",
        "connecteddevicesplatform",
        "microsoft",
        "packages",
        "peerdistrepub",
        "placeholdertilelogofolder",
        "programs",
        "publishers",
        "temp",
        "virtualstore",
    }
)
# As pastas que o Windows cria no perfil e conta encontrar. Nas pessoais procura-se à parte
_PROFILE_KEPT = frozenset(
    {
        "3d objects",
        "contacts",
        "crossdevice",
        "desktop",
        "documents",
        "downloads",
        "favorites",
        "links",
        "music",
        "onedrive",
        "pictures",
        "saved games",
        "searches",
        "videos",
    }
)
_SECONDS_PER_DAY = 86400
# Só conteúdo do utilizador. Os ficheiros de dados e de configuração das aplicações (presets, dados
# de jogos, código) repetem-se de propósito, e apagar uma «cópia» estraga a aplicação
_USER_FILE_TYPES = frozenset(
    ".7z .aac .aiff .arw .avi .bmp .cr2 .dng .doc .docx .epub .flac .gif .gz .heic .iso .jpeg .jpg "
    ".m4a .m4v .mkv .mov .mp3 .mp4 .msi .nef .odp .ods .odt .ogg .pdf .png .ppt .pptx .psd .rar "
    ".raw .rtf .tar .tif .tiff .wav .webm .webp .wma .wmv .xls .xlsx .zip".split()
)
# O que o Windows e os navegadores juntam ao nome de uma cópia: « (1)», « - Copy», « - Cópia (2)»
_COPY_MARKS = re.compile(r"(?: - (?:copy|cópia|copia)(?: \(\d+\))?| \(\d+\))+$", re.IGNORECASE)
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
_HIDDEN_OR_SYSTEM = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
_UNSAFE_ATTRIBUTES = _HIDDEN_OR_SYSTEM | 0x400 | 0x1000 | 0x4000 | 0x40000 | 0x400000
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


def _excluded_name(path: Path, excluded: set[str] = _EXCLUDED, dot_names: bool = False) -> bool:
    name = path.name.casefold()
    prefixes = ("$", "onedrive - ") if dot_names else (".", "$", "onedrive - ")
    return name.startswith(prefixes) or name in excluded


def _safe_info(path: Path, *, allow_hidden: bool = False) -> os.stat_result | None:
    try:
        info = path.lstat()
    except OSError:
        return None
    # O Windows pode marcar a raiz da unidade como oculta e de sistema. Esses atributos
    # não tornam as pastas pessoais que estão na unidade inseguras.
    unsafe_attributes = _UNSAFE_ATTRIBUTES
    if allow_hidden or path == Path(path.anchor):
        unsafe_attributes &= ~_HIDDEN_OR_SYSTEM
    if (
        path.is_symlink()
        or path.is_junction()
        or getattr(info, "st_file_attributes", 0) & unsafe_attributes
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
        if (
            path != Path(path.anchor)
            and path.anchor.casefold() in drives
            and path.is_dir()
            and _safe_path(path)
        ):
            roots.append(path)
    unique = tuple(dict.fromkeys(roots))
    return tuple(path for path in unique if not any(other in path.parents for other in unique))


def _is_project_marker(name: str) -> bool:
    folded = name.casefold()
    return folded in _PROJECT_MARKERS or folded.endswith(".sln")


def _project_directory(path: Path) -> bool:
    try:
        return any(_is_project_marker(entry.name) for entry in path.iterdir())
    except OSError:
        return True


def _walk_files(roots: Sequence[Path]) -> Iterator[tuple[Path, int]]:
    pending = list(roots)
    while pending:
        checkpoint()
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
        checkpoint()
        digest.update(chunk)
    return digest.hexdigest()


def _original_name(path: Path) -> str:
    """O nome sem marcas de cópia: «foto.jpg», «foto (1).jpg» e «foto - Cópia.jpg» são o mesmo."""
    return (_COPY_MARKS.sub("", path.stem) + path.suffix).casefold()


def _keeper_order(path: Path) -> tuple[bool, str]:
    """Fica o ficheiro sem marca de cópia e, entre iguais, o primeiro por ordem alfabética."""
    return _COPY_MARKS.search(path.stem) is not None, str(path).casefold()


def find_duplicates(roots: Sequence[Path]) -> list[DuplicateGroup]:
    candidates: dict[tuple[int, str], list[Path]] = {}
    for path, size in _walk_files(roots):
        if path.suffix.casefold() in _USER_FILE_TYPES:
            candidates.setdefault((size, _original_name(path)), []).append(path)
    found: list[DuplicateGroup] = []
    for (size, _name), paths in candidates.items():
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
            DuplicateGroup(tuple(sorted(set(copies), key=_keeper_order)), size, digest)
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


def _program_folders() -> frozenset[Path]:
    values = (os.environ.get(name) for name in _PROGRAM_FOLDER_VARIABLES)
    return frozenset(Path(value) for value in values if value)


def _app_data() -> Path | None:
    profile = os.environ.get("USERPROFILE")
    return Path(profile) / "AppData" if profile else None


def _protected(path: Path, programs: frozenset[Path], dot_names: bool = False) -> bool:
    """Se a procura de pastas vazias não pode entrar em `path`. `dot_names` deixa entrar nas
    pastas começadas por ponto, que nas pastas das aplicações são dados como os outros."""
    name = path.name.casefold()
    if _excluded_name(path, _EXCLUDED_ANYWHERE, dot_names):
        return True
    if path.parent == Path(path.anchor):
        return name in _SYSTEM_ROOT_FOLDERS
    return path.parent in programs and (
        name in _WINDOWS_OWNED or name.startswith(("windows", "microsoft"))
    )


def _safe_folder(path: Path, root: Path) -> bool:
    """Se `path` está dentro de `root` (ou é `root`) e nada no caminho o impede de ser lido ou
    apagado. O ProgramData e o AppData vêm ocultos do Windows, e isso não os torna inseguros."""
    if path != root and root not in path.parents:
        return False
    programs = _program_folders()
    parts = (path, *path.parents)
    dot_names = root in app_data_roots()
    if any(root in part.parents and _protected(part, programs, dot_names) for part in parts):
        return False
    hidden_by_windows = programs | {_app_data()}
    return all(
        _safe_info(part, allow_hidden=part in hidden_by_windows) is not None for part in parts
    )


def _listing(path: Path) -> list[os.DirEntry[str]] | None:
    try:
        with os.scandir(path) as listing:
            return list(listing)
    except OSError:
        return None


def _searchable(
    entry: os.DirEntry[str], programs: frozenset[Path], dot_names: bool = False
) -> bool:
    """Se a entrada é uma pasta onde a procura pode entrar. Usa o que a listagem já trouxe, sem
    mais chamadas ao sistema."""
    try:
        if not entry.is_dir(follow_symlinks=False) or entry.is_junction():
            return False
        attributes = entry.stat(follow_symlinks=False).st_file_attributes
    except OSError:
        return False
    path = Path(entry.path)  # só para as pastas: há muito mais ficheiros do que pastas
    unsafe = _UNSAFE_ATTRIBUTES
    if path in programs:
        unsafe &= ~_HIDDEN_OR_SYSTEM
    return not attributes & unsafe and not _protected(path, programs, dot_names)


def empty_folder_roots() -> tuple[Path, ...]:
    """Os discos fixos e as pastas pessoais (que ficam dentro de «Users», onde não se entra pela
    raiz do disco)."""
    return (*(Path(drive) for drive in fixed_drives()), *personal_folders())


def find_empty_folders(roots: Sequence[Path]) -> list[Path]:
    """A pasta de cima de cada árvore de pastas vazias. As raízes e as pastas dos programas nunca
    se apagam. Dentro de Program Files e ProgramData, uma pasta com ficheiros é uma aplicação: o
    que está vazio lá dentro faz parte dela e fica de fora."""
    found: dict[Path, None] = {}
    programs = _program_folders()

    def visit(path: Path, depth: int, offer: bool) -> bool:
        checkpoint()
        entries = _listing(path) if depth <= 200 else None
        if entries is None:
            return False
        # A raiz do disco não conta como projeto, para um ficheiro solto não esconder o disco todo
        if path != Path(path.anchor) and any(_is_project_marker(e.name) for e in entries):
            return False
        folders = [Path(e.path) for e in entries if _searchable(e, programs)]
        # Ficheiros, atalhos e pastas onde não se entra: com eles, a pasta não está vazia
        others = len(entries) - len(folders)
        if others and not programs.isdisjoint(path.parents):
            offer = False  # é uma aplicação
        empty = [child for child in folders if visit(child, depth + 1, offer)]
        # A raiz nunca se apaga: mesmo que só tenha pastas vazias, oferecem-se as de dentro
        if depth and not others and len(empty) == len(folders):
            if _empty_directory_handle(path, delete=False):
                return True
        if offer:
            found.update(dict.fromkeys(child for child in empty if child not in programs))
        return False

    for root in roots:
        if _safe_folder(root, root):
            visit(root, 0, True)
    return list(found)


def app_data_roots() -> tuple[Path, ...]:
    """Onde as aplicações guardam os seus dados: as três pastas do AppData e o perfil."""
    app_data = _app_data()
    if app_data is None:
        return ()
    return (*(app_data / name for name in ("Local", "LocalLow", "Roaming")), app_data.parent)


def _untouched_since(folders: Sequence[Path], cutoff: float) -> bool:
    try:
        return all(folder.lstat().st_mtime <= cutoff for folder in folders)
    except OSError:
        return False


def _holds_program_or_project(entries: Sequence[os.DirEntry[str]]) -> bool:
    """Se as vazias lá dentro fazem parte de um programa, de um projeto ou de um repositório."""
    names = {entry.name.casefold() for entry in entries}
    return (
        any(_is_project_marker(name) or name.endswith((".exe", ".dll")) for name in names)
        or {"head", "objects"} <= names  # um repositório git sem árvore de trabalho
    )


def find_empty_app_data_folders(roots: Sequence[Path]) -> list[Path]:
    """A pasta de cima de cada árvore de pastas vazias das aplicações, a qualquer profundidade, sem
    alterações há `APP_DATA_EMPTY_MIN_AGE_DAYS` dias."""
    cutoff = time.time() - APP_DATA_EMPTY_MIN_AGE_DAYS * _SECONDS_PER_DAY
    programs = _program_folders()
    app_data = _app_data()
    profile = app_data.parent if app_data else None
    found: list[Path] = []

    def offer(trees: Sequence[list[Path]]) -> None:
        found.extend(tree[-1] for tree in trees if _untouched_since(tree, cutoff))

    def empty_tree(folder: Path) -> list[Path] | None:
        """A pasta e as de dentro, se está toda vazia; senão oferece as vazias que lá encontra."""
        checkpoint()
        entries = _listing(folder) if len(folder.parts) <= 200 else None
        if entries is None or _holds_program_or_project(entries):
            return None
        inside = (
            empty_tree(Path(entry.path))
            for entry in entries
            if _searchable(entry, programs, dot_names=True)
        )
        trees = [tree for tree in inside if tree is not None]
        if len(trees) == len(entries) and _empty_directory_handle(folder, delete=False):
            return [*(path for tree in trees for path in tree), folder]
        offer(trees)
        return None

    for root in roots:
        for entry in _listing(root) or ():
            name = entry.name.casefold()
            if name in APP_DATA_KEPT or (root == profile and name in _PROFILE_KEPT):
                continue
            if _searchable(entry, programs, dot_names=True):
                tree = empty_tree(Path(entry.path))
                if tree is not None:
                    offer([tree])
    return found


def _empty_directory_handle(path: Path, *, delete: bool) -> bool:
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


def _empty_tree(folder: Path, root: Path, depth: int = 0) -> list[Path] | None:
    """A pasta e as que tem dentro, das de baixo para a de cima, ou None se já não está vazia ou
    deixou de ser segura."""
    if depth > 200 or not _safe_folder(folder, root):
        return None
    if not _empty_directory_handle(folder, delete=False):
        return None
    entries = _listing(folder)
    if entries is None:
        return None
    ordered: list[Path] = []
    for entry in entries:
        inside = _empty_tree(Path(entry.path), root, depth + 1)
        if inside is None:
            return None
        ordered += inside
    return [*ordered, folder]


def _allowed_root(folder: Path, roots: Sequence[Path]) -> Path | None:
    """A raiz de onde a pasta veio, se continua a poder apagar-se: nem a própria raiz, nem a pasta
    de um programa, nem algo dentro de um projeto."""
    programs = _program_folders()
    app_data = app_data_roots()
    for root in roots:
        if root not in folder.parents or folder in programs or not _safe_folder(folder, root):
            continue
        inside = [p for p in folder.parents if p == root or root in p.parents]
        # Um ficheiro solto na raiz de um disco ou das pastas das aplicações não as torna um projeto
        if any(p != Path(p.anchor) and p not in app_data and _project_directory(p) for p in inside):
            return None
        return root
    return None


def delete_empty_folders(folders: Sequence[Path], roots: Sequence[Path]) -> Action:
    """Apaga cada árvore de pastas vazias, se continuar vazia por inteiro."""

    def run(report: Report) -> Outcome:
        ordered = sorted(set(folders), key=lambda path: len(path.parts), reverse=True)
        failures: list[str] = []
        removed = 0
        for index, path in enumerate(ordered):
            report(Step("cleanup.cleaning.step", index, len(ordered), {"path": str(path)}))
            if not os.path.lexists(path):
                continue  # outra limpeza do mesmo lote já a apagou, por exemplo a dos restos
            root = _allowed_root(path, roots)
            tree = None if root is None else _empty_tree(path, root)
            if tree is None:
                failures.append(str(path))
                continue
            for folder in tree:
                # O Windows recusa apagar uma pasta que entretanto deixou de estar vazia
                if not _empty_directory_handle(folder, delete=True):
                    failures.append(str(path))
                    break
                removed += 1
                record_deleted(folder, 0)
        return Outcome(removed, 0, tuple(failures))

    return run
