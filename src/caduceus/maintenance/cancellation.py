"""
Cancelamento

Deixa interromper a meio o que só lê (medir discos, procurar ficheiros, consultar o Windows). O
trabalho demorado chama `checkpoint` de vez em quando; dentro de `cancellable`, e se o utilizador
o pediu, isso levanta `Cancelled`. Fora dele não faz nada: as ações que apagam ou mudam o PC nunca
são interrompidas.
"""

import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

_POLL_SECONDS = 0.05


class Cancelled(BaseException):
    """O utilizador cancelou. É um `BaseException` para atravessar os `except Exception`."""


_requested = threading.Event()
_ask: Callable[[], bool] | None = None
_next_poll = 0.0


@contextmanager
def cancellable(cancel_requested: Callable[[], bool]) -> Iterator[None]:
    """Enquanto durar, `checkpoint` pergunta a `cancel_requested` se é para parar."""
    global _ask, _next_poll
    _requested.clear()
    _ask, _next_poll = cancel_requested, 0.0
    try:
        yield
    finally:
        _ask = None
        _requested.clear()


def checkpoint() -> None:
    """Levanta `Cancelled` se o utilizador cancelou. Só a thread principal lê o teclado; as outras
    veem o pedido que ela registou."""
    global _next_poll
    ask = _ask
    if ask is None:
        return
    if threading.current_thread() is threading.main_thread() and time.monotonic() >= _next_poll:
        _next_poll = time.monotonic() + _POLL_SECONDS
        if ask():
            _requested.set()
    if _requested.is_set():
        raise Cancelled


def run_process(
    command: Sequence[str],
    *,
    timeout: float,
    **options: Any,  # noqa: ANN401 (opções do Popen)
) -> "subprocess.CompletedProcess[Any]":
    """O `subprocess.run` com a saída capturada, que se pode cancelar: o programa é terminado."""
    if _ask is None:
        return subprocess.run(command, capture_output=True, timeout=timeout, check=False, **options)
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options
    ) as process:
        try:
            while True:
                checkpoint()
                try:
                    output, errors = process.communicate(timeout=_POLL_SECONDS)
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise
                    continue
                return subprocess.CompletedProcess(command, process.returncode, output, errors)
        except BaseException:
            process.kill()
            raise
