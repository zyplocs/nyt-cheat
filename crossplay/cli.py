"""Script to cheat on NYT Crossplay."""
import argparse
import re
import sys
from pathlib import Path

from crossplay.board import parse_board
from crossplay.moves import find_moves
from crossplay.rules import RACK_SIZE, SWEEP_BONUS
from crossplay.swaps import compare_swaps
from crossplay.words import DEFAULT_WORD_LIST, load_words


# argparse script
def _parse_args() -> argparse.Namespace:
    """Return command-line arguments parsed with `argparse`."""

    parser = argparse.ArgumentParser(
        prog="python -m crossplay",
        description="Crossplay helper: rank every legal play for a board and rack.",
    )
    parser.add_argument(
        "board",
        metavar="BOARD",
        type=Path,
        help=(
            "Text file with 15 rows of 15 characters: '.' for an empty square, "
            "an uppercase letter for a tile, a lowercase letter for a blank"
        ),
    )
    parser.add_argument(
        "rack",
        metavar="RACK",
        help="Rack tiles, with '?' for a blank (e.g., 'GOWNAR?')",
    )
    parser.add_argument(
        "-n",
        "--top",
        type=int,
        default=15,
        help="Number of plays to list (default: 15)",
    )
    parser.add_argument(
        "-b",
        "--bonus",
        type=int,
        default=SWEEP_BONUS,
        help=f"Bonus for playing all {RACK_SIZE} tiles (default: {SWEEP_BONUS})",
    )
    parser.add_argument(
        "-s",
        "--swap",
        action="store_true",
        help="Compare the top plays against exchanging tiles",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=3000,
        help="Simulated draws per option for --swap (default: 3000)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="Random seed for --swap",
    )
    parser.add_argument(
        "-d",
        "--dictionary",
        type=Path,
        default=DEFAULT_WORD_LIST,
        help=f"Path to word list file (default: {DEFAULT_WORD_LIST})",
    )
    return parser.parse_args()


# Main logic
def main() -> None:
    """CLI entry-point."""
    args = _parse_args()

    if not re.fullmatch(rf"[A-Za-z?]{{1,{RACK_SIZE}}}", args.rack):
        sys.exit(f"Invalid rack '{args.rack}'. Expected 1-{RACK_SIZE} letters or '?'.")
    try:
        board = parse_board(args.board.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.exit(f"Could not read board {args.board}: {exc}")
    words = load_words(args.dictionary)

    if args.swap:
        try:
            outlooks = compare_swaps(
                board, args.rack, words, args.bonus,
                samples=args.samples, seed=args.seed,
            )
        except ValueError as exc:
            sys.exit(f"Error: {exc}.")
        plays = [o for o in outlooks if o.action.startswith("play")]
        swaps = [o for o in outlooks if o.action.startswith("swap")]
        for outlook in sorted(plays + swaps[:args.top], reverse=True):
            print(
                f"{outlook.total:6.1f}  {outlook.action:<24} keep {outlook.keep or '-':<7} "
                f"now {outlook.now:3d}  next {outlook.next_turn:5.1f}"
            )
        return

    moves = find_moves(board, args.rack, words, args.bonus)
    if not moves:
        print("No legal plays found.")
    for move in moves[:args.top]:
        print(
            f"{move.score:4d}  {move.word:<24} row {move.row + 1}, col {move.col + 1} "
            f"{'across' if move.across else 'down'}  ({len(move.tiles)} tiles)"
        )


if __name__ == "__main__":
    main()
