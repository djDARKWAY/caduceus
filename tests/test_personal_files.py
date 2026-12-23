import ctypes
import os
import stat
import time
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import personal_files


def test_hidden_drive_root_keeps_personal_dirs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drive = Path("C:/")
    desktop = drive / "Users" / "Example" / "Desktop"
    hidden = desktop / "Hidden"

    def lstat(path: Path) -> os.stat_result:
        attributes = stat.FILE_ATTRIBUTE_DIRECTORY
        if path in (drive, hidden):
            attributes |= stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
        return os.stat_result(
            (stat.S_IFDIR, 0, 0, 1, 0, 0, 0, 0, 0, 0),
            {"st_file_attributes": attributes},
        )

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(Path, "is_symlink", lambda _: False)
    monkeypatch.setattr(Path, "is_junction", lambda _: False)

    assert personal_files._safe_path(desktop)
    assert not personal_files._safe_path(hidden)


@pytest.fixture
def personal_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # pytest's Windows temp folder can be in AppData, which real scans exclude.
    root = tmp_path / "Documents"
    root.mkdir()

    def safe(path: Path) -> bool:
        return (path == root or root in path.parents) and all(
            personal_files._safe_info(part) is not None and not personal_files._excluded_name(part)
            for part in (path, *path.parents)
            if part == root or root in part.parents
        )

    safe_info = personal_files._safe_info

    def info(path: Path, *, allow_hidden: bool = False) -> os.stat_result | None:
        # As pastas acima da raiz de teste (o AppData vem oculto) não são o que se testa
        return safe_info(path, allow_hidden=allow_hidden or path in root.parents)

    monkeypatch.setattr(personal_files, "_safe_path", safe)
    monkeypatch.setattr(personal_files, "_safe_info", info)
    monkeypatch.setattr(personal_files, "_program_folders", lambda: frozenset())
    return root


def test_copy_with_same_name_keeps_original(personal_root: Path) -> None:
    other = personal_root / "album"
    other.mkdir()
    original = personal_root / "photo.jpg"
    copies = [personal_root / "photo (1).jpg", personal_root / "photo - Cópia.jpg"]
    copies.append(other / "photo.jpg")
    for path in (original, *copies):
        path.write_bytes(b"identical")
    different = personal_root / "photo (2).jpg"
    different.write_bytes(b"different")

    groups = personal_files.find_duplicates([personal_root])

    assert len(groups) == 1
    assert set(groups[0].paths) == {original, *copies}
    assert groups[0].paths[0] not in copies[:2]
    outcome = personal_files.delete_duplicates(groups, [personal_root])(lambda _: None)
    assert outcome.items == 3 and outcome.bytes_freed == 27
    assert groups[0].paths[0].read_bytes() == b"identical"
    assert different.read_bytes() == b"different"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("holiday.jpg", "wedding.jpg"),  # mesmo conteúdo, nomes diferentes
        ("Patcher.fst", "new/Patcher.fst"),  # dados de uma aplicação
        ("Accessory.bin", "new/Accessory.bin"),
    ],
)
def test_shared_bytes_are_not_duplicates(personal_root: Path, first: str, second: str) -> None:
    for name in (first, second):
        path = personal_root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"identical")

    assert personal_files.find_duplicates([personal_root]) == []


def test_changes_after_scan_prevent_deletion(personal_root: Path) -> None:
    a, b = (personal_root / name for name in ("a.jpg", "a (1).jpg"))
    a.write_bytes(b"same")
    b.write_bytes(b"same")
    groups = personal_files.find_duplicates([personal_root])
    b.write_bytes(b"new!")
    assert personal_files.delete_duplicates(groups, [personal_root])(lambda _: None).items == 0
    assert a.read_bytes() == b"same" and b.read_bytes() == b"new!"


def test_hardlinks_and_project_files_are_excluded(personal_root: Path) -> None:
    a = personal_root / "a.jpg"
    a.write_bytes(b"same")
    os.link(a, personal_root / "a (1).jpg")
    (personal_root / "a (2).jpg").write_bytes(b"same")
    project = personal_root / "project"
    project.mkdir()
    (project / "package.json").write_text("{}")
    (project / "a.jpg").write_bytes(b"same")
    assert personal_files.find_duplicates([personal_root]) == []


def test_alternate_data_streams_are_preserved(personal_root: Path) -> None:
    a, b = (personal_root / name for name in ("a.jpg", "a (1).jpg"))
    a.write_bytes(b"same")
    b.write_bytes(b"same")
    stream = Path(str(b) + ":extra")
    try:
        stream.write_bytes(b"unique")
    except OSError:
        pytest.skip("File system has no alternate data streams")
    assert personal_files.find_duplicates([personal_root]) == []
    assert stream.read_bytes() == b"unique"


def test_only_top_of_empty_chain_is_listed(personal_root: Path) -> None:
    chain = personal_root / "a" / "b" / "c"
    chain.mkdir(parents=True)
    changed = personal_root / "changed" / "inside"
    changed.mkdir(parents=True)

    found = personal_files.find_empty_folders([personal_root])

    assert set(found) == {personal_root / "a", changed.parent}
    (changed / "new.txt").write_text("new")
    outcome = personal_files.delete_empty_folders(found, [personal_root])(lambda _: None)
    assert outcome.items == 3 and outcome.failures == (str(changed.parent),)
    assert not (personal_root / "a").exists()
    assert (changed / "new.txt").exists()
    assert personal_root.is_dir()


def test_program_empty_folders_are_kept(
    personal_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    programs = personal_root / "Program Files"
    (programs / "App" / "plugins").mkdir(parents=True)
    (programs / "App" / "app.exe").write_bytes(b"x")
    (programs / "Vendor" / "Removed").mkdir(parents=True)
    (programs / "Vendor" / "Other").mkdir()
    (programs / "Vendor" / "Other" / "data.bin").write_bytes(b"x")
    (programs / "Gone" / "Product").mkdir(parents=True)
    (programs / "Microsoft" / "Empty").mkdir(parents=True)
    monkeypatch.setattr(personal_files, "_program_folders", lambda: frozenset({programs}))

    found = personal_files.find_empty_folders([personal_root])

    assert set(found) == {programs / "Vendor" / "Removed", programs / "Gone"}


def test_already_removed_folder_is_not_failure(personal_root: Path) -> None:
    folder = personal_root / "folder"
    folder.mkdir()
    found = personal_files.find_empty_folders([personal_root])
    folder.rmdir()

    outcome = personal_files.delete_empty_folders(found, [personal_root])(lambda _: None)

    assert outcome.items == 0 and not outcome.failures


def test_new_data_stream_keeps_folder(personal_root: Path) -> None:
    folder = personal_root / "folder"
    folder.mkdir()
    found = personal_files.find_empty_folders([personal_root])
    assert found == [folder]
    stream = Path(str(folder) + ":extra")
    try:
        stream.write_bytes(b"unique")
    except OSError:
        pytest.skip("File system has no alternate data streams")
    assert personal_files.delete_empty_folders(found, [personal_root])(lambda _: None).items == 0
    assert stream.read_bytes() == b"unique"


def make_old(*folders: Path) -> None:
    old = time.time() - 90 * 86400
    for folder in folders:
        os.utime(folder, (old, old))


def test_old_empty_app_folders_are_removed(
    personal_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USERPROFILE", str(personal_root))
    app_data = personal_root / "AppData"
    local = app_data / "Local"
    gone = local / "Gone" / "cache"
    used = local / "App"
    nested = used / "data" / "old"
    tool_data = personal_root / ".tool" / "sessions"
    program = local / "Program"
    project = local / "Project"
    repository = local / "Repository"
    kept = local / "Temp"  # o Windows conta encontrá-la
    loose = personal_root / "ansel"
    windows_folders = [personal_root / name for name in ("Saved Games", "Favorites", "OneDrive")]
    in_documents = personal_root / "Documents" / "empty"  # procura-se como pasta pessoal
    recent = local / "JustCreated"
    for folder in (gone, nested, tool_data, program / "plugins", project / "empty", kept, loose):
        folder.mkdir(parents=True)
    for folder in (*windows_folders, in_documents):
        folder.mkdir(parents=True)
    (repository / "objects").mkdir(parents=True)
    (repository / "refs").mkdir()
    (used / "app.dat").write_bytes(b"x")
    (program / "program.exe").write_bytes(b"x")
    (project / "package.json").write_bytes(b"{}")
    (repository / "HEAD").write_bytes(b"ref")
    make_old(gone, gone.parent, nested, nested.parent, used, tool_data, tool_data.parent)
    make_old(program / "plugins", project / "empty", repository / "refs", kept, loose)
    make_old(*windows_folders, in_documents, in_documents.parent)
    recent.mkdir()
    # Como o AppData a sério, que vem oculto
    assert ctypes.windll.kernel32.SetFileAttributesW(str(app_data), stat.FILE_ATTRIBUTE_HIDDEN)
    roots = personal_files.app_data_roots()

    found = personal_files.find_empty_app_data_folders(roots)

    assert set(found) == {local / "Gone", used / "data", personal_root / ".tool", loose}
    outcome = personal_files.delete_empty_folders(found, roots)(lambda _: None)
    assert outcome.items == 7 and not outcome.failures
    assert not any(folder.exists() for folder in found)
    assert all(
        folder.is_dir()
        for folder in (program / "plugins", project / "empty", repository / "refs", kept)
    )
    assert all(folder.is_dir() for folder in (*windows_folders, in_documents))
    assert recent.is_dir() and used.is_dir()
