"""
Teclado

Lê uma tecla do terminal e traduz-a para as teclas de controlo do Caduceus, e descarta as que
ficaram à espera. Os algarismos de 1 a 9 são as teclas das colunas das tabelas, o espaço e a letra A
marcam linhas e o V mostra o que uma limpeza apagaria. Nos relatórios da análise, o X abre os
avisos, o D mostra o que mudou, o E guarda o relatório e as letras C, I, R, S e U são as dos
atalhos.
"""

import msvcrt
from enum import Enum


class Key(Enum):
    UP = "up"
    DOWN = "down"
    ENTER = "enter"
    BACK = "back"
    SPACE = "space"
    QUIT = "quit"
    COLUMN_1 = "column_1"
    COLUMN_2 = "column_2"
    COLUMN_3 = "column_3"
    COLUMN_4 = "column_4"
    COLUMN_5 = "column_5"
    COLUMN_6 = "column_6"
    COLUMN_7 = "column_7"
    COLUMN_8 = "column_8"
    COLUMN_9 = "column_9"
    LETTER_A = "letter_a"
    LETTER_C = "letter_c"
    LETTER_D = "letter_d"
    LETTER_E = "letter_e"
    LETTER_I = "letter_i"
    LETTER_R = "letter_r"
    LETTER_S = "letter_s"
    LETTER_U = "letter_u"
    LETTER_V = "letter_v"
    LETTER_X = "letter_x"
    OTHER = "other"

    @property
    def column(self) -> int | None:
        """A coluna que a tecla escolhe (a contar do zero), ou None se não é uma tecla de coluna."""
        return _COLUMN_KEYS.get(self)


_COLUMN_KEYS = {Key[f"COLUMN_{number}"]: number - 1 for number in range(1, 10)}
_EXTENDED_KEYS = {"H": Key.UP, "P": Key.DOWN}
_LETTERS = "acdeirsuvx"
_CHAR_KEYS = (
    {"\r": Key.ENTER, "\x08": Key.BACK, "\x03": Key.QUIT, " ": Key.SPACE}
    | {str(number): Key[f"COLUMN_{number}"] for number in range(1, 10)}
    | {letter: Key[f"LETTER_{letter.upper()}"] for letter in _LETTERS}
    | {letter.upper(): Key[f"LETTER_{letter.upper()}"] for letter in _LETTERS}
)


def discard_pending_keys() -> None:
    while msvcrt.kbhit():
        msvcrt.getwch()


def cancel_requested() -> bool:
    """Se o BACKSPACE foi carregado enquanto algo corria; descarta as outras teclas."""
    while msvcrt.kbhit():
        if read_key() is Key.BACK:
            return True
    return False


def read_key() -> Key:
    char = msvcrt.getwch()
    if char in ("\x00", "\xe0"):
        return _EXTENDED_KEYS.get(msvcrt.getwch(), Key.OTHER)
    return _CHAR_KEYS.get(char, Key.OTHER)
