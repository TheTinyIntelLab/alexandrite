from dataclasses import replace

import chess

from alexandrite.bot import Bot
from alexandrite import engine
from alexandrite.foresight import profile


def test_profile_grows_with_elo():
    lo, hi = profile(400), profile(2400)
    assert lo.horizon < hi.horizon and lo.recognition < hi.recognition and lo.temperature > hi.temperature
    assert profile(50) == profile(100) and profile(9999) == profile(3000)


def test_depth_one_misses_the_recapture():
    b = chess.Board("4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1")
    m = chess.Move.from_uci("d2d5")  # queen takes a pawn defended by c6
    assert engine.scores(b, [m], 1, settle=False)[m] > engine.evaluate(b)  # the glance: a free pawn
    assert engine.scores(b, [m], 2, 5)[m] < engine.evaluate(b) - 7  # one ply more: the queen is lost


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
    # Qxd5 grabs a pawn but c6xd5 takes the queen. Careless bots play it; when they do, it must sting
    # right away, and the player's obvious recapture must not sting a second time. The tuned bands
    # rarely skip the safety check, so the test turns it off to get the blunder.
    fen, bad = "4k3/8/2p5/3p4/8/8/3Q4/4K3 w - - 0 1", chess.Move.from_uci("d2d5")
    for elo in (400, 800, 1200, 1600):
        for seed in range(400):
            b, bot = chess.Board(fen), Bot(elo, seed=seed)
            bot.base = replace(bot.base, safety_check=0.0)
            if bot.choose(b) == bad:
                break
        else:
            raise AssertionError(f"{elo} never blundered in 400 games")
        assert bot.state.confidence < -0.3 and bot.state.nervousness > 0.4, elo
        stung = bot.state.confidence
        b.push(bad)
        b.push_uci("c6d5")
        bot.observe(b)
        assert bot.state.confidence > stung - 0.15, elo


def test_sound_reply_barely_changes_bot_state():
    for seed in range(5):
        bot, b = Bot(1200, seed=seed), chess.Board()
        b.push(bot.choose(b))
        b.push_uci("g8f6")
        bot.observe(b)
        assert abs(bot.state.confidence) < 0.15 and abs(bot.state.nervousness - 0.2) < 0.1


def test_opponent_strength_sets_the_starting_mood():
    weak, strong = Bot(1200, seed=1, opponent_elo=600).state, Bot(1200, seed=1, opponent_elo=2200).state
    assert strong.respect > weak.respect and strong.nervousness > weak.nervousness
    assert strong.confidence < 0 < weak.confidence
    assert Bot(1200, seed=1).state.respect == 0.5  # unknown opponent: neutral


def test_band_without_moves_returns_none():
    assert Bot(400).choose(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")) is None


def test_the_reply_the_bot_expected_does_not_move_its_outlook():
    """No sawtooth: the side to move used to look half a pawn better, so every reply looked like a gift."""
    from alexandrite import engine

    for band in (800, 1200, 1600):
        bot, b = Bot(band, seed=1), chess.Board()
        b.push(bot.choose(b))
        replies = engine.scores(b, list(b.legal_moves), bot.judge_plies + 1)
        b.push(max(replies, key=replies.get))  # the reply the bot itself thinks is best
        assert abs(bot.look(b) - bot.after) < 0.05, band


def test_fractional_horizon_is_rolled_with_the_bots_own_dice():
    import random
    from alexandrite.state import State, bend
    from alexandrite.features import NAMES
    prof, _ = bend(profile(1600), [0.0] * len(NAMES), State(nervousness=0.5), 1600, NAMES)
    rolls = [int(prof.horizon) + (r.random() < prof.horizon % 1) for r in map(random.Random, range(200))]
    assert set(rolls) == {4, 5} and 0.2 < rolls.count(4) / 200 < 0.5  # 1.2 * 0.3 = 0.36 plies lost on average
    b = chess.Board()
    assert Bot(1600, seed=5).choose(b.copy()) == Bot(1600, seed=5).choose(b.copy())  # same seed, same game


def test_mood_nudges_count_in_logits_so_habits_do_not_drown_them(monkeypatch):
    import alexandrite.bot as bot_module
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"

    def changed():
        n = 0
        for s in range(8):
            shaken = Bot(800, seed=s)
            shaken.state.confidence = -0.9
            n += shaken.choose(chess.Board(fen)) != Bot(800, seed=s).choose(chess.Board(fen))
        return n

    monkeypatch.setattr(bot_module, "MOOD_BETA", 0.0)
    off = changed()
    monkeypatch.setattr(bot_module, "MOOD_BETA", 10.0)
    assert changed() > off


def test_tilt_burns_off_within_a_few_moves():
    bot, b = Bot(1200, seed=2), chess.Board()
    bot.state.tilt = 0.8
    for _ in range(3):
        b.push(bot.choose(b))
        b.push(next(iter(b.legal_moves)))
    assert bot.state.tilt <= 0.1
