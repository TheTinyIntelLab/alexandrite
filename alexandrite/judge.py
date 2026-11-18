"""Stockfish as a judge. The bot never calls this to pick a move; it only grades games and anchors strength.

    with Judge() as j:
        j.review(["f2f3", "e7e5", "g2g4", "d8h4"])
"""
import math
import os
from pathlib import Path

import chess
import chess.engine

DEFAULT = Path(__file__).resolve().parents[1] / ".engines/stockfish/stockfish-linux-x86-64-universal"
# win% points lost: lichess uses 10 / 20 / 30 for inaccuracy / mistake / blunder
LABELS = ((30, "blunder"), (20, "mistake"), (10, "inaccuracy"))


def win_pct(cp):
    """Centipawns (mover's view) to a 0-100 win chance. Lichess's curve."""
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def label(loss):
    return next((name for floor, name in LABELS if loss >= floor), "good")


class Judge:
    def __init__(self, path=None, depth=12):
        self.path = path or os.environ.get("STOCKFISH") or DEFAULT
        self.depth = depth
        self.engine = None

    def __enter__(self):
        self.engine = chess.engine.SimpleEngine.popen_uci(str(self.path))
        return self

    def __exit__(self, *exc):
        self.engine.quit()

    def cp(self, board):
        """Score for the side to move."""
        info = self.engine.analyse(board, chess.engine.Limit(depth=self.depth))
        return info["score"].pov(board.turn).score(mate_score=10_000)

    def review(self, uci_moves, start=None):
        """One dict per move: ply, san, win% lost, label. Loss is from the mover's own view."""
        board = start.copy() if start else chess.Board()
        out = []
        for ply, uci in enumerate(uci_moves, 1):
            before = win_pct(self.cp(board))
            move = chess.Move.from_uci(uci)
            san = board.san(move)
            board.push(move)
            after = 100 - win_pct(self.cp(board)) if not board.is_game_over() else (
                100.0 if board.is_checkmate() else 50.0
            )
            loss = max(0.0, before - after)
            out.append({"ply": ply, "san": san, "loss": round(loss, 1), "label": label(loss)})
        return out
