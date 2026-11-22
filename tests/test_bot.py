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


def test_own_hung_piece_lowers_confidence_at_every_band_tested():
    # Kd7 is the only legal move and Rxh8 takes the knight, so every band hangs it, seen or not
    for elo in (400, 800, 1200, 1600, 2400):
        b = chess.Board("2K1r2N/8/1k6/8/8/8/6r1/8 w - - 0 1")
        bot = Bot(elo, seed=0)
        b.push(bot.choose(b))
        b.push_uci("e8h8")
        bot.observe(b)
        assert bot.state.confidence < -0.2, elo
        assert bot.state.nervousness > 0.3, elo


def test_quiet_normal_move_barely_changes_bot_state():
    bot = Bot(1200, seed=1)
    b = chess.Board()
    m = bot.choose(b)
    b.push(m)
    b.push(chess.Move.from_uci("e7e5") if m != chess.Move.from_uci("e2e4") else chess.Move.from_uci("e7e6"))
    c_before = bot.state.confidence
    bot.observe(b)
    assert abs(bot.state.confidence - c_before) < 0.05
    assert abs(bot.state.nervousness - 0.2) < 0.05
