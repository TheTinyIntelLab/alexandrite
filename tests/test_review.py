import chess
import pytest

from alexandrite import review


def test_each_folder_of_games_is_its_own_collection(tmp_path):
    (tmp_path / "a.pgn").write_text('[White "x"]\n[Black "y"]\n[Result "1-0"]\n\n1. e4 { conf +0.10 nerv 0.20 risk 0.30 resp 0.40 } e5 1-0\n\n'
                                    '[White "p"]\n[Black "q"]\n[Result "*"]\n\n1. d4 *\n')
    games = [g for g in review.load([tmp_path]) if g["collection"] == tmp_path.name]
    assert [g["sans"] for g in games] == [["e4", "e5"], ["d4"]]
    assert games[0]["comments"][0].startswith("conf +0.10") and games[0]["moves"] == ["e2e4", "e7e5"]
    names = {g["collection"] for g in review.load()}
    assert {"Band matches", "Bands against Stockfish"} <= names


def test_position_follows_a_line_and_rejects_illegal_moves():
    game = {"start": chess.STARTING_FEN}
    v = review.position(game, ["e2e4", "e7e5", "g1f3"], 2, False, "g1")
    assert v["sans"] == ["e4", "e5", "Nf3"] and "g1f3" in v["legal"] and v["fen"].startswith("rnbqkbnr/pppp1ppp")
    assert "<svg" in v["svg"] and v["status"] == "White to move"
    with pytest.raises(ValueError):
        review.position(game, ["e2e5"], 1, False, None)


def test_grades_follow_the_lichess_lines():
    assert review.grade(0, True) == "Best"
    assert review.grade(1, False) == "Excellent" and review.grade(5, False) == "Good"
    assert review.grade(12, False) == "Inaccuracy" and review.grade(25, False) == "Mistake"
    assert review.grade(35, False) == "Blunder"
    assert review.grade(0, True, brilliant=True) == "Brilliant" and review.grade(0, True, only=True) == "Great"
    assert review.grade(40, False, forced=True) == "Forced"
    assert review.grade(10, False, brilliant=True) == "Inaccuracy"  # a sacrifice that loses isn't brilliant


def test_a_sacrifice_gives_up_material():
    b = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 2 3")
    assert review.sacrifice(b, chess.Move.from_uci("c4f7"))  # Bxf7+, the bishop for a pawn
    assert not review.sacrifice(b, chess.Move.from_uci("b1c3"))
    assert not review.sacrifice(b, chess.Move.from_uci("e1g1"))


@pytest.mark.skipif(review.find_stockfish() is None, reason="needs Stockfish")
def test_stockfish_rates_a_quick_mate():
    game = {"start": chess.STARTING_FEN, "moves": ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"]}
    engine = review.Engine(review.find_stockfish())
    try:
        r = engine.rate(game, depth=10)
    finally:
        engine.close()
    labels = [m["label"] for m in r["moves"]]
    assert labels[5] == "Blunder" and r["moves"][5]["loss"] > 30  # 3...Nf6?? allows mate
    assert labels[6] == "Best"  # 4.Qxf7#
    assert r["summary"]["black"]["counts"]["Blunder"] == 1
