"""Finding and scoring every legal play for a rack."""
import itertools
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from crossplay.board import Slot, find_slots
from crossplay.rules import BLANK, EMPTY, RACK_SIZE, SWEEP_BONUS, TILE_VALUES
from crossplay.words import index_by_length


@dataclass(frozen=True)
class Move:
    """
    A scored play. `row` and `col` are 0-indexed.

    `word` shows board tiles in parentheses and blanks in lowercase, e.g.
    `WAGON(E)Rs`. `tiles` lists the rack tiles used, with `?` for a blank.
    """

    score: int
    word: str
    row: int
    col: int
    across: bool
    tiles: str


def matching_words(slot: Slot, by_length: dict[int, str]) -> list[str]:
    """Return the dictionary words that fit a slot's tiles and cross checks."""
    return re.findall(f"^{slot.pattern}$", by_length.get(len(slot.cells), ""), re.M)


def score_play(
    slot: Slot,
    word: str,
    blanks: Iterable[int] = (),
    sweep: int = SWEEP_BONUS,
) -> int:
    """
    Score `word` played into `slot`, including every cross word it forms.

    Premium squares count only for newly placed tiles. `blanks` holds the
    indices in `word` covered by blank tiles, which score nothing. `sweep` is
    added when the play uses all seven tiles.
    """
    main, cross = slot.fixed, 0
    for i, letter_multiplier, word_multiplier, has_cross, cross_value in slot.empties:
        value = 0 if i in blanks else TILE_VALUES[word[i]] * letter_multiplier
        main += value
        if has_cross:
            cross += (value + cross_value) * word_multiplier
    bonus = sweep if len(slot.empties) == RACK_SIZE else 0
    return main * slot.word_multiplier + cross + bonus


def find_moves(
    board: list[str],
    rack: str,
    words: set[str],
    sweep: int = SWEEP_BONUS,
) -> list[Move]:
    """
    Find every legal play for a rack, best score first.

    Parameters
    ----------
    - `board`: Rows from `parse_board`.
    - `rack`: Rack tiles, with `?` for each blank.
    - `words`: Uppercase dictionary from `load_words`.
    - `sweep`: Bonus for playing all seven tiles.

    Returns
    -------
    - `list[Move]`: All plays, with each blank placed on every square it
                    could cover, sorted by descending score.
    """
    rack = rack.upper()
    tiles = Counter(rack.replace(BLANK, ""))
    by_length = index_by_length(words)
    moves = set()
    for slot in find_slots(board, words):
        indices = [empty[0] for empty in slot.empties]
        for word in matching_words(slot, by_length):
            missing = Counter(word[i] for i in indices) - tiles
            if sum(missing.values()) > rack.count(BLANK):
                continue
            choices = [
                itertools.combinations([i for i in indices if word[i] == letter], count)
                for letter, count in missing.items()
            ]
            for choice in itertools.product(*choices):
                blanks = {i for group in choice for i in group}
                shown = "".join(
                    letter.lower() if i in blanks
                    else letter if slot.cells[i] == EMPTY
                    else f"({letter})"
                    for i, letter in enumerate(word)
                )
                used = "".join(BLANK if i in blanks else word[i] for i in indices)
                moves.add(Move(
                    score_play(slot, word, blanks, sweep),
                    shown, slot.row, slot.col, slot.across, used,
                ))
    return sorted(moves, key=lambda m: (-m.score, m.word, m.row, m.col, m.across))


def apply_move(board: list[str], move: Move) -> list[str]:
    """Return a copy of the board with `move` played on it."""
    grid = [list(row) for row in board]
    for i, letter in enumerate(move.word.replace("(", "").replace(")", "")):
        row, col = (move.row, move.col + i) if move.across else (move.row + i, move.col)
        if grid[row][col] == EMPTY:
            grid[row][col] = letter
    return ["".join(row) for row in grid]
