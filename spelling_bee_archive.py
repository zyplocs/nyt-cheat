"""Archive every NYT Spelling Bee puzzle from the public JSON endpoint."""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ENDPOINT = "https://www.nytimes.com/svc/spelling-bee/v1/{date}.json"
FIRST_PUZZLE = date(2018, 5, 6)
DEFAULT_DIR = Path(__file__).resolve().parent / "spelling-bee-archive"
ATTEMPTS = 4


class ArchiveError(RuntimeError):
    """Raised when a puzzle cannot be fetched or the archive is unreadable."""


def fetch_puzzle(day: date, timeout: float = 20) -> dict | None:
    """Return the puzzle for `day`, or None if NYT published none that day."""
    url = ENDPOINT.format(date=day.isoformat())
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    cause = "unknown error"
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(2 ** (attempt - 1))
        try:
            with urlopen(request, timeout=timeout) as response:
                body = response.read()
        except HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code != 429 and exc.code < 500:
                raise ArchiveError(f"{day}: HTTP {exc.code}") from exc
            cause = f"HTTP {exc.code}"
            continue
        except (URLError, TimeoutError) as exc:
            cause = str(getattr(exc, "reason", exc)) or type(exc).__name__
            continue
        return _validate(day, body)
    raise ArchiveError(f"{day}: giving up after {ATTEMPTS} attempts ({cause})")


def _validate(day: date, body: bytes) -> dict:
    """Parse `body` and check it is a usable puzzle for `day`."""
    try:
        puzzle = json.loads(body)
    except ValueError as exc:
        raise ArchiveError(f"{day}: response was not valid JSON") from exc
    if not isinstance(puzzle, dict) or puzzle.get("print_date") != day.isoformat():
        raise ArchiveError(f"{day}: response is for a different date")
    answers = puzzle.get("answers")
    if (
        not isinstance(answers, list)
        or not answers
        or not all(isinstance(word, str) for word in answers)
    ):
        raise ArchiveError(f"{day}: response has no valid answer list")
    pangrams = puzzle.get("pangrams")
    if not isinstance(pangrams, list) or not all(isinstance(w, str) for w in pangrams):
        raise ArchiveError(f"{day}: response has no valid pangram list")
    return puzzle


def load_archive(path: Path) -> dict[str, dict]:
    """Read `puzzles.jsonl` into a dict keyed by `print_date`."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    last = max((i for i, line in enumerate(lines) if line.strip()), default=-1)
    puzzles: dict[str, dict] = {}
    for number, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            puzzle = json.loads(line)
            puzzles[puzzle["print_date"]] = puzzle
        except (ValueError, KeyError, TypeError) as exc:
            if number == last:
                break
            raise ArchiveError(f"{path}: line {number + 1} is malformed") from exc
    return puzzles


def _write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` via a temporary file and rename."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _finalize(puzzles_path: Path, words_path: Path) -> dict[str, dict]:
    """Rewrite `puzzles.jsonl` sorted by date, rebuild `words.txt`, return the puzzles."""
    puzzles = load_archive(puzzles_path)
    if not puzzles:
        return puzzles
    ordered = [puzzles[key] for key in sorted(puzzles)]
    _write_atomic(
        puzzles_path,
        "".join(json.dumps(p, separators=(",", ":")) + "\n" for p in ordered),
    )
    # NYT lists pangrams separately: they are not repeated in `answers`.
    words = sorted({w.lower() for p in ordered for w in p["answers"] + p["pangrams"]})
    _write_atomic(words_path, "".join(word + "\n" for word in words))
    return puzzles


def update_archive(
    folder: Path,
    start: date,
    end: date,
    workers: int = 4,
    fetch=fetch_puzzle,
) -> tuple[int, list[date]]:
    """Fetch unsaved puzzles in `start..end`; return (new count, dates with none)."""
    folder.mkdir(parents=True, exist_ok=True)
    puzzles_path = folder / "puzzles.jsonl"
    words_path = folder / "words.txt"
    saved = _finalize(puzzles_path, words_path)
    span = (end - start).days + 1
    dates = [
        d
        for d in (start + timedelta(days=n) for n in range(span))
        if d.isoformat() not in saved
    ]
    new = 0
    missing: list[date] = []
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        with puzzles_path.open("a", encoding="utf-8") as handle:
            for done, (day, puzzle) in enumerate(zip(dates, pool.map(fetch, dates)), 1):
                if puzzle is None:
                    missing.append(day)
                else:
                    handle.write(json.dumps(puzzle, separators=(",", ":")) + "\n")
                    handle.flush()
                    new += 1
                if done % 100 == 0 or done == len(dates):
                    print(f"  {done}/{len(dates)}  {day}")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        _finalize(puzzles_path, words_path)
    return new, missing


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Return command-line arguments parsed with `argparse`."""
    parser = argparse.ArgumentParser(
        description="Download every NYT Spelling Bee puzzle into a local archive."
    )
    parser.add_argument("--start", type=date.fromisoformat, default=FIRST_PUZZLE,
                        help="first date, YYYY-MM-DD (default: 2018-05-06)")
    parser.add_argument("--end", type=date.fromisoformat, default=None,
                        help="last date, YYYY-MM-DD (default: today)")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR,
                        help=f"archive folder (default: {DEFAULT_DIR})")
    parser.add_argument("--workers", type=int, default=4,
                        help="simultaneous requests (default: 4)")
    args = parser.parse_args(argv)
    args.end = args.end or date.today()
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.start > args.end:
        parser.error("--start must not be after --end")
    return args


def main(argv: list[str] | None = None) -> int:
    """Run the archiver and print a summary."""
    args = _parse_args(argv)
    try:
        new, missing = update_archive(args.dir, args.start, args.end, args.workers)
        puzzles = load_archive(args.dir / "puzzles.jsonl")
    except ArchiveError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print("Progress was saved; re-run the same command to resume.", file=sys.stderr)
        return 1

    words_path = args.dir / "words.txt"
    word_count = (
        len(words_path.read_text(encoding="utf-8").split()) if words_path.exists() else 0
    )
    print(f"New puzzles fetched: {new}")
    if puzzles:
        print(f"Total puzzles: {len(puzzles)} ({min(puzzles)} to {max(puzzles)})")
    print(f"Unique words: {word_count}")
    print(f"Puzzles: {args.dir / 'puzzles.jsonl'}")
    print(f"Words:   {words_path}")
    if missing:
        shown = ", ".join(d.isoformat() for d in missing[:10])
        more = ", ..." if len(missing) > 10 else ""
        print(f"No puzzle on {len(missing)} date(s) in range: {shown}{more}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
