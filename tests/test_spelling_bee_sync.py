"""Tests for syncing the Spelling Bee dictionary with the archive (offline)."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import spelling_bee_sync as sync


def P(day_iso, center, outer, answers, pangrams=()):
    return {
        "id": 1, "center_letter": center, "outer_letters": outer,
        "pangrams": list(pangrams), "answers": list(answers),
        "print_date": day_iso, "editor": "Sam Ezersky",
    }


BASE = P("2018-05-09", "w", "ahorty", ["arrow", "worth"], ["throwaway"])
LATER = P("2020-01-01", "w", "ahorty", ["arrow"], ["throwaway"])
OTHER = P("2021-01-01", "a", "bcdefg", ["abbe"])


class PlanChangesTests(unittest.TestCase):
    def test_basic(self):
        dictionary = {"arrow", "arrowy", "hoary", "wash", "way"}
        self.assertEqual(sync.plan_changes([BASE], dictionary),
                         ({"worth", "throwaway"}, {"arrowy"}))

    def test_accepted_then_rejected(self):
        self.assertEqual(sync.plan_changes([BASE, LATER], set())[0], {"arrow", "throwaway"})
        self.assertEqual(sync.plan_changes([BASE, LATER], {"worth"})[1], {"worth"})

    def test_rejected_then_accepted(self):
        early = P("2018-05-09", "w", "ahorty", ["arrow"], ["throwaway"])
        late = P("2020-01-01", "w", "ahorty", ["arrow", "worth"], ["throwaway"])
        self.assertNotIn("worth", sync.plan_changes([early, late], {"worth"})[1])
        self.assertIn("worth", sync.plan_changes([early, late], set())[0])

    def test_ineligible_later_puzzle_keeps_verdict(self):
        self.assertEqual(sync.plan_changes([BASE, OTHER], {"arrow", "arrowy"}),
                         ({"worth", "throwaway", "abbe"}, {"arrowy"}))

    def test_order_independent(self):
        dictionary = {"worth", "arrowy"}
        self.assertEqual(sync.plan_changes([LATER, BASE], dictionary),
                         sync.plan_changes([BASE, LATER], dictionary))


class MainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.dir = root / "archive"
        self.dir.mkdir()
        self.dict = root / "words.txt"
        self.dict.write_text("arrow\narrowy\nhoary\nwash\n")
        self.write_puzzles([BASE])
        out = patch("sys.stdout", new_callable=io.StringIO)
        self.out = out.start()
        self.addCleanup(out.stop)

    def write_puzzles(self, puzzles):
        text = "".join(json.dumps(p) + "\n" for p in puzzles)
        (self.dir / "puzzles.jsonl").write_text(text)

    def run_main(self, *extra):
        return sync.main(["--dir", str(self.dir), "--dict", str(self.dict),
                          "--offline", *extra])

    def backups(self):
        return list(self.dict.parent.glob("words.txt.bak-*"))

    def test_dry_run(self):
        before = self.dict.read_bytes()
        self.assertEqual(self.run_main("--dry-run"), 0)
        self.assertEqual(self.dict.read_bytes(), before)
        self.assertEqual((self.dir / "sync-additions.txt").read_text(),
                         "throwaway\nworth\n")
        self.assertEqual((self.dir / "sync-removals.txt").read_text(), "arrowy\n")
        self.assertIn("Dry run", self.out.getvalue())

    def test_yes_applies_once(self):
        old = self.dict.read_text()
        self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(self.dict.read_text().split(),
                         ["arrow", "hoary", "throwaway", "wash", "worth"])
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(self.backups()[0].read_text(), old)
        self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(len(self.backups()), 1)
        self.assertIn("already matches", self.out.getvalue())

    def test_confirmation(self):
        before = self.dict.read_text()
        with patch("builtins.input", return_value="n"):
            self.assertEqual(self.run_main(), 1)
        self.assertEqual(self.dict.read_text(), before)
        with patch("builtins.input", return_value="y"):
            self.assertEqual(self.run_main(), 0)
        self.assertIn("worth", self.dict.read_text().split())

    def test_offline_without_archive(self):
        (self.dir / "puzzles.jsonl").unlink()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_main("--yes"), 1)

    def test_download_step(self):
        argv = ["--dir", str(self.dir), "--dict", str(self.dict), "--dry-run"]
        with patch.object(sync.archive, "update_archive") as update:
            self.assertEqual(sync.main(argv), 0)
        update.assert_called_once_with(
            self.dir, sync.archive.FIRST_PUZZLE, date.today())
        before = self.dict.read_text()
        with patch.object(sync.archive, "update_archive",
                          side_effect=sync.archive.ArchiveError("boom")), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(sync.main(argv[:-1] + ["--yes"]), 1)
        self.assertEqual(self.dict.read_text(), before)

    def test_since(self):
        self.write_puzzles([BASE, P("2019-01-01", "a", "bcdefg", ["abbe"])])
        self.assertEqual(self.run_main("--dry-run", "--since", "2019-01-01"), 0)
        self.assertEqual((self.dir / "sync-additions.txt").read_text(), "abbe\n")
        self.assertEqual((self.dir / "sync-removals.txt").read_text(), "")


if __name__ == "__main__":
    unittest.main()
