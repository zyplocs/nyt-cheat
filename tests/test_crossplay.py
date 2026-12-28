"""Tests for the Crossplay move finder and swap simulation."""

import contextlib
import io
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from crossplay import cli
from crossplay.board import parse_board
from crossplay.moves import Move, apply_move, find_moves
from crossplay.rules import BLANK, CENTER, TILE_COUNTS
from crossplay.swaps import best_scores_by_tiles, compare_swaps, unseen_tiles
from crossplay.words import DEFAULT_WORD_LIST, REMOVED_WORDS, load_words

EMPTY_BOARD = '...............\n' * 15

OPENING = """
...............
...............
K..............
L..CLONES......
U.TO.GEnII.....
G.YA.H.........
EXES.a.........
D..T.MANEB.....
.........R.....
.........E.....
.........E.....
...............
...............
...............
...............
"""

FINAL = """
.COS...........
.H......V...A..
KA......I...P..
LO.CLONES..TO..
U.TO.GEnII.OD..
G.YA.H..T..F...
EXES.a.....FIZ.
D..T.MANEB.I...
.........R.E...
....WAGONERs...
.....MON.E.....
...WRITS.DIVA..
...Y.......E...
...N....HURL...
...S.EQUATED...
"""

BARE_WORDS = {'BARE', 'AB', 'PA', 'TOR', 'ODE'}


class MoveFinderTests(unittest.TestCase):
    """Check slot finding, scoring, and blank placement on real positions."""

    def setUp(self):
        self.opening = parse_board(OPENING)
        self.final = parse_board(FINAL)

    def top(self, board, rack, words, **kwargs):
        return find_moves(board, rack, words, **kwargs)[0]

    def test_sweep_through_board_tile(self):
        """Play all seven tiles through a tile on the board with a blank."""
        move = self.top(self.opening, 'GOWNAR?', {'WAGONER', 'WAGONERS'})
        self.assertEqual(move, Move(67, 'WAGON(E)Rs', 9, 4, True, 'WAGONR?'))

    def test_sweep_bonus_is_configurable(self):
        """Apply the requested bonus for playing all seven tiles."""
        move = self.top(self.opening, 'GOWNAR?', {'WAGONER', 'WAGONERS'}, sweep=50)
        self.assertEqual(move.score, 77)

    def test_parallel_sweep_needs_valid_cross_word(self):
        """Allow a play beside a tile only when the cross word is valid."""
        move = self.top(self.opening, 'GOWNAR?', {'WAGONER', 'WAGONERS', 'BREER'})
        self.assertEqual(move, Move(84, 'WAGONeR', 11, 3, True, 'WAGON?R'))

    def test_blank_takes_the_cheapest_square(self):
        """Keep the real tile on the premium square when a blank duplicates it."""
        moves = find_moves(self.opening, 'GOWNAR?', {'WAGGONER'})
        self.assertEqual((moves[0].score, moves[0].word), (62, 'WAGgON(E)R'))
        self.assertIn((54, 'WAgGON(E)R'), [(m.score, m.word) for m in moves])

    def test_cross_words_score_with_premiums(self):
        """Add every cross word and reuse a new tile's premium square in it."""
        move = self.top(self.final, 'EARRBIA', BARE_WORDS)
        self.assertEqual(move, Move(35, 'BARE', 1, 13, False, 'BARE'))

    def test_rack_limits_plays(self):
        """Reject words the rack cannot spell, and accept lowercase racks."""
        self.assertEqual(
            [m.word for m in find_moves(self.final, 'EARRIIA', BARE_WORDS)],
            ['(O)(D)E', '(P)A', '(T)(O)R'],
        )
        self.assertEqual(find_moves(self.final, 'ZZZ', BARE_WORDS), [])
        self.assertEqual(self.top(self.final, 'earrbia', BARE_WORDS).score, 35)

    def test_first_play_covers_the_center(self):
        """Place the first word of a game across or down the center square."""
        moves = find_moves(parse_board(EMPTY_BOARD), 'BARE', {'BARE'})
        self.assertEqual([m.score for m in moves], [11, 11, 8, 8, 8, 8, 8, 8])
        self.assertEqual(moves[0], Move(11, 'BARE', 5, 7, False, 'BARE'))
        self.assertEqual(moves[1], Move(11, 'BARE', 7, 5, True, 'BARE'))
        for move in moves:
            with self.subTest(move=move):
                line, start = (move.row, move.col) if move.across else (move.col, move.row)
                self.assertEqual(line, CENTER)
                self.assertTrue(start <= CENTER < start + 4)

    def test_apply_move_fills_only_empty_squares(self):
        """Lay a move's new tiles without disturbing tiles already there."""
        move = self.top(self.opening, 'GOWNAR?', {'WAGONER', 'WAGONERS'})
        board = apply_move(self.opening, move)
        self.assertEqual(board[9], '....WAGONERs...')
        self.assertEqual(board[:9] + board[10:], self.opening[:9] + self.opening[10:])

    def test_parse_board_rejects_bad_grids(self):
        """Require 15 rows of 15 letters or empty squares."""
        for text in ('', OPENING + '...............', OPENING.replace('K', '7', 1),
                     OPENING.replace('K..', 'K.', 1)):
            with self.subTest(text=text[:20]), self.assertRaises(ValueError):
                parse_board(text)

    def test_parse_board_rejects_too_many_blanks(self):
        """Refuse more lowercase letters than the game has blanks."""
        self.assertEqual(sum(ch.islower() for ch in FINAL), TILE_COUNTS[BLANK])
        parse_board(FINAL)
        with self.assertRaisesRegex(ValueError, '4 lowercase letters'):
            parse_board(FINAL.replace('K', 'k', 1))
        with self.assertRaisesRegex(ValueError, 'uppercase'):
            parse_board(FINAL.lower())


class WordListTests(unittest.TestCase):
    """Check word list parsing and the words Crossplay removes."""

    def test_load_words(self):
        """Read plain and annotated lists, skipping comments and non-words."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'words.txt'
            path.write_text('# header\naa lava [n]\nBare\n\nx\nco-op\n  ode \n')
            self.assertEqual(load_words(path), {'AA', 'BARE', 'ODE'})
            with self.assertRaises(SystemExit):
                load_words(Path(directory) / 'missing')

    def test_load_words_drops_removed_words(self):
        """Leave out the words Crossplay removed from the NASPA list."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'words.txt'
            path.write_text(
                'VELCRO a trademark [n VELCROS]\n'
                'realtors\n'
                'TASER to stun [v TASERED, TASERING, TASERS]\n'
                'DUMPSTER a trademark [n DUMPSTERS]\n'
                'XEROXED <xerox=v> [v]\n'
            )
            self.assertEqual(load_words(path), {'DUMPSTER', 'XEROXED'})

    def test_removed_words_file(self):
        """Ship the 182 removed words, one per line under a comment header."""
        lines = REMOVED_WORDS.read_text().splitlines()
        removed = [line for line in lines if not line.startswith('#')]
        self.assertEqual(len(removed), 182)
        self.assertEqual(len(set(removed)), 182)
        self.assertTrue(all(word.isalpha() and word.isupper() for word in removed))

    @unittest.skipUnless(DEFAULT_WORD_LIST.exists(), 'NWL2023.txt is not downloaded')
    def test_default_word_list(self):
        """Rebuild the Crossplay list: NWL2023 minus the removed words."""
        words = load_words()
        self.assertEqual(len(words), 196_419)
        self.assertLessEqual(
            {'KLUGED', 'MANEB', 'SI', 'YA', 'WAGONERS', 'QI', 'DUMPSTER', 'XEROX'}, words,
        )
        self.assertTrue(words.isdisjoint({'REALTOR', 'TASER', 'VELCRO', 'BREER', 'A'}))


class SwapSimulationTests(unittest.TestCase):
    """Check the lookup table and the play-versus-exchange comparison."""

    def setUp(self):
        self.final = parse_board(FINAL)

    def test_table_matches_move_finder(self):
        """Key the best score for a set of tiles by its sorted letters."""
        table = best_scores_by_tiles(self.final, BARE_WORDS)
        self.assertEqual(table['ABER'], 35)

    def test_unseen_tiles(self):
        """Count the bag minus the tiles on the board and rack, without blanks."""
        unseen = Counter(unseen_tiles(parse_board(EMPTY_BOARD), 'eee?'))
        self.assertEqual(unseen['E'], TILE_COUNTS['E'] - 3)
        self.assertEqual(sum(unseen.values()), 94)
        self.assertNotIn('?', unseen)
        unseen = Counter(unseen_tiles(parse_board(OPENING), 'GOWNAR?'))
        self.assertEqual((unseen['K'], unseen['N'], unseen['A']), (0, 2, 6))

    def test_compare_swaps(self):
        """Rank plays and exchanges by points now plus the next turn's average."""
        outlooks = compare_swaps(
            self.final, 'EARRBIA', BARE_WORDS, plays=1, samples=20, seed=1,
        )
        self.assertEqual(outlooks, sorted(outlooks, reverse=True))
        plays = [o for o in outlooks if o.action.startswith('play')]
        swaps = [o for o in outlooks if o.action.startswith('swap')]
        self.assertEqual([(o.action, o.keep, o.now) for o in plays], [('play BARE', 'AIR', 35)])
        self.assertGreaterEqual(plays[0].total, 35)
        self.assertEqual({o.now for o in swaps}, {0})
        self.assertIn(('swap AABEIRR', ''), [(o.action, o.keep) for o in swaps])
        self.assertEqual(
            next(o.next_turn for o in swaps if o.keep == 'ABER'), 35,
        )
        self.assertEqual(
            outlooks,
            compare_swaps(
                self.final, 'EARRBIA', BARE_WORDS, plays=1, samples=20, seed=1,
            ),
        )

    def test_compare_swaps_rejects_blanks(self):
        """Refuse racks with blanks, which the simulation does not model."""
        with self.assertRaises(ValueError):
            compare_swaps(self.final, 'EARRBI?', BARE_WORDS, samples=1)


class CrossplayMainTests(unittest.TestCase):
    """Check CLI output and input validation."""

    def run_main(self, *args):
        stdout = io.StringIO()
        with patch.object(cli.sys, 'argv', ['crossplay', *args]), \
                contextlib.redirect_stdout(stdout):
            cli.main()
        return stdout.getvalue()

    def test_main(self):
        """Print ranked plays, a no-play message, or the swap comparison."""
        with tempfile.TemporaryDirectory() as directory:
            board = Path(directory) / 'board.txt'
            words = Path(directory) / 'words.txt'
            board.write_text(FINAL)
            words.write_text('\n'.join(BARE_WORDS))
            self.assertEqual(
                self.run_main(str(board), 'EARRBIA', '-d', str(words), '-n', '1'),
                '  35  BARE                     row 2, col 14 down  (4 tiles)\n',
            )
            self.assertEqual(
                self.run_main(str(board), 'ZZZ', '-d', str(words)),
                'No legal plays found.\n',
            )
            output = self.run_main(
                str(board), 'EARRBIA', '-d', str(words),
                '--swap', '--samples', '20', '--seed', '1', '-n', '2',
            )
            self.assertEqual(len(output.splitlines()), 8)
            self.assertIn('play BARE', output)
            self.assertIn('swap ', output)

    def test_main_sweep_bonus(self):
        """Score a sweep with the default bonus or the one given with --bonus."""
        with tempfile.TemporaryDirectory() as directory:
            board = Path(directory) / 'board.txt'
            words = Path(directory) / 'words.txt'
            board.write_text(OPENING)
            words.write_text('WAGONERS\n')
            for extra, score in ([], '67'), (['-b', '50'], '77'):
                with self.subTest(extra=extra):
                    output = self.run_main(
                        str(board), 'GOWNAR?', '-d', str(words), '-n', '1', *extra,
                    )
                    self.assertEqual(output.split()[:2], [score, 'WAGON(E)Rs'])

    def test_main_errors(self):
        """Reject bad racks, boards, dictionaries, and blanks with --swap."""
        with tempfile.TemporaryDirectory() as directory:
            board = Path(directory) / 'board.txt'
            bad_board = Path(directory) / 'bad.txt'
            lower_board = Path(directory) / 'lower.txt'
            words = Path(directory) / 'words.txt'
            board.write_text(FINAL)
            bad_board.write_text('...\n')
            lower_board.write_text(FINAL.lower())
            words.write_text('bare\n')
            cases = [
                [str(board), 'EARRBIA1', '-d', str(words)],
                [str(board), 'EARRBIAAA', '-d', str(words)],
                [str(bad_board), 'EARRBIA', '-d', str(words)],
                [str(lower_board), 'EARRBIA', '-d', str(words)],
                [str(Path(directory) / 'missing'), 'EARRBIA', '-d', str(words)],
                [str(board), 'EARRBIA', '-d', str(Path(directory) / 'missing')],
                [str(board), 'EARRBI?', '-d', str(words), '--swap'],
            ]
            for args in cases:
                with self.subTest(args=args[1:]), self.assertRaises(SystemExit) as raised:
                    self.run_main(*args)
                self.assertIsInstance(raised.exception.code, str)


if __name__ == '__main__':
    unittest.main()
