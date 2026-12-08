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


def test_a_cut_off_search_leaves_the_board_alone():
    b = chess.Board()
    fen = b.fen()
    engine.scores(b, list(b.legal_moves), 8, nodes=200)
    assert b.fen() == fen and not b.move_stack


def test_the_node_budget_makes_the_search_repeatable():
    b = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2NP1/PP3PBP/R1BQ1RK1 w - - 0 9")
    runs = [engine.scores(b, list(b.legal_moves), 6, 6, True, 2_000) for _ in range(2)]
    assert runs[0] == runs[1]


def test_repetition_scores_zero():
    b = chess.Board("7k/8/8/8/8/8/R7/4K3 w - - 0 1")
    b.push_san("Ra3")
    b.push_san("Kh7")
    b.push_san("Ra2")
    b.push_san("Kh8")
    s = engine.scores(b, list(b.legal_moves), 2)
    rep = chess.Move.from_uci("a2a3")
    other = chess.Move.from_uci("e1f2")
    assert s[rep] == 0.0
    assert s[other] > 4.0


def test_transposition_table_preserves_best_moves():
    positions = [
        chess.Board("6k1/5ppp/8/8/8/8/1Q6/1R4K1 w - - 0 1"),
        chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1"),
        chess.Board("8/4P3/8/8/8/8/k7/4K3 w - - 0 1"),
    ]
    for b in positions:
        moves = list(b.legal_moves)
        s_tt = engine.scores(b, moves, 3, use_tt=True)
        s_nott = engine.scores(b, moves, 3, use_tt=False)
        assert max(s_tt, key=s_tt.get) == max(s_nott, key=s_nott.get)


def test_passed_pawn_scores_higher_on_6th_than_3rd():
    b_6th = chess.Board("8/8/4P3/8/8/8/k7/4K3 w - - 0 1")
    b_3rd = chess.Board("8/8/8/8/8/4P3/k7/4K3 w - - 0 1")
    assert engine.handwritten(b_6th) > engine.handwritten(b_3rd)


def test_doubled_pawn_scores_lower():
    b_normal = chess.Board("4k3/8/8/8/8/5P2/6PP/4K3 w - - 0 1")
    b_doubled = chess.Board("4k3/8/8/8/8/5P2/5P1P/4K3 w - - 0 1")
    assert engine.handwritten(b_doubled) < engine.handwritten(b_normal)


def test_shielded_king_scores_higher_than_exposed():
    b_shielded = chess.Board("r2q1rk1/5ppp/8/8/8/8/5PPP/R2Q1RK1 w - - 0 1")
    b_exposed = chess.Board("r2q1rk1/5ppp/8/8/8/8/PPP5/R2Q1RK1 w - - 0 1")
    assert engine.handwritten(b_shielded) > engine.handwritten(b_exposed)


def test_evaluate_symmetry():
    fens = [
        chess.STARTING_FEN,
        "r1bqkb1r/pppp1ppp/2n5/4p3/2B1n3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 5",
        "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2NP1/PP3PBP/R1BQ1RK1 w - - 0 9",
        "8/5pk1/4p1p1/8/3P4/4K3/8/8 w - - 0 40",
    ]
    for fen in fens:
        b = chess.Board(fen)
        assert abs(engine.evaluate(b) - engine.evaluate(b.mirror())) < 1e-6



def test_leaves_see_mate_and_stalemate():
    b = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    s = engine.scores(b, list(b.legal_moves), 1, settle=False)
    assert max(s, key=s.get) == chess.Move.from_uci("a1a8")  # even a careless glance sees mate in one
    b = chess.Board("7k/8/6Q1/8/8/8/8/6K1 w - - 0 1")
    stalemate = chess.Move.from_uci("g6f7")
    assert engine.scores(b, [stalemate], 1)[stalemate] == 0.0  # not a winning queen


def test_mate_beats_the_50_move_rule():
    b = chess.Board("7k/Q7/6K1/8/8/8/8/8 w - - 100 80")  # the mover can still mate instead of claiming
    assert engine.position(b, 2) >= engine.MATE
    b = chess.Board("6k1/5ppp/8/8/8/8/1Q6/1R4K1 w - - 99 1")  # the mating move is the 100th halfmove
    s = engine.scores(b, list(b.legal_moves), 3)
    assert max(s.values()) >= engine.MATE


def test_an_unfinished_pass_is_thrown_away():
    b = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2NP1/PP3PBP/R1BQ1RK1 w - - 0 9")
    s = engine.scores(b, list(b.legal_moves), 8, breadth=8, nodes=50)  # 50 nodes die inside the 2-ply pass
    assert max(s, key=s.get) == chess.Move.from_uci("f3e5")  # the 1-ply choice, not the unsearched c4c5
