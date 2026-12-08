import chess

from alexandrite.bot import Bot
from alexandrite.foresight import profile
from alexandrite.state import NEUTRAL, State, bend, reactivity
from alexandrite.features import NAMES

W = [1.0] * len(NAMES)


def test_big_swing_moves_the_state_far_more_than_a_small_one():
    small, big = State(), State()
    small.observe(0.2, 0, 1200)
    big.observe(9, 4.5, 1200)
    assert 0 < small.confidence < 0.1 < 0.4 < big.confidence


def test_opponent_blunder_lifts_confidence_and_cuts_respect():
    s = State()
    s.observe(9, 5, 1200)
    s.judge(9, 1200)
    assert s.confidence > 0 and s.respect < NEUTRAL["respect"] and s.nervousness < NEUTRAL["nervousness"]
    accurate = State()
    accurate.judge(0.0, 1200)
    assert accurate.respect > NEUTRAL["respect"]


def test_state_drifts_back_to_its_own_baseline():
    import random
    s = State.baseline(1200, 2000, random.Random(0))
    start = s.nervousness
    assert start > NEUTRAL["nervousness"]
    s.observe(-9, -5, 1200)
    for _ in range(60):
        s.observe(0, 0, 1200)
    assert abs(s.nervousness - start) < 0.02


def test_being_hurt_raises_nervousness_and_respect():
    s = State()
    s.observe(-9, -5, 1200)
    assert s.nervousness > NEUTRAL["nervousness"] and s.respect > NEUTRAL["respect"] and s.confidence < 0


def test_state_decays_back_and_stays_bounded():
    s = State()
    for _ in range(20):
        s.observe(-15, -15, 1200)
    assert -1 <= s.confidence and s.nervousness <= 1 and s.respect <= 1
    for _ in range(60):
        s.observe(0, 0, 1200)
    assert abs(s.nervousness - NEUTRAL["nervousness"]) < 0.02


def test_nervous_bot_sees_less_and_plays_looser():
    s = State(nervousness=0.9)
    base = profile(1600)
    p, w = bend(base, W, s, 1600, NAMES)
    assert p.horizon < base.horizon and p.temperature > base.temperature and p.safety_check < base.safety_check


def test_top_bands_barely_react():
    assert reactivity(3000) == 0.1 < reactivity(2000) < reactivity(1600) == 1.0
    p, _ = bend(profile(3000), W, State(nervousness=0.9), 3000, NAMES)
    assert p.horizon >= profile(3000).horizon - 1


def test_bot_gets_confident_after_opponent_leaves_a_queen_hanging():
    bot = Bot(1200, seed=3)
    bot.after = -4  # it thought it was a rook against a queen
    b = chess.Board("k7/8/8/q7/8/8/8/3RK3 b - - 0 1")
    b.push_uci("a5d5")  # but the queen steps onto the open file and Rxd5 just wins it
    bot.observe(b)
    assert bot.state.confidence > 0.3 and bot.state.respect < 0.4


def test_bot_with_emotions_off_keeps_a_flat_state():
    bot = Bot(1200, seed=3, emotions=False)
    bot.after = -4
    bot.observe(chess.Board("k7/8/8/3q4/8/8/8/3RK3 w - - 0 1"))
    assert bot.state.confidence == 0


def test_hung_queen_crushes_high_confidence_but_a_win_does_not_pin_it():
    s = State(confidence=0.9)
    s.observe(-9, -5, 1200)
    assert s.confidence < 0
    gain = State()
    for _ in range(6):
        gain.observe(9, 5, 1200)
    assert gain.confidence < 0.8  # repeated wins level off, they do not pin at 1.0
    loss, win = State(), State()
    loss.observe(-5, 0, 1200)
    win.observe(5, 0, 1200)
    assert -loss.confidence > win.confidence  # losses sting more than wins please


def test_confidence_never_moves_the_wrong_way_at_bounds():
    low = State(confidence=-0.9)
    low.observe(-9, -5, 1200)
    assert low.confidence <= -0.9

    high = State(confidence=0.9)
    high.observe(9, 5, 1200)
    assert high.confidence >= 0.9


def test_values_do_not_stay_pinned_at_one():
    s = State()
    for _ in range(5):
        s.observe(-15, -15, 1200)
    assert s.nervousness <= 1.0
    s.observe(0, 0, 1200)
    assert s.nervousness < 1.0


def test_quiet_normal_move_barely_changes_state():
    s = State()
    s.observe(0, 0, 1200)
    assert abs(s.confidence - NEUTRAL["confidence"]) < 0.05
    assert abs(s.nervousness - NEUTRAL["nervousness"]) < 0.05


def test_a_lost_position_keeps_confidence_down_until_it_recovers():
    s = State()
    s.observe(-9, -9, 1200)  # hung a queen
    for _ in range(30):
        s.observe(0, -9, 1200)  # nothing else happens, but it is still a queen down
    assert s.confidence < -0.3
    for _ in range(30):
        s.observe(0, 0, 1200)  # it fought back to equal
    assert abs(s.confidence) < 0.02


def test_respect_ignores_unclear_mistakes_but_not_clear_ones():
    unclear, clear = State(), State()
    unclear.judge(1.0, 1200)  # a shallow search calls many sound moves this bad
    clear.judge(3.0, 1200)  # a piece
    assert unclear.respect == NEUTRAL["respect"] and clear.respect < NEUTRAL["respect"] - 0.1


def test_respect_holds_up_against_accurate_play():
    s = State()
    for e in [0.0, 0.1, 0.8, 1.2, 0.0, 0.5] * 5:  # sound moves, some of them misjudged as small slips
        s.judge(e, 1200)
        s.observe(0, 0, 1200)
    assert s.respect >= NEUTRAL["respect"] - 0.01


def test_confidence_trades_but_does_not_skip_the_reply_check():
    base = profile(1200)
    names = list(NAMES)
    p, w = bend(base, [0.0] * len(names), State(confidence=0.9), 1200, NAMES)
    assert p.safety_check == base.safety_check and w[names.index("simplify")] > 0


def test_risk_goes_for_threats_and_keeps_pieces_on():
    names = list(NAMES)
    _, w = bend(profile(1200), [0.0] * len(names), State(risk=0.9), 1200, NAMES)
    assert w[names.index("threat")] > 0 and w[names.index("tactic")] > 0 and w[names.index("simplify")] < 0


def test_a_lost_bot_barely_cheers_when_the_opponent_fails_to_finish_it():
    even, lost = State(), State()
    even.observe(2, 1, 1200)    # -1 -> +1: the game turned
    lost.observe(2, -8, 1200)   # -10 -> -8: still lost
    assert 0 < 4 * lost.confidence < even.confidence


def test_low_confidence_plays_safe_and_quiet():
    names = list(NAMES)
    _, w = bend(profile(1200), [0.0] * len(names), State(confidence=-0.9), 1200, NAMES)
    assert w[names.index("safety")] > 0 and w[names.index("threat")] < 0 and w[names.index("activity")] < 0


def test_nerves_add_caution_even_from_a_zero_safety_weight():
    names = list(NAMES)
    _, w = bend(profile(1600), [0.0] * len(names), State(nervousness=0.9), 1600, NAMES)
    assert w[names.index("safety")] > 0


def test_respect_for_a_stronger_player_plays_tighter():
    base = profile(1200)
    p, _ = bend(base, W, State(respect=1.0), 1200, NAMES)
    assert p.temperature < base.temperature and p.horizon == base.horizon


def test_moderate_nerves_and_carelessness_now_cost_depth():
    base = profile(1600)
    nervy, _ = bend(base, W, State(nervousness=0.5), 1600, NAMES)
    sloppy, _ = bend(base, W, State(respect=0.2), 1600, NAMES)
    calm, _ = bend(base, W, State(), 1600, NAMES)
    assert base.horizon - 1 < nervy.horizon < base.horizon and sloppy.horizon < base.horizon == calm.horizon


def test_risk_wakes_up_a_piece_down_not_only_a_rook_down():
    s = State()
    s.observe(0, -2, 1200)
    assert s.risk > NEUTRAL["risk"]


def test_a_big_blunder_or_a_nasty_surprise_tilts_and_strong_bands_tilt_less():
    small, big, strong = State(), State(), State()
    small.regret(0.3, 1200)
    big.regret(3.0, 1200)
    strong.regret(3.0, 2400)
    assert small.tilt == 0 < strong.tilt < big.tilt
    calm, shocked = State(), State()
    calm.observe(-0.5, 0, 1200)
    shocked.observe(-3, -2, 1200)
    assert calm.tilt == 0 < shocked.tilt
