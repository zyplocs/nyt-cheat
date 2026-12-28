"""Board parsing and the search for squares where a play could go."""
from dataclasses import dataclass

from crossplay.rules import (
    ALPHABET,
    BLANK,
    CENTER,
    EMPTY,
    LETTER_MULTIPLIERS,
    PREMIUMS,
    RACK_SIZE,
    SIZE,
    TILE_COUNTS,
    TILE_VALUES,
    WORD_MULTIPLIERS,
)


@dataclass(frozen=True)
class Slot:
    """
    A run of squares in one row or column that a single play can fill.

    `cells` holds the tiles already there (`.` for an empty square), `pattern`
    is a regex of the letters each square accepts, and `fixed` is the value of
    the tiles already on the board. Each entry of `empties` describes one empty
    square as `(index, letter multiplier, word multiplier, forms a cross word,
    value of the cross word's existing tiles)`.
    """

    row: int
    col: int
    across: bool
    cells: str
    pattern: str
    fixed: int
    word_multiplier: int
    empties: tuple[tuple[int, int, int, bool, int], ...]


def parse_board(text: str) -> list[str]:
    """
    Return the board rows from `text`.

    Each row uses `.` for an empty square, an uppercase letter for a tile, and
    a lowercase letter for a blank. Raises `ValueError` unless there are 15
    rows of 15 such characters and no more lowercase letters than the game has
    blanks.
    """
    rows = text.split()
    if len(rows) != SIZE or any(len(row) != SIZE for row in rows):
        raise ValueError(f"expected {SIZE} rows of {SIZE} characters")
    if not all(ch == EMPTY or (ch.isascii() and ch.isalpha()) for row in rows for ch in row):
        raise ValueError("squares must be letters or '.'")
    blanks = sum(ch.islower() for row in rows for ch in row)
    if blanks > TILE_COUNTS[BLANK]:
        raise ValueError(
            f"{blanks} lowercase letters, but the game has only {TILE_COUNTS[BLANK]} "
            "blanks; type ordinary tiles in uppercase"
        )
    return rows


def tile_value(tile: str) -> int:
    """Return a board tile's value; lowercase tiles are blanks worth nothing."""
    return 0 if tile.islower() else TILE_VALUES[tile]


def _cross_check(
    grid: list[str], line: int, pos: int, words: set[str]
) -> tuple[str, bool, int]:
    """
    Check what an empty square allows given the tiles perpendicular to it.

    Returns the letters that form a valid cross word there, whether a cross
    word forms at all, and the value of the cross word's existing tiles.
    """
    column = "".join(row[pos] for row in grid)
    before = column[:line].rpartition(EMPTY)[2]
    after = column[line + 1:].partition(EMPTY)[0]
    if not before and not after:
        return ALPHABET, False, 0
    allowed = "".join(
        letter for letter in ALPHABET
        if before.upper() + letter + after.upper() in words
    )
    return allowed, True, sum(tile_value(tile) for tile in before + after)


def find_slots(board: list[str], words: set[str]) -> list[Slot]:
    """
    List every run of squares where a play could legally go.

    A slot starts and ends against an empty square or the board edge, has one
    to seven empty squares, and touches at least one tile already on the board.
    On an empty board it must cover the center square instead.
    """
    opening = all(tile == EMPTY for row in board for tile in row)
    slots = []
    for across in (True, False):
        grid = board if across else ["".join(col) for col in zip(*board)]
        premiums = PREMIUMS if across else ["".join(col) for col in zip(*PREMIUMS)]
        for line, cells in enumerate(grid):
            checks = [_cross_check(grid, line, pos, words) for pos in range(SIZE)]
            for start in range(SIZE):
                if start and cells[start - 1] != EMPTY:
                    continue
                for end in range(start + 1, SIZE):
                    seg = cells[start:end + 1]
                    gaps = [pos for pos in range(start, end + 1) if cells[pos] == EMPTY]
                    if len(gaps) > RACK_SIZE:
                        break
                    if (end + 1 < SIZE and cells[end + 1] != EMPTY) or not gaps:
                        continue
                    touches = any(checks[pos][1] for pos in gaps) or (
                        opening and line == CENTER and start <= CENTER <= end
                    )
                    if len(gaps) == len(seg) and not touches:
                        continue
                    if not all(checks[pos][0] for pos in gaps):
                        continue
                    pattern = "".join(
                        f"[{checks[start + i][0]}]" if tile == EMPTY else tile.upper()
                        for i, tile in enumerate(seg)
                    )
                    empties = tuple(
                        (
                            pos - start,
                            LETTER_MULTIPLIERS.get(premiums[line][pos], 1),
                            WORD_MULTIPLIERS.get(premiums[line][pos], 1),
                            checks[pos][1],
                            checks[pos][2],
                        )
                        for pos in gaps
                    )
                    word_multiplier = 1
                    for empty in empties:
                        word_multiplier *= empty[2]
                    row, col = (line, start) if across else (start, line)
                    slots.append(Slot(
                        row, col, across, seg, pattern,
                        sum(tile_value(tile) for tile in seg if tile != EMPTY),
                        word_multiplier, empties,
                    ))
    return slots
