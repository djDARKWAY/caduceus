import os
import subprocess
import sys

from caduceus.config import IDLE_PROCESS_MIN_MB
from caduceus.maintenance.performance.idle_processes import (
    BackgroundProcess,
    Process,
    free_resources,
    select_background,
)

_BIG = (IDLE_PROCESS_MIN_MB + 1) * 1024 * 1024
_OWN = 30


def process(
    process_id: int,
    parent_id: int,
    path: str,
    *,
    session_id: int = 1,
    memory_bytes: int = _BIG,
    cpu_percent: int = 0,
) -> Process:
    name = path.rsplit("\\", 1)[-1]
    return Process(process_id, parent_id, name, path, session_id, memory_bytes, cpu_percent)


PROCESSES = [
    process(1, 0, r"C:\Windows\explorer.exe"),
    process(10, 1, r"C:\Apps\Terminal\term.exe"),
    process(_OWN, 10, r"C:\Caduceus\python.exe"),
    process(31, _OWN, r"C:\Tools\helper.exe"),
    process(40, 1, r"C:\Apps\Editor\editor.exe"),
    process(41, 40, r"C:\Apps\Node\node.exe"),
    process(50, 1, r"C:\Apps\Updater\updater.exe"),
    process(51, 1, r"C:\Apps\Updater\updater.exe"),
    process(60, 1, r"C:\Windows\System32\svchost.exe"),
    process(70, 1, r"C:\Apps\Service\service.exe", session_id=0),
    process(80, 1, r"C:\Program Files\Windows Defender\ui.exe"),
    process(90, 1, r"C:\Apps\Tiny\tiny.exe", memory_bytes=1024),
    process(91, 1, r"C:\Apps\Busy\busy.exe", memory_bytes=1024, cpu_percent=7),
    process(95, 1, r"C:\Apps\Game\game.exe"),
]


def test_only_background_and_frozen_programs_of_the_user_can_be_closed() -> None:
    found = select_background(
        PROCESSES, with_window={10, 40, 95}, hung={95}, own_id=_OWN, windows_folder=r"C:\Windows"
    )

    assert [(p.path, p.process_ids, p.frozen) for p in found] == [
        (r"C:\Apps\Game\game.exe", (95,), True),
        (r"C:\Apps\Updater\updater.exe", (50, 51), False),
        (r"C:\Apps\Busy\busy.exe", (91,), False),
    ]


def test_a_program_with_one_window_keeps_all_its_processes() -> None:
    found = select_background(
        PROCESSES, with_window={10, 40, 51}, hung=set(), own_id=_OWN, windows_folder=r"C:\Windows"
    )

    assert r"C:\Apps\Updater\updater.exe" not in [p.path for p in found]


def test_only_the_process_still_running_the_listed_program_is_closed() -> None:
    # O executável base: o do ambiente virtual é um lançador que arranca outro processo
    python = os.path.join(sys.base_prefix, "python.exe")
    sleeper = subprocess.Popen([python, "-c", "import time; time.sleep(30)"])
    try:
        reused = BackgroundProcess(r"C:\Apps\gone.exe", (sleeper.pid,), 1, 0, 0, False)
        free_resources([reused], standby=False)(lambda _: None)
        assert sleeper.poll() is None

        listed = BackgroundProcess(python, (sleeper.pid,), 4096, 0, 0, False)
        outcome = free_resources([listed], standby=False)(lambda _: None)

        assert sleeper.wait(timeout=5) == 1
        assert outcome.items == 1 and outcome.bytes_freed == 4096
    finally:
        sleeper.kill()
