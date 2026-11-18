import chess

from alexandrite.tactics import back_rank_weak, hanging, mate_in, tactics_by_move


def kinds(fen, uci):
    board = chess.Board(fen)
    return {t.kind for t in tactics_by_move(board).get(chess.Move.from_uci(uci), [])}


def test_hanging_queen_and_safe_queen():
    b = chess.Board("4k3/8/8/3p4/4Q3/8/8/4K3 w - - 0 1")
    b.push_san("Qe5")
    assert hanging(b, chess.WHITE) == []
    b = chess.Board("4k3/8/2p5/8/3Q4/8/8/4K3 b - - 0 1")
    b.push_san("c5")
    assert hanging(b, chess.WHITE) == [chess.D4]


def test_cheaper_attacker_beats_a_defender():
    b = chess.Board("4k3/8/4p3/3R4/8/8/3R4/4K3 w - - 0 1")  # pawn e6 attacks d5, rook d2 defends
    assert chess.D5 in hanging(b, chess.WHITE)


def test_mate_in_one():
    b = chess.Board("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    assert mate_in(b, 1) == chess.Move.from_uci("a1a8")
    b = chess.Board("6rk/6pp/8/6N1/8/8/8/1Q4K1 w - - 0 1")  # smothered: Nf7#
    assert mate_in(b, 1) == chess.Move.from_uci("g5f7")


def test_mate_in_two_is_not_seen_at_one():
    b = chess.Board("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1")
    assert mate_in(b, 1) is None
    assert mate_in(b, 2) == chess.Move.from_uci("d2h6")
    assert {t.depth for t in tactics_by_move(b)[chess.Move.from_uci("d2h6")]} == {3}


def test_fork_pin_discovered():
    assert "fork" in kinds("r3k3/8/4N3/8/8/8/8/4K3 w - - 0 1", "e6c7")
    assert "pin" in kinds("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5")
    assert "discovered" in kinds("4q1k1/8/8/8/4B3/8/8/4R1K1 w - - 0 1", "e4d5")


def test_back_rank():
    assert back_rank_weak(chess.Board("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"), chess.BLACK)
    assert not back_rank_weak(chess.Board("6k1/5p1p/8/8/8/8/8/R3K3 w - - 0 1"), chess.BLACK)
