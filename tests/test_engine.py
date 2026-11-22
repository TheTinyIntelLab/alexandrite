import chess

from alexandrite import engine


def test_mate_scores_and_finds_mate_in_two():
    assert engine.position(chess.Board("4k3/4Q3/3P4/8/8/8/8/4K3 b - - 0 1"), 0) <= -engine.MATE
    b = chess.Board("6k1/5ppp/8/8/8/8/1Q6/1R4K1 w - - 0 1")  # Qb8+ Qxb8... or Rb8+ then mate
    s = engine.scores(b, list(b.legal_moves), 3)
    assert max(s.values()) >= engine.MATE


def test_promotion_is_seen_with_a_narrow_search():
    b = chess.Board("8/4P3/8/8/8/8/k7/4K3 w - - 0 1")
    s = engine.scores(b, list(b.legal_moves), 2, breadth=3)
    assert max(s, key=s.get) == chess.Move.from_uci("e7e8q")


def test_judge_grades_a_blunder_worse_than_a_good_move():
    b = chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1")
    assert engine.judge(b, chess.Move.from_uci("d2d5"), 2) > 7
    assert engine.judge(b, chess.Move.from_uci("d2d3"), 2) < 1


def test_a_timed_out_search_leaves_the_board_alone():
    b = chess.Board()
    fen = b.fen()
    engine.scores(b, list(b.legal_moves), 8, seconds=0.01)
    assert b.fen() == fen and not b.move_stack
