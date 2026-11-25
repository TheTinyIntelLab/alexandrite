"""A learned evaluation: material counted with fixed piece values, plus a small net (768
piece-square inputs, 512 hidden units) for everything positional.

The net was trained only on who went on to win real games (see train_net.py), never on
Stockfish's scores, so it is Alexandrite's own judgement. Its output is log-odds of the side to
move scoring the game, turned into pawns with Lichess's win% curve read backwards. Material stays
fixed so a queen is still worth 9 pawns: grandmaster games almost never show a quiet position a
whole queen down, so the net alone could not learn that.
"""
from pathlib import Path

import chess
import numpy as np

WEIGHTS = Path(__file__).with_name("net.npz")
INPUTS, PAD = 768, 768  # PAD points at an all-zero row, so feature lists can be padded to one length
PAWNS_PER_LOGIT = 1 / 0.368  # Lichess: win% = 1 / (1 + exp(-0.368 * pawns))
VALUES = (1.0, 3.2, 3.3, 5.0, 9.0, 0.0)  # pawn to king, the same as engine.VALUE
MATERIAL = np.array([v * s for s in (1, -1) for v in VALUES for _ in range(64)] + [0.0], np.float32)


def features(board):
    """Input indices seen from the side to move: its own pieces first, the board flipped for black."""
    us, flip = board.turn, 0 if board.turn else 56
    out = []
    for side, base in ((us, 0), (not us, 384)):
        for t in range(1, 7):
            off = base + (t - 1) * 64
            out.extend(off + (sq ^ flip) for sq in chess.scan_forward(board.pieces_mask(t, side)))
    return out


class Net:
    def __init__(self, w1, b1, w2, b2):
        self.w1 = np.vstack([w1[:INPUTS], np.zeros((1, w1.shape[1]), w1.dtype)])
        self.b1, self.w2, self.b2 = b1, w2, float(b2)

    @classmethod
    def load(cls, path=WEIGHTS):
        with np.load(path) as f:
            return cls(*(f[k].astype(np.float32) for k in ("w1", "b1", "w2", "b2")))

    def __call__(self, board):
        """Score in pawns for the side to move."""
        f = features(board)
        h = np.clip(self.w1[f].sum(0) + self.b1, 0.0, 1.0)
        return float(MATERIAL[f].sum()) + (float(h @ self.w2) + self.b2) * PAWNS_PER_LOGIT

    def logit(self, board):
        return self(board) / PAWNS_PER_LOGIT
