import io

import chess

from alexandrite.play import match, uci_loop


def test_uci_returns_a_legal_move():
    out = io.StringIO()
    uci_loop(io.StringIO("uci\nisready\nsetoption name UCI_Elo value 400\nposition startpos moves e2e4\ngo\nquit\n"), out)
    lines = out.getvalue().split("\n")
    assert "uciok" in lines and "readyok" in lines
    board = chess.Board()
    board.push_uci("e2e4")
    best = next(l for l in lines if l.startswith("bestmove")).split()[1]
    assert chess.Move.from_uci(best) in board.legal_moves


def test_stronger_band_beats_a_random_mover():
    assert match(800, 0, 4) >= 0.75
