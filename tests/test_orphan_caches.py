import os
import time
import winreg
from pathlib import Path

import pytest

from caduceus.maintenance.free_space import cleaner
from caduceus.maintenance.free_space import orphan_caches as orphan


def test_orphan_evidence_is_rechecked_before_only_known_caches_are_deleted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(cleaner, "running_process_names", lambda: set())
    monkeypatch.setattr(orphan, "fixed_drives", lambda: [tmp_path.anchor])
    evidence = orphan.Evidence(
        "EA App",
        str(tmp_path / "removed-install"),
        winreg.HKEY_CURRENT_USER,
        orphan._UNINSTALL + "\\test",
    )
    monkeypatch.setattr(orphan, "_evidence", lambda: [evidence])
    monkeypatch.setattr(orphan, "_registered_families", lambda _: set())

    def missing(*_args: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "OpenKey", missing)
    cache = tmp_path / "EADesktop" / "cache" / "asset.bin"
    personal = tmp_path / "EADesktop" / "settings.json"
    cache.parent.mkdir(parents=True)
    for path in (cache, personal):
        path.write_bytes(b"keep")
        old = time.time() - 172800
        os.utime(path, (old, old))
    candidates = orphan.find_orphans()
    assert len(candidates) == 1 and candidates[0].size == 4

    monkeypatch.setattr(orphan, "_registered_families", lambda _: {"category.app_ea"})
    assert orphan.delete_orphans(candidates)(lambda _: None).items == 0
    assert cache.exists()

    monkeypatch.setattr(orphan, "_registered_families", lambda _: set())
    outcome = orphan.delete_orphans(candidates)(lambda _: None)
    assert outcome.items == 1
    assert not cache.exists() and personal.exists()
