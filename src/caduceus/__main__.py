"""Ponto de entrada do Caduceus, com preparação do ambiente antes de abrir o menu."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    # O lançamento direto a partir do repositório usa a mesma preparação que start.cmd.
    launcher = Path(__file__).resolve().parents[2] / "start.ps1"
    if "--prepared" not in sys.argv[1:] and launcher.is_file():
        powershell = (
            Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        return subprocess.run(
            [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(launcher)],
            check=False,
        ).returncode

    from rich.console import Console

    from caduceus.config import DEFAULT_LANGUAGE
    from caduceus.controllers.app import run
    from caduceus.ui.i18n import load_texts
    from caduceus.ui.window import close_launching_shell, fix_console_size

    fix_console_size()
    console = Console()
    console.clear()
    available_version = os.environ.pop("CADUCEUS_AVAILABLE_VERSION", None)
    if run(console, load_texts(DEFAULT_LANGUAGE), available_version):
        close_launching_shell()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
