# NYT Games Cheats

This repository contains small Python helpers for finding candidate words for NYT Wordle, Spelling Bee, and Crossplay.

Wordle and Spelling Bee use the word list at `english-words/words_alpha.txt`; Wordle swaps in NYT's own list for five-letter words once you download it (see [NYT word list](#nyt-word-list)). Crossplay uses its own list (see [Crossplay](#crossplay)). The terminal interfaces are `curses`-based modules.

## Requirements

Use Python 3.10+.

If the word list is missing after cloning the repository, initialize the submodule:

```sh
git submodule update --init --recursive
```

## Wordle

Run the command-line Wordle helper with constraints for word length, fixed positions, included letters, and excluded letters.

```sh
python wordle.py --length 5 --position 0:t --include ar --exclude seb
```

Run the terminal interface with:

```sh
python tui_wordle.py
```

### NYT word list

`python wordle_words.py` downloads the list of guesses Wordle accepts (about 14,850 words) from NYT's game code into `wordle-words.txt`, which is git-ignored. Once it exists, `wordle.py` and `tui_wordle.py` use it for five-letter words and fall back to `english-words/words_alpha.txt` for other lengths or when it is absent. Re-run the command to refresh it. It is the list of accepted guesses, which is wider than the set of words NYT picks as answers.

## Spelling Bee

Run the command-line Spelling Bee helper with the allowed letters and the required center letter.

```sh
python spelling_bee.py ahyblti y
```

Run the terminal interface with:

```sh
python tui_spelling_bee.py
```

### Official answer archive

NYT serves each day's official puzzle (letters, pangrams, answers) at a public address. Running `python spelling_bee_archive.py` downloads every puzzle from 6 May 2018 to today into `spelling-bee-archive/`: `puzzles.jsonl` (one puzzle per line) and `words.txt` (every word that has ever been an answer, pangrams included).

The first run makes about 3,100 small requests, four at a time. Later runs fetch only the days not yet saved, and an interrupted run resumes where it stopped. Use `--start`, `--end`, and `--workers` to change the date range and the number of simultaneous requests.

Use the archive as the solver's dictionary:

```sh
python spelling_bee.py ahyblti y -d spelling-bee-archive/words.txt
```

The list has two limits. It holds only words that have appeared in a puzzle so far, so a brand-new answer will be missing. It also includes words NYT accepted in the past but has since stopped accepting.

The folder is git-ignored.

### Syncing the dictionary with the archive

`python spelling_bee_sync.py` first downloads any days missing from the archive, then compares every puzzle with `english-words/words_alpha.txt`. It previews the words to add and remove and asks before changing the file; a backup is made next to it.

A word that fits a puzzle's letters (four or more letters, includes the center letter, uses only the seven letters) but was not an answer is removed. An answer missing from the dictionary is added. When days disagree, the most recent day wins. Words that have never fitted any puzzle are left alone.

Use `--dry-run` to preview only, `--offline` to skip the download, and `--yes` to apply without asking. The full lists are written to `spelling-bee-archive/sync-additions.txt` and `sync-removals.txt`. The comparison starts from 9 May 2018 because the three earlier days used a looser word list; `--since` changes this.

## Crossplay

Crossplay plays by the NASPA Word List 2023, which is not part of this repository.
Download it once into the `crossplay` folder:

```sh
curl -o crossplay/NWL2023.txt https://raw.githubusercontent.com/scrabblewords/scrabblewords/main/words/North-American/NWL2023.txt
```

Rank every legal play for a board and rack (`?` is a blank):

```sh
python -m crossplay board.txt 'GOWNAR?'
```

`board.txt` holds 15 rows of 15 characters: `.` for an empty square, an uppercase
letter for a tile, and a lowercase letter for a blank already played. The game has
only three blanks, so a board with more than three lowercase letters is rejected.

```text
L..CLONES......
U.TO.GEnII.....
```

Plays print as `67  WAGON(E)Rs  row 10, col 5 across`: letters in parentheses are
already on the board, a lowercase letter is your blank, and rows and columns count
from 1 at the top left.

Add `--swap` to compare the top plays against exchanging tiles:

```sh
python -m crossplay board.txt HVIRTIU --swap
```

The code is split by job:

| Module | Contents |
| --- | --- |
| `rules.py` | Bonus squares, tile values, tile counts, and the 40-point sweep bonus |
| `words.py` | Word list loading |
| `board.py` | Board parsing and the search for squares where a play could go |
| `moves.py` | Finding and scoring plays |
| `swaps.py` | The play-versus-exchange simulation |
| `cli.py` | The command line |

How it works:

- **Search.** For every row and column, `board.py` lists each run of squares a play
  could fill and works out which letters each empty square accepts from the tiles
  perpendicular to it. `moves.py` then scans the word list with one regex per run
  and tries each blank on every square it could cover.
- **Scoring.** Bonus squares count only for new tiles, cross words are added, and
  playing all seven tiles earns the sweep bonus (change it with `--bonus`).
- **Word list.** Crossplay accepts NWL2023 minus 182 words, mostly trademarks such
  as REALTOR and TASER. Those are listed in `crossplay/removed_words.txt`, taken from
  [Brent Sleeper's comparison](https://www.brentsleeper.com/2026/03/11/nyt-games-crossplay-scrabble-dictionary.html)
  of the app's word list with NWL2023 in March 2026, and are dropped on loading. That
  leaves the app's 196,419 words. Use `-d` for a different list; plain
  one-word-per-line lists work.
- **Swap comparison.** Each option is worth its points now plus the average best
  score next turn over `--samples` simulated draws from the tiles not yet seen. It
  ignores the opponent's reply, never draws a blank, and rejects racks that hold
  one. Treat small differences as noise.

## Notes

To update the dictionary from a complete copied Spelling Bee answer table (macOS only):

```sh
python -m prune.clipboard
```

Include the word-length column and `pangram` label when copying. The command infers
the puzzle letters, previews additions and removals, and asks before applying them.
It creates a backup automatically. Use `--dry-run` for a preview only. See
[the pruning guide](prune/how2.md) for details.

These scripts are generally local tools, with a few exceptions.
