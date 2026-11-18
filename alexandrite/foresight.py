"""How far the bot sees, by Elo. Every number in PROFILE is a starting guess to calibrate.

Lookahead is a small, human-like search: few moves per node, captures and checks first,
material only. A bot at depth 1 cannot see its queen being taken next move.
"""
import random
from dataclasses import dataclass

import chess

from .tactics import VAL, hanging

# elo: (horizon plies, breadth, recognition, safety check, candidates examined, temperature)
PROFILE = {
    100: (1, 3, 0.00, 0.35, 8, 2.0),
    400: (1, 4, 0.10, 0.55, 10, 1.2),
    800: (2, 4, 0.20, 0.75, 14, 0.7),
    1200: (3, 5, 0.40, 0.88, 18, 0.45),
    1600: (4, 5, 0.60, 0.95, 24, 0.30),
    2000: (5, 6, 0.80, 0.98, 30, 0.20),
    2400: (6, 7, 0.95, 1.00, 40, 0.10),
    3000: (8, 8, 1.00, 1.00, 60, 0.05),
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


def material(board):
    """Material balance from the side to move's view."""
    total = 0
    for p in board.piece_map().values():
        if p.piece_type != chess.KING:
            total += VAL[p.piece_type] if p.color == board.turn else -VAL[p.piece_type]
    return total


def salient(board, rng=None):
    """Legal moves in the order a human notices them: captures, checks, saving a piece, the rest."""
    loose = set(hanging(board, board.turn))

    def key(m):
        if board.is_capture(m):
            victim = board.piece_at(m.to_square)
            v = VAL[victim.piece_type] if victim else 1
            return -100 - 10 * v + VAL[board.piece_type_at(m.from_square)]
        if board.gives_check(m):
            return -50
        if m.from_square in loose:
            return -30
        return 0

    moves = list(board.legal_moves)
    if rng:
        rng.shuffle(moves)  # quiet moves tie at 0, so their order is random
    return sorted(moves, key=key)


def _settle(board, alpha, beta, plies):
    """Captures only, so a leaf does not stop halfway through a trade. Stand-pat is always allowed."""
    stand = material(board)
    if plies == 0 or stand >= beta:
        return stand
    alpha = max(alpha, stand)
    for m in salient(board):
        if not board.is_capture(m):
            break
        board.push(m)
        alpha = max(alpha, -_settle(board, -beta, -alpha, plies - 1))
        board.pop()
        if alpha >= beta:
            break
    return alpha


def _negamax(board, depth, alpha, beta, breadth, settle=False):
    if depth == 0:
        if not any(board.legal_moves):
            return -1000 if board.is_check() else 0
        return _settle(board, alpha, beta, 2) if settle else material(board)
    moves = salient(board)
    if not moves:
        return -1000 - depth if board.is_check() else 0
    best = -10_000
    for m in moves[:breadth]:
        board.push(m)
        v = -_negamax(board, depth - 1, -beta, -alpha, breadth, settle)
        board.pop()
        best = max(best, v)
        alpha = max(alpha, v)
        if alpha >= beta:
            break
    return best


def lookahead(board, move, horizon, breadth):
    """Material change for the mover after `horizon` plies, counting the move itself as ply 1.
    From 3 plies up the leaf settles captures; below that the bot is greedy and stops mid-trade."""
    start = material(board)
    board.push(move)
    v = -_negamax(board, horizon - 1, -10_000, 10_000, breadth, horizon >= 3)
    board.pop()
    return v - start


def outlook(board, plies, breadth, settle):
    """Material the side to move expects to hold after `plies` plies of its own search."""
    return _negamax(board, plies, -10_000, 10_000, breadth, settle)


def noticed(rng, prof, tactic):
    """Does the bot spot this tactic? Immediate ones always, quiet ones by recognition, none beyond the horizon."""
    if tactic.depth > prof.horizon:
        return False
    return tactic.depth <= 1 or rng.random() < prof.recognition
