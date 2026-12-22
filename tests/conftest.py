import os
import shutil
import subprocess
import uuid
import winreg
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from caduceus.analysis import history, ignored
from caduceus.maintenance import log, reports
from caduceus.maintenance.free_space import durations


@pytest.fixture(autouse=True)
def _keep_the_real_user_folders_untouched(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As limpezas resolvem os locais por estas variáveis: nenhum teste pode chegar aos ficheiros
    reais de quem o corre. Cada teste que precise delas define as suas."""
    profile = tmp_path_factory.mktemp("profile")
    for variable, folder in (
        ("USERPROFILE", profile),
        ("APPDATA", profile / "AppData" / "Roaming"),
        ("LOCALAPPDATA", profile / "AppData" / "Local"),
        ("PROGRAMDATA", profile / "ProgramData"),
        ("ProgramFiles", profile / "Program Files"),
        ("ProgramFiles(x86)", profile / "Program Files (x86)"),
    ):
        monkeypatch.setenv(variable, str(folder))


@pytest.fixture(autouse=True)
def _keep_the_real_log_and_durations_untouched(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder: Path = tmp_path_factory.mktemp("app-data")
    monkeypatch.setattr(log, "logs_folder", lambda: folder / "logs")
    monkeypatch.setattr(durations, "_path", lambda: folder / "durations.json")
    monkeypatch.setattr(ignored, "_path", lambda: folder / "ignored-warnings.json")
    monkeypatch.setattr(history, "_path", lambda: folder / "last-analyses.json")
    monkeypatch.setattr(reports, "reports_folder", lambda: folder / "reports")


@pytest.fixture
def start_program() -> Iterator[Callable[[Path], subprocess.Popen[bytes]]]:
    """Põe a correr, no caminho indicado, um executável (uma cópia do ping) até ao fim do teste."""
    processes: list[subprocess.Popen[bytes]] = []

    def start(path: Path) -> subprocess.Popen[bytes]:
        shutil.copy(Path(os.environ["WINDIR"]) / "System32" / "PING.EXE", path)
        process = subprocess.Popen([path, "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
        processes.append(process)
        return process

    yield start
    for process in processes:
        process.kill()
        process.wait()


def _delete_tree(path: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            children = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
    except OSError:
        return  # a chave nunca chegou a existir, ou o teste já a apagou
    for child in children:
        _delete_tree(rf"{path}\{child}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


@pytest.fixture
def test_key() -> Iterator[str]:
    """Uma chave só deste teste, no registo do utilizador, que se apaga no fim."""
    root = r"Software\CaduceusTests"
    path = rf"{root}\{uuid.uuid4().hex}"
    yield path
    _delete_tree(path)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, root)
    except OSError:
        pass  # a raiz só sai quando ficar vazia


@pytest.fixture
def delete_key_tree() -> Callable[[str], None]:
    """Apaga uma chave do registo do utilizador, com tudo o que tem dentro."""
    return _delete_tree
