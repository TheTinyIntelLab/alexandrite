"""Which moves a person notices first: a small learned prior over legal moves.

A linear score per move from simple, human-readable facts about it (which piece moves, from where to
where, captures, checks, recaptures, rescuing or leaving a loose piece, ...), fitted to the moves real
people played (train_habits.py). It is trained only on human moves, never on engine output.
The bot uses it two ways: to order the candidate moves it even considers (instead of shuffling the
quiet ones), and as a habit term added to its softmax next to the search score and the mood-bent
personality terms. A higher band leans on it less.
"""
from pathlib import Path

import chess
import numpy as np

from .tactics import VAL, hanging

WEIGHTS = Path(__file__).with_name("habits.npz")
PIECES = 6
# feature layout
F_FROM = 0                      # piece x from-square (mover's view): 384
F_TO = F_FROM + 384             # piece x to-square: 384
F_CAPT = F_TO + 384             # victim type x mover type: 36
F_TO_ELO = F_CAPT + 36          # piece x to-square, scaled by rating: 384
F_FROM_EG = F_TO_ELO + 384      # piece x to-square, scaled by how much of an endgame it is: 384
F_FLAGS = F_FROM_EG + 384       # assorted flags below
FLAGS = ("check", "promo_q", "promo_under", "castle", "recapture", "rescue", "to_attacked", "to_pawn_attacked",
         "to_defended", "backward", "hang_after", "capture_free", "capture_up", "capture_down", "develop",
         "king_move_mg", "pawn_push2", "push_passed", "attack_new", "en_prise_value", "elo_capture",
         "elo_check", "elo_backward", "elo_hang_after", "elo_rescue", "elo_to_attacked", "elo_capture_free")
N = F_FLAGS + len(FLAGS)
FI = {n: F_FLAGS + i for i, n in enumerate(FLAGS)}


def _rel(sq, color):
    return sq if color else chess.square_mirror(sq)


def move_features(board, elo=1500):
    """{move: sparse list of (index, value)} for every legal move."""
    me = board.turn
    loose = set(hanging(board, me))
    last_to = board.peek().to_square if board.move_stack else None
    e = (elo - 1500) / 500
    mg = min(24, chess.popcount(board.knights | board.bishops) + 2 * chess.popcount(board.rooks)
             + 4 * chess.popcount(board.queens)) / 24
    out = {}
    for m in board.legal_moves:
        pt = board.piece_type_at(m.from_square)
        f, t = _rel(m.from_square, me), _rel(m.to_square, me)
        feats = [(F_FROM + (pt - 1) * 64 + f, 1.0), (F_TO + (pt - 1) * 64 + t, 1.0)]
        if e:
            feats.append((F_TO_ELO + (pt - 1) * 64 + t, e))
        if mg < 1:
            feats.append((F_FROM_EG + (pt - 1) * 64 + t, 1.0 - mg))
        flags = {}
        cap = board.is_capture(m)
        if cap:
            victim = board.piece_type_at(m.to_square) or chess.PAWN
            feats.append((F_CAPT + (victim - 1) * 6 + (pt - 1), 1.0))
            defended = board.is_attacked_by(not me, m.to_square)
            if not defended:
                flags["capture_free"] = 1
            elif VAL[victim] > VAL[pt]:
                flags["capture_up"] = 1
            elif VAL[victim] < VAL[pt]:
                flags["capture_down"] = 1
            if m.to_square == last_to:
                flags["recapture"] = 1
        if m.promotion:
            flags["promo_q" if m.promotion == chess.QUEEN else "promo_under"] = 1
        if board.is_castling(m):
            flags["castle"] = 1
        if m.from_square in loose:
            flags["rescue"] = 1
        if board.is_attacked_by(not me, m.to_square):
            flags["to_attacked"] = 1
        if chess.BB_PAWN_ATTACKS[me][m.to_square] & board.pieces_mask(chess.PAWN, not me):
            flags["to_pawn_attacked"] = 1
        if board.is_attacked_by(me, m.to_square):
            flags["to_defended"] = 1
        if chess.square_rank(t) < chess.square_rank(f):
            flags["backward"] = 1
        if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(f) == 0:
            flags["develop"] = 1
        if pt == chess.KING and not board.is_castling(m):
            flags["king_move_mg"] = mg
        if pt == chess.PAWN and abs(m.to_square - m.from_square) == 16:
            flags["pawn_push2"] = 1
        check = board.gives_check(m)
        if check:
            flags["check"] = 1
        before = len(hanging(board, not me))
        board.push(m)
        mine_loose = hanging(board, me)
        if mine_loose:
            flags["hang_after"] = 1
            flags["en_prise_value"] = max(VAL[board.piece_type_at(s)] for s in mine_loose) / 9
        theirs = len(hanging(board, not me))  # careful: after push it's their move, hanging() takes colour
        if theirs > before:
            flags["attack_new"] = 1
        board.pop()
        if pt == chess.PAWN:
            from .engine import PASSED_MASKS
            if not (board.pieces_mask(chess.PAWN, not me) & PASSED_MASKS[me][m.from_square]):
                flags["push_passed"] = 1
        for k in ("capture", "check", "backward", "hang_after", "rescue", "to_attacked", "capture_free"):
            base = (1 if cap else 0) if k == "capture" else flags.get(k, 0)
            if base:
                flags["elo_" + k] = base * e
        feats.extend((FI[k], float(v)) for k, v in flags.items() if v)
        out[m] = feats
    return out


class Habits:
    def __init__(self, w):
        self.w = w

    @classmethod
    def load(cls, path=WEIGHTS):
        with np.load(path) as f:
            return cls(f["w"].astype(np.float64))

    def logits(self, board, elo=1500):
        """{move: log-odds a person of `elo` plays it, up to a constant}."""
        w = self.w
        return {m: sum(w[i] * v for i, v in fs) for m, fs in move_features(board, elo).items()}


_LOADED = None


def get():
    global _LOADED
    if _LOADED is None and WEIGHTS.exists():
        _LOADED = Habits.load()
    return _LOADED
