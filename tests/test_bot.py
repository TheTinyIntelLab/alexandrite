import chess

from alexandrite.bot import Bot
from alexandrite.foresight import lookahead, profile


def test_profile_grows_with_elo():
    lo, hi = profile(400), profile(2400)
    assert lo.horizon < hi.horizon and lo.recognition < hi.recognition and lo.temperature > hi.temperature
    assert profile(50) == profile(100) and profile(9999) == profile(3000)


def test_depth_one_misses_the_recapture():
    b = chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1")
    m = chess.Move.from_uci("d2d5")  # queen takes a pawn defended by c6
    assert lookahead(b, m, 1, 5) == 1
    assert lookahead(b, m, 2, 5) < 0


def test_every_level_finds_mate_in_one():
    b = chess.Board("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    for elo in (100, 800, 2000):
        assert Bot(elo, seed=1).choose(b) == chess.Move.from_uci("a1a8")


def test_strong_bot_does_not_take_the_poisoned_pawn():
    b = chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1")
    bad = chess.Move.from_uci("d2d5")
    assert all(Bot(2000, seed=s).choose(b) != bad for s in range(10))


def test_weak_bot_sometimes_does():
    b = chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1")
    bad = chess.Move.from_uci("d2d5")
    assert any(Bot(300, seed=s).choose(b) == bad for s in range(40))
