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


def test_uci_takes_the_opponent_rating_and_survives_a_finished_game():
    out = io.StringIO()
    uci_loop(io.StringIO("setoption name UCI_Opponent value GM 2500 human Bob\n"
                         "position fen 7k/5Q2/6K1/8/8/8/8/8 b - - 0 1\ngo\nquit\n"), out)
    assert "bestmove 0000" in out.getvalue()
