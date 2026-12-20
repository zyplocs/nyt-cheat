"""Simulation comparing the top plays against exchanging tiles."""
import itertools
import random
from collections import Counter
from typing import NamedTuple

from crossplay.board import find_slots
from crossplay.moves import apply_move, find_moves, matching_words, score_play
from crossplay.rules import BLANK, RACK_SIZE, SWEEP_BONUS, TILE_COUNTS
from crossplay.words import index_by_length


class Outlook(NamedTuple):
    """One option's points now plus the average best score on the next turn."""

    total: float
    action: str
    keep: str
    now: int
    next_turn: float


def best_scores_by_tiles(
    board: list[str],
    words: set[str],
    sweep: int = SWEEP_BONUS,
) -> dict[str, int]:
    """
    Map each sorted set of rack letters to its best score on this board.

    Building this once makes scoring any blank-free rack a matter of looking
    up its sub-multisets, which is what keeps the simulation fast.
    """
    by_length = index_by_length(words)
    table: dict[str, int] = {}
    for slot in find_slots(board, words):
        for word in matching_words(slot, by_length):
            key = "".join(sorted(word[empty[0]] for empty in slot.empties))
            score = score_play(slot, word, sweep=sweep)
            if score > table.get(key, 0):
                table[key] = score
    return table


def unseen_tiles(board: list[str], rack: str) -> str:
    """
    Return the letter tiles that are neither on the board nor on the rack.

    These are the tiles in the bag and on the opponent's rack. Blanks are left
    out because the simulation does not model drawing one.
    """
    seen = Counter(tile for row in board for tile in row if tile.isupper())
    seen.update(rack.upper())
    return "".join(sorted((Counter(TILE_COUNTS) - seen).elements())).replace(BLANK, "")


def _remove(rack: str, used: str) -> str:
    """Return the sorted tiles left after taking `used` out of `rack`."""
    return "".join(sorted((Counter(rack) - Counter(used)).elements()))


def compare_swaps(
    board: list[str],
    rack: str,
    words: set[str],
    sweep: int = SWEEP_BONUS,
    plays: int = 6,
    samples: int = 3000,
    seed: int | None = None,
) -> list[Outlook]:
    """
    Compare the top plays against every possible exchange of tiles.

    Each option is worth its points now plus the average best score available
    next turn, estimated by refilling the rack from the unseen tiles. The same
    draws are reused for every option so that their differences are less noisy.

    The estimate ignores the opponent's reply and never draws a blank.

    Parameters
    ----------
    - `plays`: How many of the highest-scoring plays to evaluate.
    - `samples`: Simulated draws per option.
    - `seed`: Seed for reproducible draws.

    Returns
    -------
    - `list[Outlook]`: Every play and exchange, best total first.
    """
    rack = "".join(sorted(rack.upper()))
    if BLANK in rack:
        raise ValueError("the swap simulation does not model blank tiles")
    rng = random.Random(seed)
    pool = unseen_tiles(board, rack)
    draws = [
        "".join(rng.sample(pool, min(RACK_SIZE, len(pool))))
        for _ in range(samples)
    ]

    def next_turn(table: dict[str, int], keep: str) -> float:
        best: dict[str, int] = {}
        total = 0
        for draw in draws:
            refilled = "".join(sorted(keep + draw[:RACK_SIZE - len(keep)]))
            if refilled not in best:
                best[refilled] = max(
                    (
                        table.get("".join(tiles), 0)
                        for size in range(1, len(refilled) + 1)
                        for tiles in set(itertools.combinations(refilled, size))
                    ),
                    default=0,
                )
            total += best[refilled]
        return total / samples

    outlooks = []
    for move in find_moves(board, rack, words, sweep)[:plays]:
        keep = _remove(rack, move.tiles)
        table = best_scores_by_tiles(apply_move(board, move), words, sweep)
        average = next_turn(table, keep)
        outlooks.append(Outlook(move.score + average, f"play {move.word}", keep, move.score, average))
    table = best_scores_by_tiles(board, words, sweep)
    keeps = {
        "".join(tiles)
        for size in range(len(rack))
        for tiles in itertools.combinations(rack, size)
    }
    for keep in keeps:
        average = next_turn(table, keep)
        outlooks.append(Outlook(average, f"swap {_remove(rack, keep)}", keep, 0, average))
    return sorted(outlooks, reverse=True)
