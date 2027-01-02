"""Tests for the Spelling Bee answer archiver (offline)."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import MagicMock, patch

import spelling_bee_archive as archive


def puzzle(day: date, answers: list[str], pangrams: list[str] | None = None) -> dict:
    """Return an endpoint-shaped puzzle dict."""
    return {
        "id": day.toordinal(),
        "center_letter": "w",
        "outer_letters": "ahorty",
        "pangrams": answers[:1] if pangrams is None else pangrams,
        "answers": answers,
        "print_date": day.isoformat(),
        "editor": "Sam Ezersky",
    }


def response(body: dict) -> MagicMock:
    """Return a urlopen result usable as a context manager."""
    mock = MagicMock()
    mock.__enter__.return_value.read.return_value = json.dumps(body).encode()
    return mock


def http_error(code: int) -> HTTPError:
    return HTTPError("http://x", code, "err", {}, None)


DAY = date(2018, 5, 9)


class FetchPuzzleTests(unittest.TestCase):
    def test_returns_parsed_body(self):
        body = puzzle(DAY, ["throwaway", "arrow"])
        with patch.object(archive, "urlopen", return_value=response(body)) as opener:
            self.assertEqual(archive.fetch_puzzle(DAY), body)
        self.assertIn("2018-05-09", opener.call_args.args[0].full_url)

    def test_404_returns_none_without_retry(self):
        with patch.object(archive, "urlopen", side_effect=http_error(404)) as opener:
            self.assertIsNone(archive.fetch_puzzle(DAY))
        self.assertEqual(opener.call_count, 1)

    def test_retries_after_503(self):
        body = puzzle(DAY, ["arrow"])
        with patch.object(archive, "urlopen",
                          side_effect=[http_error(503), response(body)]) as opener, \
                patch.object(archive.time, "sleep") as sleep:
            self.assertEqual(archive.fetch_puzzle(DAY), body)
        self.assertEqual(opener.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_gives_up_after_attempts(self):
        with patch.object(archive, "urlopen", side_effect=URLError("down")) as opener, \
                patch.object(archive.time, "sleep"):
            with self.assertRaises(archive.ArchiveError):
                archive.fetch_puzzle(DAY)
        self.assertEqual(opener.call_count, archive.ATTEMPTS)

    def test_403_fails_immediately(self):
        with patch.object(archive, "urlopen", side_effect=http_error(403)) as opener:
            with self.assertRaisesRegex(archive.ArchiveError, "403"):
                archive.fetch_puzzle(DAY)
        self.assertEqual(opener.call_count, 1)

    def test_rejects_bad_bodies(self):
        no_pangrams = puzzle(DAY, ["arrow"])
        del no_pangrams["pangrams"]
        bad = [puzzle(date(2018, 5, 10), ["arrow"]), puzzle(DAY, []), no_pangrams]
        for body in bad:
            with self.subTest(body=body), \
                    patch.object(archive, "urlopen", return_value=response(body)):
                with self.assertRaises(archive.ArchiveError):
                    archive.fetch_puzzle(DAY)


def stub_fetch(missing=(), calls=None):
    def fetch(day):
        if calls is not None:
            calls.append(day)
        if day in missing:
            return None
        return puzzle(day, [f"Word{day.day}", "Shared"])
    return fetch


class UpdateArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "archive"
        out = patch("sys.stdout", new_callable=io.StringIO)
        out.start()
        self.addCleanup(out.stop)

    def lines(self):
        text = (self.folder / "puzzles.jsonl").read_text()
        return [json.loads(line) for line in text.splitlines()]

    def test_fetch_and_words(self):
        gap = date(2018, 5, 7)
        new, missing = archive.update_archive(
            self.folder, date(2018, 5, 6), date(2018, 5, 9),
            fetch=stub_fetch(missing={gap}))
        self.assertEqual((new, missing), (3, [gap]))
        self.assertEqual([p["print_date"] for p in self.lines()],
                         ["2018-05-06", "2018-05-08", "2018-05-09"])
        words = (self.folder / "words.txt").read_text().split()
        self.assertEqual(words, ["shared", "word6", "word8", "word9"])

    def test_words_include_pangrams(self):
        """NYT keeps pangrams out of `answers`, so merge both into the list."""
        archive.update_archive(
            self.folder, DAY, DAY,
            fetch=lambda day: puzzle(day, ["arrow", "worth"], ["Throwaway"]))
        words = (self.folder / "words.txt").read_text().split()
        self.assertEqual(words, ["arrow", "throwaway", "worth"])

    def test_resume_after_truncated_line(self):
        """Drop a line cut off by a crash before appending new puzzles."""
        self.folder.mkdir()
        first = json.dumps(puzzle(date(2018, 5, 6), ["arrow"]))
        (self.folder / "puzzles.jsonl").write_text(first + '\n{"print_da')
        archive.update_archive(self.folder, date(2018, 5, 6), date(2018, 5, 8),
                               fetch=stub_fetch())
        self.assertEqual([p["print_date"] for p in self.lines()],
                         ["2018-05-06", "2018-05-07", "2018-05-08"])

    def test_resume_fetches_only_missing(self):
        archive.update_archive(self.folder, date(2018, 5, 7), date(2018, 5, 8),
                               fetch=stub_fetch())
        calls = []
        archive.update_archive(self.folder, date(2018, 5, 6), date(2018, 5, 9),
                               fetch=stub_fetch(calls=calls))
        self.assertEqual(sorted(calls), [date(2018, 5, 6), date(2018, 5, 9)])
        self.assertEqual([p["print_date"] for p in self.lines()],
                         ["2018-05-06", "2018-05-07", "2018-05-08", "2018-05-09"])

    def test_failure_keeps_progress(self):
        inner = stub_fetch()

        def fetch(day):
            if day == date(2018, 5, 8):
                raise archive.ArchiveError("boom")
            return inner(day)

        with self.assertRaises(archive.ArchiveError):
            archive.update_archive(self.folder, date(2018, 5, 6), date(2018, 5, 9),
                                   workers=1, fetch=fetch)
        self.assertEqual(len(self.lines()), 2)
        self.assertEqual((self.folder / "words.txt").read_text().split(),
                         ["shared", "word6", "word7"])


class LoadArchiveTests(unittest.TestCase):
    def write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "puzzles.jsonl"
        path.write_text(text)
        return path

    def test_missing_file(self):
        self.assertEqual(archive.load_archive(Path("/nonexistent/p.jsonl")), {})

    def test_drops_truncated_final_line(self):
        good = json.dumps(puzzle(DAY, ["arrow"]))
        path = self.write(good + "\n\n" + '{"print_da')
        self.assertEqual(list(archive.load_archive(path)), ["2018-05-09"])

    def test_malformed_middle_line_raises(self):
        good = json.dumps(puzzle(DAY, ["arrow"]))
        path = self.write(good + "\nnot json\n" + good + "\n")
        with self.assertRaisesRegex(archive.ArchiveError, "line 2"):
            archive.load_archive(path)


class MainTests(unittest.TestCase):
    def test_start_after_end_exits(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            archive.main(["--start", "2018-05-10", "--end", "2018-05-09"])

    def test_archive_error_returns_one(self):
        err = io.StringIO()
        with patch.object(archive, "update_archive",
                          side_effect=archive.ArchiveError("boom")), \
                contextlib.redirect_stderr(err):
            self.assertEqual(archive.main(["--end", "2018-05-09"]), 1)
        self.assertIn("Error: boom", err.getvalue())


if __name__ == "__main__":
    unittest.main()
