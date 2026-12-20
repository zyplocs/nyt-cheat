"""Word list loading for Crossplay, which plays by the NASPA Word List 2023."""
import sys
from pathlib import Path
from typing import Iterable

_FOLDER = Path(__file__).resolve().parent
DEFAULT_WORD_LIST = _FOLDER / "NWL2023.txt"
REMOVED_WORDS = _FOLDER / "removed_words.txt"
WORD_LIST_URL = (
    "https://raw.githubusercontent.com/scrabblewords/scrabblewords"
    "/main/words/North-American/NWL2023.txt"
)


def _read_words(path: Path) -> set[str]:
    """Return the first token of each line, uppercased, skipping `#` lines."""
    with path.open("r", encoding="utf-8") as f:
        tokens = (
            line.split()[0] for line in f
            if line.strip() and not line.startswith("#")
        )
        return {
            token.upper() for token in tokens
            if token.isascii() and token.isalpha() and len(token) > 1
        }


def load_words(dict_path: Path = DEFAULT_WORD_LIST) -> set[str]:
    """
    Load the Crossplay word list and return it as an uppercase set.

    The first token of each line is the word, so lists that append a
    definition to each word also load. Lines starting with `#` are skipped.

    Crossplay accepts NWL2023 minus the words in `removed_words.txt`, so
    those are taken out of whichever list is loaded.
    """
    try:
        return _read_words(dict_path) - _read_words(REMOVED_WORDS)
    except FileNotFoundError as exc:
        hint = (
            f"\nDownload it with:\n  curl -o {dict_path} {WORD_LIST_URL}"
            if dict_path == DEFAULT_WORD_LIST else ""
        )
        sys.exit(f"Dictionary file not found: {dict_path}\n{exc}{hint}")


def index_by_length(words: Iterable[str]) -> dict[int, str]:
    """Group words by length into newline-joined strings for regex scans."""
    groups: dict[int, list[str]] = {}
    for word in words:
        groups.setdefault(len(word), []).append(word)
    return {length: "\n".join(sorted(group)) for length, group in groups.items()}
