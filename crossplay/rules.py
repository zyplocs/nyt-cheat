"""Board layout, tile values, and tile counts for NYT Crossplay."""

SIZE = 15
CENTER = SIZE // 2
RACK_SIZE = 7
SWEEP_BONUS = 40
EMPTY = "."
BLANK = "?"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Premium squares: T/D triple/double a word, t/d triple/double a letter.
_PREMIUM_HALF = [
    "t..T...d...T..t",
    ".D....t.t....D.",
    "....d.....d....",
    "T..d...D...d..T",
    "..d..t...t..d..",
    "....t..d..t....",
    ".t...........t.",
    "d..D.d...d.D..d",
]
PREMIUMS = _PREMIUM_HALF + _PREMIUM_HALF[-2::-1]
LETTER_MULTIPLIERS = {"d": 2, "t": 3}
WORD_MULTIPLIERS = {"D": 2, "T": 3}

TILE_VALUES = dict(
    A=1, B=4, C=3, D=2, E=1, F=4, G=4, H=3, I=1, J=10, K=6, L=2, M=3,
    N=1, O=1, P=3, Q=10, R=1, S=1, T=1, U=2, V=6, W=5, X=8, Y=4, Z=10,
)

# The bag holds 100 tiles.
TILE_COUNTS = dict(
    A=9, B=2, C=2, D=4, E=12, F=2, G=3, H=3, I=8, J=1, K=1, L=4, M=2,
    N=5, O=8, P=2, Q=1, R=6, S=5, T=6, U=3, V=2, W=2, X=1, Y=2, Z=1,
) | {BLANK: 3}
