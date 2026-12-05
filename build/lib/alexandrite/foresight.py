"""How far the bot sees, by Elo. Every number in PROFILE is a starting guess to calibrate.

The engine (engine.py) does the looking. This file sets how far (horizon), how wide (breadth),
which moves the bot even notices, and how often it spots a pattern. A bot at horizon 1 cannot
see its queen being taken next move.
"""
from dataclasses import dataclass

import chess

from .tactics import VAL, hanging

# elo: (horizon plies, breadth, recognition, safety check, candidates examined, temperature)
PROFILE = {
    100: (2, 3, 0.00, 0.80, 8, 1.27),
    400: (2, 4, 0.10, 1.00, 10, 0.29),
    800: (3, 4, 0.20, 1.00, 14, 0.24),
    1200: (3, 5, 0.40, 1.00, 18, 0.24),
    1600: (5, 10, 0.40, 1.00, 60, 0.07),
    2000: (5, 10, 0.50, 1.00, 60, 0.07),
    2400: (6, 10, 0.95, 1.00, 60, 0.07),
    3000: (8, 10, 1.00, 1.00, 60, 0.05),
}


@dataclass(frozen=True)
class Profile:
    horizon: int
    breadth: int
    recognition: float  # chance a quiet tactic (depth > 1) is noticed
    safety_check: float  # chance the bot checks the move does not hang a piece
    candidates: int
    temperature: float


def profile(elo):
    keys = sorted(PROFILE)
    elo = min(max(elo, keys[0]), keys[-1])
    hi = next(k for k in keys if k >= elo)
    lo = max(k for k in keys if k <= elo)
    t = 0 if hi == lo else (elo - lo) / (hi - lo)
    v = [a + t * (b - a) for a, b in zip(PROFILE[lo], PROFILE[hi])]
    return Profile(round(v[0]), round(v[1]), v[2], v[3], round(v[4]), v[5])


def salient(board, rng=None, prior=None):
    """Legal moves in the order a human notices them: captures, checks, saving a piece, the rest.
    With `prior` (habit log-odds per move, habits.py), moves inside each group are ordered by how
    likely a person is to play them, with a little noise, instead of at random."""
    loose = set(hanging(board, board.turn))

    def key(m):
        if board.is_capture(m):
            victim = board.piece_at(m.to_square)
            v = VAL[victim.piece_type] if victim else 1
            return -100 - 10 * v + VAL[board.piece_type_at(m.from_square)]
        if m.promotion:
            return -60
        if board.gives_check(m):
            return -50
        if m.from_square in loose:
            return -30
        return 0

    moves = list(board.legal_moves)
    if prior:
        noise = {m: (rng.gauss(0, 0.5) if rng else 0.0) for m in moves}
        return sorted(moves, key=lambda m: (key(m), -(prior[m] + noise[m])))
    if rng:
        rng.shuffle(moves)  # quiet moves tie at 0, so their order is random
    return sorted(moves, key=key)


def noticed(rng, prof, tactic):
    """Does the bot spot this tactic? Immediate ones always. A mate has to be calculated, so it needs
    the horizon. Forks, pins and discoveries are shapes people recognise, so they need recognition."""
    if tactic.depth <= 1:
        return True
    if tactic.kind == "mate" and tactic.depth > prof.horizon:
        return False
    return rng.random() < prof.recognition
