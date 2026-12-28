"""Download the list of guesses NYT Wordle accepts from the game's own code."""
import argparse
import re
import sys
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

WORDLE_URL = "https://www.nytimes.com/games/wordle/index.html"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "wordle-words.txt"
MIN_WORDS = 10_000

SCRIPT_URL = re.compile(r"https://www\.nytimes\.com/games-assets/v2/[\w./-]+\.js")
WORD_ARRAY = re.compile(r'\[(?:"[a-z]{5}",){1000,}"[a-z]{5}"\]')


class WordleListError(RuntimeError):
    """Raised when the Wordle word list cannot be downloaded or found."""


def fetch_text(url: str) -> str:
    """Return the body of `url` as text."""
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise WordleListError(f"could not download {url}: {exc}") from exc


def find_script_urls(html: str) -> list[str]:
    """Return the game script URLs in `html`, de-duplicated, in page order."""
    return list(dict.fromkeys(SCRIPT_URL.findall(html)))


def extract_words(script: str) -> list[str] | None:
    """Return the words of the first long five-letter array in `script`, in order."""
    match = WORD_ARRAY.search(script)
    return re.findall(r"[a-z]{5}", match.group()) if match else None


def fetch_words(fetch: Callable[[str], str] = fetch_text) -> list[str]:
    """Download Wordle's page and scripts and return its accepted guesses."""
    urls = find_script_urls(fetch(WORDLE_URL))
    if not urls:
        raise WordleListError(f"no game scripts found at {WORDLE_URL}")
    for url in urls:
        try:
            words = extract_words(fetch(url))
        except WordleListError:
            continue
        if words is not None:
            break
    else:
        raise WordleListError(
            "no script contains a word list; NYT may have changed how Wordle "
            "ships its word list"
        )
    if len(set(words)) != len(words) or len(words) < MIN_WORDS:
        raise WordleListError(
            f"unexpected word list ({len(words)} words, duplicates or too few)"
        )
    return words


def main(argv: list[str] | None = None) -> int:
    """Download the list and write it, one word per line, in NYT's order."""
    parser = argparse.ArgumentParser(
        description="Download the list of guesses NYT Wordle accepts."
    )
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                        help=f"output file (default: {DEFAULT_OUTPUT})")
    args = parser.parse_args(argv)
    try:
        words = fetch_words()
    except WordleListError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    tmp = args.output.with_name(args.output.name + ".tmp")
    tmp.write_text("".join(word + "\n" for word in words), encoding="utf-8")
    tmp.replace(args.output)
    print(f"Saved {len(words)} words to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
