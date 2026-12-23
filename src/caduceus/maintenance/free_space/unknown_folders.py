"""
Pastas sem programa instalado

No primeiro nível de %LOCALAPPDATA%, %APPDATA% e LocalLow, as pastas que nada no PC reconhece
(programas registados e aplicações da Store, executáveis instalados, serviços, processos, atalhos e
o PATH) e sem alterações há `UNKNOWN_FOLDER_MIN_AGE_DAYS` dias. Isso não prova que sejam restos:
podem guardar jogos gravados, bases de dados ou programas que não se registam. Por isso não vêm
marcadas, dizem o que têm dentro e vão para a reciclagem.
"""

import os
import re
import stat
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from caduceus.config import SETTINGS_FOLDER, UNKNOWN_FOLDER_MIN_AGE_DAYS
from caduceus.maintenance.actions import Action, Outcome, Report, Step
from caduceus.maintenance.cancellation import checkpoint
from caduceus.maintenance.free_space import leftover_folders as leftovers
from caduceus.maintenance.free_space.cleaner import is_in_use, subfolders
from caduceus.maintenance.free_space.personal_files import APP_DATA_KEPT
from caduceus.maintenance.free_space.recycle_bin import move_to_recycle_bin
from caduceus.maintenance.log import record_deleted
from caduceus.maintenance.performance.executable_info import maker_and_product
from caduceus.maintenance.powershell import json_records, run_powershell

_ROOTS = (r"%LOCALAPPDATA%", r"%APPDATA%", r"%USERPROFILE%\AppData\LocalLow")
# O princípio de um identificador como «com.empresa.produto»
_DOMAIN_PREFIXES = frozenset({"app", "com", "io", "net", "org"})
# Do Windows e dos instaladores, mesmo sem programa com esse nome
_SYSTEM_FOLDERS = APP_DATA_KEPT | {
    "crashdumps",
    "d3dscache",
    "downloaded installations",
    "elevateddiagnostics",
    "package cache",
    SETTINGS_FOLDER.casefold(),
}
# Palavras que aparecem em muitos nomes e por isso não identificam um programa
_GENERIC_WORDS = frozenset(
    """app apps cache client com data desktop game games inc launcher live local manager microsoft
    net online org project server service setup software studio studios team tool tools updater
    user windows""".split()
)
_SHORTCUTS_SCRIPT = (
    "$shell = New-Object -ComObject WScript.Shell; "
    "$folders = 'StartMenu', 'CommonStartMenu', 'Desktop', 'CommonDesktopDirectory' | "
    "ForEach-Object { [Environment]::GetFolderPath($_) } | Where-Object { Test-Path $_ }; "
    "ConvertTo-Json -Compress -InputObject @(Get-ChildItem -LiteralPath $folders -Recurse "
    "-Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object { [pscustomobject]@{ "
    "Name = $_.BaseName; Target = $shell.CreateShortcut($_.FullName).TargetPath } })"
)
_PROGRAM_DEPTH = 2
_SAVE_FOLDERS = {"save", "savedata", "savegames", "saves"}
_HOLDS_BY_SUFFIX = {
    ".sav": "saves",
    ".save": "saves",
    ".db": "database",
    ".sqlite": "database",
    ".sqlite3": "database",
    ".exe": "programs",
}
_HOLDS = ("saves", "database", "programs")  # do que mais custa perder para o que menos custa
_SECONDS_PER_DAY = 86400


@dataclass(frozen=True)
class UnknownFolder:
    path: Path
    size: int
    last_used: date
    holds: str | None  # o mais valioso que tem dentro, de `_HOLDS`


@dataclass(frozen=True)
class _Evidence:
    words: frozenset[str]  # os nomes inteiros e as suas palavras, normalizados
    names: tuple[str, ...]  # os nomes inteiros normalizados, para os nomes longos
    paths: tuple[str, ...]  # executáveis e pastas que existem, em minúsculas


def _normal(text: str) -> str:
    return re.sub(r"[\W_]", "", text.casefold())


def _below(folder: str, depth: int) -> Iterator[os.DirEntry[str]]:
    checkpoint()
    try:
        with os.scandir(folder) as listing:
            entries = list(listing)
    except OSError:
        return
    for entry in entries:
        yield entry
        if depth and entry.is_dir(follow_symlinks=False) and not entry.is_junction():
            yield from _below(entry.path, depth - 1)


def _path_evidence() -> Iterator[tuple[str, str]]:
    """As pastas do PATH que não são do Windows e os comandos que têm, com o caminho de cada."""
    windows = os.path.expandvars("%WINDIR%").casefold()
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isabs(folder) or folder.casefold().startswith(windows):
            continue
        for entry in _below(folder, 0):
            stem, suffix = os.path.splitext(entry.name)
            if suffix.casefold() in (".exe", ".cmd"):
                yield stem, folder
                yield folder, folder


def _evidence() -> _Evidence | None:
    """O que há instalado neste PC, ou None se o Windows não deixou verificar."""
    installed = leftovers.installed_software()
    shortcuts = json_records(run_powershell(_SHORTCUTS_SCRIPT))
    if installed is None or shortcuts is None:
        return None
    texts = list(installed.names)
    paths = list(installed.executables)
    for shortcut in shortcuts:
        target = str(shortcut.get("Target") or "")
        if not target or os.path.exists(target):  # um atalho partido não prova nada
            texts.append(str(shortcut.get("Name") or ""))
            paths.append(target.casefold())
    for text, folder in _path_evidence():
        texts.append(text)
        paths.append(folder.casefold())

    program_folders = (
        r"%ProgramFiles%",
        r"%ProgramFiles(x86)%",
        r"%LOCALAPPDATA%\Programs",
        r"%ProgramFiles(x86)%\Steam\steamapps\common",
    )
    roots = {os.path.expandvars(folder).casefold() for folder in program_folders}
    executables = {path for path in paths if path.endswith(".exe")}
    for root in roots | {path for path in paths if os.path.isdir(path)}:
        for entry in _below(root, _PROGRAM_DEPTH):
            if entry.is_dir(follow_symlinks=False):
                texts.append(entry.name)
            elif entry.name.casefold().endswith(".exe"):
                executables.add(entry.path.casefold())
            elif entry.name == "app.info":  # o Unity dá aqui o nome da pasta que usa no AppData
                texts += _lines(entry.path)

    windows = os.path.expandvars("%WINDIR%").casefold()
    for executable in executables:
        if executable.startswith(windows):
            continue
        checkpoint()
        maker, product = maker_and_product(executable)
        if not maker.casefold().startswith("microsoft"):  # os componentes dela não provam nada
            texts += (maker, product)
        texts.append(Path(executable).stem)

    words = {_normal(word) for text in texts for word in _words(text)}
    names = tuple(dict.fromkeys(filter(None, map(_normal, texts))))
    return _Evidence(frozenset(words | set(names)), names, tuple(filter(None, paths)))


def _lines(path: str) -> list[str]:
    try:
        return Path(path).read_text("utf-8", errors="ignore").splitlines()
    except OSError:
        return []


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)


def _is_recognised(folder: Path, evidence: _Evidence) -> bool:
    prefix = str(folder).casefold() + os.sep
    if any(f"{path}{os.sep}".startswith(prefix) for path in evidence.paths):
        return True
    name = _normal(folder.name)
    if len(name) >= 2 and name in evidence.words:
        return True
    if len(name) >= 6 and any(name in other for other in evidence.names):
        return True
    # Em «Editor Produto» só o editor identifica: «Hogwarts Legacy» não é de quem tem «legacy»
    # no nome. Num «com.empresa.produto», identificam a empresa e o produto
    parts = [_normal(part) for part in re.split(r"[._ -]+", folder.name) if part]
    if len(parts) < 2:
        return False
    identifying = parts[1:] if parts[0] in _DOMAIN_PREFIXES and "." in folder.name else parts[:1]
    return any(
        len(part) >= 4 and part not in _GENERIC_WORDS and part in evidence.words
        for part in identifying
    )


def _contents(folder: Path) -> tuple[int, float, str | None] | None:
    """O tamanho, a última alteração a um ficheiro e o que há dentro que custa perder. None se tem
    um ambiente Python: é uma ferramenta instalada (pelo uv ou pelo pipx) que não se regista."""
    size, newest = 0, 0.0
    holds: set[str] = set()
    pending = [str(folder)]
    while pending:
        for entry in _below(pending.pop(), 0):
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if entry.is_symlink() or entry.is_junction():
                continue
            name = entry.name.casefold()
            if stat.S_ISDIR(info.st_mode):
                pending.append(entry.path)
                if name in _SAVE_FOLDERS:
                    holds.add("saves")
                continue
            if name == "pyvenv.cfg":
                return None
            size += info.st_size
            newest = max(newest, info.st_mtime)
            if kind := _HOLDS_BY_SUFFIX.get(os.path.splitext(name)[1]):
                holds.add(kind)
    return size, newest, next((kind for kind in _HOLDS if kind in holds), None)


def find_unknown_folders() -> list[UnknownFolder]:
    """As pastas que nada reconhece, da que mais ocupa para a que menos ocupa. As vazias ficam de
    fora (têm a sua limpeza), e também as dos fabricantes conhecidos (têm a lista dos restos)."""
    evidence = _evidence()
    if evidence is None:
        return []
    cutoff = time.time() - UNKNOWN_FOLDER_MIN_AGE_DAYS * _SECONDS_PER_DAY
    found: list[UnknownFolder] = []
    for root in _ROOTS:
        for folder in subfolders(Path(os.path.expandvars(root))):
            if (
                folder.name.casefold() in _SYSTEM_FOLDERS
                or leftovers.is_known_folder(folder.name)
                or _is_recognised(folder, evidence)
            ):
                continue
            if (contents := _contents(folder)) is None:
                continue
            size, newest, holds = contents
            if newest and newest <= cutoff:
                found.append(UnknownFolder(folder, size, date.fromtimestamp(newest), holds))
    return sorted(found, key=lambda folder: -folder.size)


def recycle_unknown_folders(folders: Sequence[UnknownFolder]) -> Action:
    def run(report: Report) -> Outcome:
        still_unknown = {folder.path for folder in find_unknown_folders()}
        moved = 0
        failures: list[str] = []
        for index, folder in enumerate(folders):
            report(Step("cleanup.cleaning.step", index, len(folders), {"path": str(folder.path)}))
            if (
                folder.path not in still_unknown
                or is_in_use(folder.path)
                or not move_to_recycle_bin(folder.path)
            ):
                failures.append(str(folder.path))
                continue
            moved += 1
            record_deleted(folder.path, folder.size)
        # O espaço só se liberta quando a reciclagem for esvaziada
        return Outcome(moved, 0, tuple(failures))

    return run
