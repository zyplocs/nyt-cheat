"""Tests for the Wordle word list downloader (offline)."""

import contextlib
import io
import itertools
import string
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import wordle_words as ww


def make_words(count: int) -> list[str]:
    """Return `count` distinct lowercase five-letter words."""
    combos = itertools.product(string.ascii_lowercase, repeat=5)
    return ["".join(c) for c in itertools.islice(combos, count)]


def script_with(words: list[str]) -> str:
    items = ",".join(f'"{w}"' for w in words)
    return f"var a=1;foo([{items}]);bar()"


A = "https://www.nytimes.com/games-assets/v2/a.js"
B = "https://www.nytimes.com/games-assets/v2/b.js"
C = "https://www.nytimes.com/games-assets/v2/c.js"


class ParsingTests(unittest.TestCase):
    def test_find_script_urls(self):
        html = (f'<script src="{A}"></script><script src="{B}"></script>'
                f'<script src="{A}"></script>'
                '<script src="https://example.com/games-assets/v2/x.js"></script>'
                '<script src="https://www.nytimes.com/other/y.js"></script>')
        self.assertEqual(ww.find_script_urls(html), [A, B])

    def test_extract_words(self):
        words = make_words(1001)
        self.assertEqual(ww.extract_words(script_with(words)), words)

    def test_extract_short_array_is_none(self):
        self.assertIsNone(ww.extract_words(script_with(make_words(50))))


class FetchWordsTests(unittest.TestCase):
    def stub(self, pages, requested):
        def fetch(url):
            requested.append(url)
            return pages[url]
        return fetch

    def test_stops_after_list(self):
        words = make_words(1001)
        pages = {
            ww.WORDLE_URL: f"{A} {B} {C}",
            A: "nothing", B: script_with(words), C: script_with(words),
        }
        requested = []
        with patch.object(ww, "MIN_WORDS", 1000):
            self.assertEqual(ww.fetch_words(self.stub(pages, requested)), words)
        self.assertEqual(requested, [ww.WORDLE_URL, A, B])

    def test_errors(self):
        cases = {
            "no scripts": {ww.WORDLE_URL: "<html></html>"},
            "no list": {ww.WORDLE_URL: A, A: "nothing"},
            "too short": {ww.WORDLE_URL: A, A: script_with(make_words(1001))},
        }
        for name, pages in cases.items():
            with self.subTest(name), patch.object(ww, "MIN_WORDS", 2000):
                with self.assertRaises(ww.WordleListError):
                    ww.fetch_words(self.stub(pages, []))


class MainTests(unittest.TestCase):
    def test_writes_in_order(self):
        words = ["zzzzz", "aaaaa", "mmmmm"]
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ww, "fetch_words", return_value=words), \
                contextlib.redirect_stdout(io.StringIO()):
            out = Path(tmp) / "w.txt"
            self.assertEqual(ww.main(["-o", str(out)]), 0)
            self.assertEqual(out.read_text().split(), words)

    def test_error_returns_one(self):
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ww, "fetch_words", side_effect=ww.WordleListError("bad")), \
                contextlib.redirect_stderr(err):
            out = Path(tmp) / "w.txt"
            self.assertEqual(ww.main(["-o", str(out)]), 1)
            self.assertFalse(out.exists())
        self.assertIn("Error: bad", err.getvalue())


if __name__ == "__main__":
    unittest.main()
