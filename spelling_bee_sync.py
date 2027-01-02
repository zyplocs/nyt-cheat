"""Correct the Spelling Bee dictionary using the archive of official NYT puzzles."""
import argparse
import itertools
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Iterable

import spelling_bee_archive as archive
from prune import pruner
from spelling_bee import load_words

FIRST_CURATED = date(2018, 5, 9)
DEFAULT_DICT = Path(__file__).resolve().parent / "english-words" / "words_alpha.txt"


def plan_changes(
    puzzles: Iterable[dict], dictionary: set[str]
) -> tuple[set[str], set[str]]:
    """Return (words to add, words to remove).

    For each word, the most recent puzzle whose letters it fits decides whether
    it is an answer. Words that fit no puzzle are left alone.
    """
    keys = [
        (p, {w.lower() for w in p["answers"] + p["pangrams"]})
        for p in sorted(puzzles, key=lambda p: p["print_date"])
    ]
    universe = set(dictionary).union(*(key for _, key in keys))
    by_letters: dict[frozenset[str], list[str]] = defaultdict(list)
    for word in universe:
        letters = frozenset(word)
        if len(word) >= 4 and len(letters) <= 7:
            by_letters[letters].append(word)

    verdict: dict[str, bool] = {}
    for puzzle, key in keys:
        center = puzzle["center_letter"].lower()
        outer = sorted(set(puzzle["outer_letters"].lower()) - {center})
        for size in range(len(outer) + 1):
            for subset in itertools.combinations(outer, size):
                for word in by_letters.get(frozenset(subset) | {center}, ()):
                    verdict[word] = word in key
    additions = {w for w, ok in verdict.items() if ok and w not in dictionary}
    removals = {w for w, ok in verdict.items() if not ok and w in dictionary}
    return additions, removals


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Return command-line arguments parsed with `argparse`."""
    parser = argparse.ArgumentParser(
        description="Add archived Spelling Bee answers to the dictionary and "
        "remove words the archive shows are not answers."
    )
    parser.add_argument("--dict", type=Path, default=DEFAULT_DICT,
                        help=f"dictionary to correct (default: {DEFAULT_DICT})")
    parser.add_argument("--dir", type=Path, default=archive.DEFAULT_DIR,
                        help=f"archive folder (default: {archive.DEFAULT_DIR})")
    parser.add_argument("--offline", action="store_true",
                        help="do not download; use the archive as it is")
    parser.add_argument("--since", type=date.fromisoformat, default=FIRST_CURATED,
                        help="ignore puzzles before this date (default: 2018-05-09)")
    parser.add_argument("--show", type=int, default=20,
                        help="sample size per list (default: 20)")
    parser.add_argument("--dry-run", action="store_true", help="preview only")
    parser.add_argument("--yes", action="store_true",
                        help="apply without asking")
    return parser.parse_args(argv)


def _show(title: str, words: set[str], limit: int, path: Path) -> None:
    """Print a count, a sorted sample, and where the full list is saved."""
    ordered = sorted(words)
    print(f"{title}: {len(ordered)}")
    for word in ordered[:limit]:
        print(f"  - {word}")
    if len(ordered) > limit:
        print(f"  ... and {len(ordered) - limit} more")
    path.write_text("".join(w + "\n" for w in ordered), encoding="utf-8")
    print(f"  Full list: {path}")


def main(argv: list[str] | None = None) -> int:
    """Plan, preview, and apply dictionary corrections."""
    args = _parse_args(argv)
    if not args.offline:
        try:
            archive.update_archive(args.dir, archive.FIRST_PUZZLE, date.today())
        except archive.ArchiveError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print("The archive is incomplete, so nothing was changed. "
                  "Re-run to resume.", file=sys.stderr)
            return 1

    since = args.since.isoformat()
    puzzles = [
        p for p in archive.load_archive(args.dir / "puzzles.jsonl").values()
        if p["print_date"] >= since
    ]
    if not puzzles:
        print("Error: no archived puzzles found. Run without --offline "
              "(or run `python spelling_bee_archive.py`) first.", file=sys.stderr)
        return 1

    dictionary = load_words(args.dict)
    additions, removals = plan_changes(puzzles, dictionary)
    dates = sorted(p["print_date"] for p in puzzles)
    print(f"Puzzles used: {len(puzzles)} ({dates[0]} to {dates[-1]})")
    print(f"Dictionary size: {len(dictionary)}")
    _show("Words to add", additions, args.show, args.dir / "sync-additions.txt")
    _show("Words to remove", removals, args.show, args.dir / "sync-removals.txt")

    if not additions and not removals:
        print("Dictionary already matches the archive.")
        return 0
    if args.dry_run:
        print("Dry run: no changes written.")
        return 0
    if not args.yes:
        try:
            answer = input(f"Apply these changes to {args.dict}? [y/N]: ")
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer.strip().lower() not in {"y", "yes"}:
            print("Aborted. No changes made.")
            return 1

    backup = pruner.backup_file(args.dict)
    updated = (dictionary | additions) - removals
    pruner.write_words_atomic(args.dict, updated)
    print(f"Backup: {backup}")
    print(f"Added {len(additions)}, removed {len(removals)}; "
          f"dictionary now has {len(updated)} words.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
