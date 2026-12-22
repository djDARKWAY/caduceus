"""
Aplicação

Liga as peças: lê uma tecla, atualiza a navegação e redesenha, até o utilizador sair. Uma opção
com ação corre logo ao ser escolhida, com a barra de progresso, e o resultado aparece no fim. As
listas que demoram a criar mostram o carregamento, e os menus com estimativas calculam-nas ao abrir
(e a da ação que acabou de correr), também com a barra de progresso. Enquanto algo corre nenhum
controlo funciona, exceto o BACKSPACE, que cancela o que só lê (carregamentos, estimativas,
análises e a medição dos discos): o que apaga ou muda o PC vai até ao fim. O Ctrl+C é ignorado. As
definições mudadas pelo utilizador guardam-se logo.
"""

import signal
import time
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import replace

from rich.console import Console
from rich.live import Live

from caduceus.analysis.ignored import load_ignored, save_ignored
from caduceus.config import PROGRESS_REFRESH_SECONDS
from caduceus.controllers.keys import Key, cancel_requested, discard_pending_keys, read_key
from caduceus.controllers.menu_model import MenuItem, item_label
from caduceus.controllers.navigation import (
    SETTINGS_NOT_SAVED_NOTICE,
    Navigation,
    cancel_loading,
    complete,
    finish_estimates,
    loads_menu,
    press,
)
from caduceus.maintenance.actions import Action, Outcome, Step
from caduceus.maintenance.admin import is_admin
from caduceus.maintenance.cancellation import Cancelled, cancellable
from caduceus.maintenance.free_space.durations import load_durations, save_durations
from caduceus.maintenance.log import logged
from caduceus.settings import load_settings, save_settings
from caduceus.ui.i18n import Texts
from caduceus.ui.render import open_display, show, show_progress


@contextmanager
def _no_controls() -> Iterator[None]:
    previous_handler = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous_handler)
        discard_pending_keys()


def _press(display: Live, texts: Texts, navigation: Navigation, key: Key) -> Navigation:
    """Carrega a tecla; se ela cria uma lista que pode demorar, mostra o carregamento."""
    if not loads_menu(navigation, key):
        return press(navigation, key)
    with _no_controls():
        try:
            with cancellable(cancel_requested):
                step = Step("loading.step", 0, 0)
                show_progress(display, texts, navigation, step, can_cancel=True)
                return press(navigation, key)
        except Cancelled:
            return cancel_loading(navigation)


def _only_reads(item: MenuItem) -> bool:
    return item.read_only or item.label_key.startswith("analysis.")


def _with_log(texts: Texts, item: MenuItem, action: Action) -> Action:
    if _only_reads(item):
        return action
    return logged(item_label(texts, item), action)


def _measured(item: MenuItem, outcome: Outcome, seconds: float) -> dict[str, float]:
    if item.runs_all:
        return dict(outcome.durations)
    if not item.seconds or outcome.notice is not None or outcome.admin_required:
        return {}
    return {item.label_key: seconds}


def _run_action(display: Live, texts: Texts, navigation: Navigation) -> Navigation:
    if navigation.running is None:
        return navigation
    item = navigation.chosen
    can_cancel = _only_reads(item)
    last_shown = 0.0

    def report(step: Step) -> None:
        nonlocal last_shown
        now = time.monotonic()
        if now - last_shown >= PROGRESS_REFRESH_SECONDS:
            last_shown = now
            show_progress(display, texts, navigation, step, can_cancel=can_cancel)

    with _no_controls():
        try:
            with cancellable(cancel_requested) if can_cancel else nullcontext():
                step = Step("action.step", 0, 0)
                show_progress(display, texts, navigation, step, can_cancel=can_cancel)
                started = time.monotonic()
                outcome = _with_log(texts, item, navigation.running)(report)
                measured = _measured(item, outcome, time.monotonic() - started)
        except Cancelled:
            return replace(navigation, running=None)
    if measured:
        save_durations(measured)
        navigation = replace(navigation, durations=load_durations())
    return complete(navigation, outcome)


def _run_estimates(display: Live, texts: Texts, navigation: Navigation) -> Navigation:
    if not navigation.estimating:
        return navigation
    pending = [
        (item.label_key, item.estimate)
        for item in navigation.menu.items
        if item.label_key in navigation.to_estimate and item.estimate is not None
    ]
    # Ao cancelar, o que falta fica sem estimativa (nunca com a de antes da limpeza)
    estimates: dict[str, int | None] = dict.fromkeys(label_key for label_key, _ in pending)
    with _no_controls(), suppress(Cancelled), cancellable(cancel_requested):
        for done, (label_key, estimate) in enumerate(pending):
            step = Step("estimate.step", done, len(pending), {"name": texts[label_key]})
            show_progress(display, texts, navigation, step, can_cancel=True)
            estimates[label_key] = estimate()
    return finish_estimates(navigation, estimates)


def run(console: Console, texts: Texts, available_version: str | None = None) -> bool:
    """Corre a aplicação até sair e diz se a consola também deve fechar."""
    notice = None
    if available_version:
        notice = "notice.caduceus_update"
        texts = texts | {notice: texts[notice].format(version=available_version)}
    navigation = Navigation(
        settings=load_settings(),
        administrator=is_admin(),
        texts=texts,
        durations=load_durations(),
        ignored=load_ignored(),
        notice=notice,
    )
    with open_display(console, texts, navigation) as display:
        while not navigation.finished:
            updated = _press(display, texts, navigation, read_key())
            if updated.settings != navigation.settings and not save_settings(updated.settings):
                updated = replace(updated, notice=SETTINGS_NOT_SAVED_NOTICE)
            if updated.ignored != navigation.ignored and not save_ignored(updated.ignored):
                updated = replace(updated, notice=SETTINGS_NOT_SAVED_NOTICE)
            navigation = _run_estimates(display, texts, _run_action(display, texts, updated))
            show(display, texts, navigation)
    return navigation.closes_console
