import chess
import pytest

from alexandrite import net


def test_material_matches_the_engine():
    from alexandrite import engine
    assert net.VALUES == tuple(engine.VALUE[t] for t in chess.PIECE_TYPES)


def test_features_see_the_board_from_the_side_to_move():
    b = chess.Board("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
    assert sorted(net.features(b)) == sorted(net.features(b.mirror()))
    assert len(net.features(chess.Board())) == 32


@pytest.mark.skipif(not net.WEIGHTS.exists(), reason="no trained weights")
def test_net_counts_material():
    n = net.Net.load()
    up_a_queen = chess.Board("rnb1kbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    assert n(up_a_queen) > 7  # the learned part must not talk the fixed queen down
    assert n(up_a_queen.mirror()) > 7
    assert abs(n(chess.Board())) < 1
    for fen in (chess.STARTING_FEN, "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2NP1/PP3PBP/R1BQ1RK1 w - - 0 9"):
        b = chess.Board(fen)
        assert abs(n(b) - n(b.mirror())) < 1e-4
