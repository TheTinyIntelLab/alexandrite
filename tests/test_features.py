import chess

from alexandrite.features import NAMES, all_features


def feats(fen, uci, **kw):
    f = all_features(chess.Board(fen), **kw)[chess.Move.from_uci(uci)]
    return dict(zip(NAMES, f))


def test_capture_gains_material():
    f = feats("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5")
    assert f["material"] == 1


def test_hanging_the_queen_hurts_safety_and_saving_it_helps():
    fen = "4k3/8/2p5/8/3Q4/8/8/4K3 w - - 0 1"  # pawn c6 does not attack d4 yet
    assert feats(fen, "d4d5")["safety"] < 0  # c6 pawn attacks d5
    fen = "4k3/8/8/2p5/3Q4/8/8/4K3 w - - 0 1"  # pawn c5 attacks d4
    assert feats(fen, "d4e4")["safety"] > 0


def test_tactic_is_invisible_beyond_the_horizon():
    fen = "r3k3/8/4N3/8/8/8/8/4K3 w - - 0 1"
    assert feats(fen, "e6c7")["tactic"] > 0  # fork pays off 3 plies out
    assert feats(fen, "e6c7", sees=lambda t: t.depth <= 2)["tactic"] == 0


def test_mate_in_one_dominates():
    f = feats("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", "a1a8")
    assert f["tactic"] >= 20


def test_vector_has_one_value_per_name():
    for v in all_features(chess.Board()).values():
        assert len(v) == len(NAMES)



def test_only_even_or_better_captures_count_as_trades():
    fen = "4k3/8/3p4/4n3/2N5/8/8/4QK2 w - - 0 1"  # a knight on e5, defended by the d6 pawn
    assert feats(fen, "c4e5")["simplify"] == 3  # knight for knight is a trade
    assert feats(fen, "e1e5")["simplify"] == 0  # queen for knight is a grab
