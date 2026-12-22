import msvcrt
from collections.abc import Iterator

import pytest

from caduceus.controllers.keys import Key, read_key


def press(monkeypatch: pytest.MonkeyPatch, *chars: str) -> Key:
    typed: Iterator[str] = iter(chars)
    monkeypatch.setattr(msvcrt, "getwch", lambda: next(typed))
    return read_key()


def test_arrow_keys_are_read_as_up_and_down(monkeypatch: pytest.MonkeyPatch) -> None:
    assert press(monkeypatch, "\xe0", "H") is Key.UP
    assert press(monkeypatch, "\x00", "P") is Key.DOWN


def test_enter_selects_and_backspace_goes_back(monkeypatch: pytest.MonkeyPatch) -> None:
    assert press(monkeypatch, "\r") is Key.ENTER
    assert press(monkeypatch, "\x08") is Key.BACK


@pytest.mark.parametrize("char", ["\x03"])
def test_ctrl_c_quits_the_application(monkeypatch: pytest.MonkeyPatch, char: str) -> None:
    assert press(monkeypatch, char) is Key.QUIT


@pytest.mark.parametrize("number", range(1, 10))
def test_the_digits_from_1_to_9_choose_the_columns_counted_from_zero(
    monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    key = press(monkeypatch, str(number))

    assert key is Key[f"COLUMN_{number}"]
    assert key.column == number - 1


def test_only_the_digits_from_1_to_9_are_column_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    assert press(monkeypatch, "0") is Key.OTHER
    assert Key.ENTER.column is None
    assert Key.OTHER.column is None


def test_unknown_keys_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    assert press(monkeypatch, "k") is Key.OTHER
    assert press(monkeypatch, "\xe0", "K") is Key.OTHER


@pytest.mark.parametrize("letter", ["c", "d", "e", "i", "r", "s", "u"])
def test_the_shortcut_letters_work_in_lower_and_upper_case(
    monkeypatch: pytest.MonkeyPatch, letter: str
) -> None:
    expected = Key[f"LETTER_{letter.upper()}"]

    assert press(monkeypatch, letter) is expected
    assert press(monkeypatch, letter.upper()) is expected
    assert expected.column is None


def test_other_letters_are_not_shortcuts(monkeypatch: pytest.MonkeyPatch) -> None:
    assert press(monkeypatch, "z") is Key.OTHER
