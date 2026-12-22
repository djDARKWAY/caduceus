"""Exercita a preparação real do PowerShell com respostas HTTP e uv simulados."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MOCK_REQUESTS = r"""
function global:Invoke-WebRequest {
    param($Uri, $Method, [switch]$UseBasicParsing, $TimeoutSec)
    if ($env:CADUCEUS_TEST_OFFLINE -eq '1') { throw 'Simulated offline' }
}
function global:Invoke-RestMethod {
    param($Uri, $TimeoutSec, $MaximumRedirection, $Headers)
    if ($env:CADUCEUS_TEST_OFFLINE -eq '1') { throw 'Unexpected network request' }
    $expected = "Bearer $env:CADUCEUS_TEST_TOKEN"
    if ($env:CADUCEUS_TEST_TOKEN -and $Headers['Authorization'] -ne $expected) {
        throw 'Missing private repository authentication'
    }
    [pscustomobject]@{ tag_name = $env:CADUCEUS_TEST_RELEASE; draft = $false; prerelease = $false }
}
function global:Get-Command {
    param($Name, $CommandType, $ErrorAction)
    if ($Name -eq 'uv.exe') { [pscustomobject]@{ Source = $env:CADUCEUS_TEST_UV } }
}
& $env:CADUCEUS_TEST_LAUNCHER -PrepareOnly
exit $LASTEXITCODE
"""


@pytest.mark.parametrize(
    ("admin", "prepare_only", "cancelled", "expected"),
    [
        (False, False, False, 7),
        (True, False, False, 0),
        (False, True, False, 0),
        (False, False, True, 1),
    ],
)
def test_interactive_launcher_requests_elevation_only_when_needed(
    tmp_path: Path,
    admin: bool,
    prepare_only: bool,
    cancelled: bool,
    expected: int,
) -> None:
    # Test the actual elevation branch without prompting for UAC or preparing the environment.
    wrapper = tmp_path / "launcher with spaces.ps1"
    source = (PROJECT_ROOT / "start.ps1").read_text(encoding="utf-8")
    gate = source[
        source.index("if (-not $PrepareOnly") : source.index("function Initialize-StartupLog")
    ]
    wrapper.write_text(
        r"""
$ErrorActionPreference = 'Stop'
$PrepareOnly = $env:CADUCEUS_TEST_PREPARE_ONLY -eq '1'
function Test-Administrator { return $env:CADUCEUS_TEST_ADMIN -eq '1' }
function Start-Process {
    param($FilePath, $ArgumentList, $WorkingDirectory, $Verb, [switch]$Wait, [switch]$PassThru)
    if ($Verb -ne 'RunAs' -or -not $Wait -or -not $PassThru -or
        $ArgumentList[-1] -ne ('"{0}"' -f $PSCommandPath) -or
        $WorkingDirectory -ne $PSScriptRoot) { throw 'Incorrect elevation arguments' }
    Write-Host 'Elevation requested'
    if ($env:CADUCEUS_TEST_CANCEL -eq '1') { throw 'Cancelled by user' }
    [pscustomobject]@{ ExitCode = 7 }
}
"""
        + gate
        + "\nexit 0\n",
        encoding="utf-8",
    )
    env = os.environ | {
        "CADUCEUS_TEST_ADMIN": str(int(admin)),
        "CADUCEUS_TEST_PREPARE_ONLY": str(int(prepare_only)),
        "CADUCEUS_TEST_CANCEL": str(int(cancelled)),
    }
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        check=False,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert ("Elevation requested" in result.stdout) is (not admin and not prepare_only)


def prepare_project(
    folder: Path,
    *,
    release: str = "v0.14.0",
    corrupt: bool = False,
    fail: bool = False,
    offline: bool = False,
    token: str = "",
) -> tuple[subprocess.CompletedProcess[str], str]:
    shutil.copyfile(PROJECT_ROOT / "start.ps1", folder / "start.ps1")
    source = folder / "src" / "caduceus"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text('__version__ = "0.13.0"\n', encoding="utf-8")
    if corrupt:
        (folder / ".venv").mkdir()
        (folder / ".venv" / "original.txt").write_text("original", encoding="utf-8")

    # O uv simulado deixa o ambiente existente intacto e só o cria quando está em falta.
    uv = folder / "fake-uv.cmd"
    uv.write_text(
        "@echo off\n"
        "echo Simulated uv %* 1>&2\n"
        "if defined CADUCEUS_GITHUB_TOKEN exit /b 10\n"
        "if exist .venv exit /b 0\n"
        'if "%CADUCEUS_TEST_FAIL%"=="1" (\n'
        "  mkdir .venv\n"
        "  exit /b 1\n"
        ")\n"
        '"%CADUCEUS_TEST_PYTHON%" -m venv --without-pip .venv\n'
        "exit /b %errorlevel%\n",
        encoding="ascii",
    )
    environment = os.environ | {
        "LOCALAPPDATA": str(folder / "appdata"),
        "CADUCEUS_TEST_LAUNCHER": str(folder / "start.ps1"),
        "CADUCEUS_TEST_UV": str(uv),
        "CADUCEUS_TEST_PYTHON": sys.executable,
        "CADUCEUS_TEST_RELEASE": release,
        "CADUCEUS_TEST_FAIL": "1" if fail else "0",
        "CADUCEUS_TEST_OFFLINE": "1" if offline else "0",
        "CADUCEUS_TEST_TOKEN": token,
        "CADUCEUS_GITHUB_TOKEN": token,
        "PYTHONPATH": os.pathsep.join([str(PROJECT_ROOT / "src"), *filter(None, sys.path)]),
    }
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", MOCK_REQUESTS],
        cwd=folder,
        env=environment,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
        check=False,
    )
    logs = list((folder / "appdata" / "Caduceus" / "logs").glob("startup-*.log"))
    assert len(logs) == 1, result.stdout + result.stderr
    return result, logs[0].read_text(encoding="utf-8-sig")


@pytest.mark.parametrize(
    ("release", "newer"),
    [("v0.14.0", True), ("0.13.0", False), ("v0.9.9", False), ("v1.0.0-rc1", False)],
)
def test_launcher_compares_stable_versions_and_logs_the_preparation(
    tmp_path: Path,
    release: str,
    newer: bool,
) -> None:
    result, log = prepare_project(
        tmp_path, release=release, token="simulated-read-only-token" if newer else ""
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert ("Nova versao disponivel" in log) is newer
    assert "Simulated uv sync" in log
    # Só se instalam as versões do lockfile, que a CI testou
    assert "--locked" in log and "--upgrade" not in log
    assert "Ambiente preparado" in log
    assert "simulated-read-only-token" not in log


def test_launcher_rebuilds_an_invalid_environment_from_local_resources(tmp_path: Path) -> None:
    result, log = prepare_project(tmp_path, corrupt=True, offline=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "verificacao de releases foi suspensa" in log
    assert "Ambiente recuperado" in log
    assert (tmp_path / ".venv" / "Scripts" / "python.exe").is_file()
    backups = list(tmp_path.glob(".venv-recovery-*"))
    assert len(backups) == 1 and (backups[0] / "original.txt").is_file()


def test_launcher_restores_the_original_environment_when_repair_fails(tmp_path: Path) -> None:
    result, log = prepare_project(tmp_path, corrupt=True, fail=True)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "O ambiente anterior foi reposto" in log
    assert (tmp_path / ".venv" / "original.txt").is_file()
    assert not list(tmp_path.glob(".venv-recovery-*"))
    assert len(list(tmp_path.glob(".venv-failed-*"))) == 1
