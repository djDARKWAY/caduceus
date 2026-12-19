import os
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import personal_files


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

    monkeypatch.setattr(personal_files, "_safe_path", safe)
    return root


def test_identical_contents_across_names_keep_one_file(personal_root: Path) -> None:
    a = personal_root / "a.txt"
    b = personal_root / "renamed.bin"
    c = personal_root / "c.txt"
    for path in (a, b):
        path.write_bytes(b"identical")
    c.write_bytes(b"different")
    groups = personal_files.find_duplicates([personal_root])
    assert len(groups) == 1
    assert groups[0].paths == (a, b)
    assert groups[0].reclaimable == 9
    outcome = personal_files.delete_duplicates(groups, [personal_root])(lambda _: None)
    assert outcome.items == 1 and outcome.bytes_freed == 9
    assert a.read_bytes() == b"identical" and not b.exists()
    assert c.read_bytes() == b"different"


def test_changes_after_scan_prevent_deletion(personal_root: Path) -> None:
    a, b = (personal_root / name for name in ("a", "b"))
    a.write_bytes(b"same")
    b.write_bytes(b"same")
    groups = personal_files.find_duplicates([personal_root])
    b.write_bytes(b"new!")
    assert personal_files.delete_duplicates(groups, [personal_root])(lambda _: None).items == 0
    assert a.read_bytes() == b"same" and b.read_bytes() == b"new!"


def test_hardlinks_and_project_files_are_excluded(personal_root: Path) -> None:
    a = personal_root / "a"
    a.write_bytes(b"same")
    os.link(a, personal_root / "hardlink")
    (personal_root / "b").write_bytes(b"same")
    project = personal_root / "project"
    project.mkdir()
    (project / "package.json").write_text("{}")
    (project / "c").write_bytes(b"same")
    assert personal_files.find_duplicates([personal_root]) == []


def test_alternate_data_streams_are_preserved(personal_root: Path) -> None:
    a, b = (personal_root / name for name in ("a", "b"))
    a.write_bytes(b"same")
    b.write_bytes(b"same")
    stream = Path(str(b) + ":extra")
    try:
        stream.write_bytes(b"unique")
    except OSError:
        pytest.skip("File system has no alternate data streams")
    assert personal_files.find_duplicates([personal_root]) == []
    assert stream.read_bytes() == b"unique"


def test_empty_folders_are_rechecked_and_the_root_is_kept(personal_root: Path) -> None:
    nested = personal_root / "a" / "b"
    nested.mkdir(parents=True)
    changed = personal_root / "changed"
    changed.mkdir()
    found = personal_files.find_empty_folders([personal_root])
    assert set(found) == {nested, nested.parent, changed}
    (changed / "new.txt").write_text("new")
    outcome = personal_files.delete_empty_folders(found, [personal_root])(lambda _: None)
    assert outcome.items == 2
    assert not nested.parent.exists()
    assert (changed / "new.txt").exists()
    assert personal_root.is_dir()


def test_empty_folder_with_new_data_stream_is_preserved(personal_root: Path) -> None:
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
