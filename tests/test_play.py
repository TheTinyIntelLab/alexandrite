import io

import chess
import pytest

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


def test_a_chess_program_can_drive_it_without_any_flags():
    """Started through a pipe with no arguments, as chess GUIs do, it speaks UCI to a strict client."""
    import sys

    import chess.engine

    with chess.engine.SimpleEngine.popen_uci([sys.executable, "-m", "alexandrite"]) as engine:
        assert engine.id["name"] == "Alexandrite"
        assert engine.options["UCI_Elo"].max == 3000 and "UCI_LimitStrength" in engine.options
        engine.configure({"UCI_LimitStrength": True, "UCI_Elo": 400})
        board = chess.Board()
        for _ in range(4):
            board.push(engine.play(board, chess.engine.Limit(time=1)).move)
        with engine.analysis(board) as analysis:  # "go infinite": the move must wait for "stop"
            analysis.stop()
            assert analysis.wait().move in board.legal_moves


def test_uci_shrugs_off_bad_commands():
    out = io.StringIO()
    uci_loop(io.StringIO("setoption name UCI_Elo value lots\nposition fen not-a-fen\n"
                         "setoption name UCI_Elo value 99999\nposition startpos\ngo\nquit\n"), out)
    text = out.getvalue()
    assert text.count("info string") == 2 and "bestmove " in text


def test_terminal_asks_until_it_gets_a_rating():
    from alexandrite.__main__ import ask

    answers = iter(["abc", "5000", "1600"])
    assert ask("? ", 1200, lambda _: next(answers)) == 1600
    assert ask("? ", 1200, lambda _: "") == 1200


@pytest.mark.parametrize("argv", [["--elo"], ["--me"], ["--elo", "lots"], ["--elo", "1200", "--me", "x"]])
def test_a_missing_or_bad_rating_exits_with_one_line(argv):
    from alexandrite.__main__ import main

    with pytest.raises(SystemExit) as e:
        main(argv)
    assert "needs a rating" in e.value.code and "\n" not in e.value.code  # a message exits with status 1
