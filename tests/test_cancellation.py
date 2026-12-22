import sys

import pytest

from caduceus.maintenance.cancellation import Cancelled, cancellable, checkpoint, run_process


def test_work_is_only_interrupted_while_it_can_be_cancelled() -> None:
    with cancellable(lambda: True), pytest.raises(Cancelled):
        checkpoint()

    checkpoint()  # fora de `cancellable`, o que apaga ou muda o PC segue até ao fim


def test_cancelling_stops_the_program_being_waited_for() -> None:
    command = [sys.executable, "-c", "import time; time.sleep(30)"]

    with cancellable(lambda: True), pytest.raises(Cancelled):
        run_process(command, timeout=60)
