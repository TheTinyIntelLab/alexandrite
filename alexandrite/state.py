"""The state vector: confidence, nervousness, risk, respect.

It starts on a baseline set by how strong the opponent is, then moves with the game as the bot
judges it (its own engine at its own depth, not the truth): small for small swings, big for big
ones, and it drifts back to the baseline. Confidence drifts back to the baseline moved by how
the position looks to the bot, so a bot that is clearly lost stays deflated instead of forgetting it. It then bends the bot's profile and move weights.
Every constant here is a starting guess to calibrate.
"""
import math
from dataclasses import dataclass, field, replace

NEUTRAL = {"confidence": 0.0, "nervousness": 0.2, "risk": 0.3, "respect": 0.5}
LOW = {"confidence": -1.0, "nervousness": 0.0, "risk": 0.0, "respect": 0.0}
DECAY = 0.15  # share of the gap to neutral closed after every observed move
# Pawns a judged move must give away before it costs the opponent respect. A shallow search calls
# about 40% of sound moves mistakes at the 0.3 pawn line, so respect drained even against flawless
# play. At 1.5 it is about 15% at 1200 and 9% at 1600, and it still catches about half of real blunders.
SURE = 1.5
RISK_THREAT, RISK_TRADES = 0.25, 0.5  # how hard risk pushes toward threats and away from trades
LEAN_DOWN, LEAN_UP = 0.6, 0.3  # how far a lost or won position moves confidence's resting point


def reactivity(elo):
    """How strongly the states bend play: full below 1600, fading to 0.1 at 3000 (engines stay flat)."""
    if elo <= 1600:
        return 1.0
    if elo >= 3000:
        return 0.1
    return 1.0 - 0.9 * (elo - 1600) / 1400


K = 0.368208  # the Lichess win% curve, per pawn


def _chance(pawns):
    """The bot's own eval as an expected score from -1 to 1."""
    return 2 / (1 + math.exp(-K * pawns)) - 1


def _squash(swing):
    """Pawn swing to -1..1: a 0.2 pawn nudge barely registers, a hung queen saturates."""
    return math.tanh(max(-15, min(15, swing)) / 3)


@dataclass
class State:
    confidence: float = NEUTRAL["confidence"]
    nervousness: float = NEUTRAL["nervousness"]
    risk: float = NEUTRAL["risk"]
    respect: float = NEUTRAL["respect"]
    # A shock's after-burn: a big blunder or a nasty surprise tilts it for a move or three. It halves
    # every move the bot plays and makes it play worse (shallower, skips checks, noisier), not differently.
    tilt: float = 0.0
    base: dict = field(default_factory=lambda: dict(NEUTRAL), repr=False)  # what it drifts back to

    @classmethod
    def baseline(cls, elo, opponent_elo, rng):
        """Facing someone stronger: less confident, more nervous, more respect. Weaker: the reverse.
        Plus a small random wobble so no two games start exactly alike."""
        gap = math.tanh((opponent_elo - elo) / 400)
        wobble = 0.06 * reactivity(elo)
        start = {
            "confidence": -0.35 * gap,
            "nervousness": NEUTRAL["nervousness"] + 0.25 * max(0.0, gap),
            "risk": NEUTRAL["risk"],
            "respect": NEUTRAL["respect"] + 0.3 * gap,
        }
        start = {k: max(LOW[k], min(1.0, v + rng.uniform(-wobble, wobble))) for k, v in start.items()}
        return cls(**start, base=dict(start))

    def judge(self, error, elo):
        """error: pawns the opponent gave away with its last move, as the bot judged it.
        Accurate moves earn respect slowly, clear blunders lose it fast, and unclear ones do neither."""
        r = reactivity(elo)
        if error < 0.3:
            self.respect += 0.05 * r
        elif error >= SURE:
            self.respect -= 0.3 * math.tanh((error - 1) / 3) * r
        self.respect = max(0.0, min(1.0, self.respect))

    def regret(self, loss, elo):
        """loss: pawns the bot's own move gave away, as it sees right after playing it.
        Small slips are ignored; a real blunder shakes confidence and nerves on the spot."""
        if loss < 0.5:
            return
        r, g = reactivity(elo), -_squash(loss)
        self.confidence = max(-1.0, self.confidence + 0.9 * g * (1 + self.confidence) * r)
        self.nervousness = min(1.0, self.nervousness - 0.6 * g * r)
        self.tilt = min(1.0, self.tilt - g * r)

    def observe(self, swing, eval_now, elo):
        """swing: how much better (+) or worse (-) the position looks than it did right after the bot's last move, in pawns."""
        # Counted in winning chances, scaled to pawns near equality: a pawn matters at 0 but not at -9,
        # so a lost bot doesn't take every reply that fails to finish it off as good news.
        swing = (_chance(eval_now) - _chance(eval_now - swing)) / (K / 2)
        r, g = reactivity(elo), _squash(swing)
        if swing <= -1.5:  # a nasty surprise, not a slow squeeze
            self.tilt = min(1.0, self.tilt - g * r)
        c_prev = self.confidence
        # Wins lift confidence by less than losses crush it, and both scale with the room left,
        # so it neither pins at the cap nor ignores a hung queen.
        delta = (0.5 * g * (1 - self.confidence) * r) if g >= 0 else (0.9 * g * (1 + self.confidence) * r)
        self.confidence += delta
        self.nervousness += (0.6 * -g if g < 0 else -0.15 * g) * r
        self.respect += 0.1 * max(0.0, -g) * r  # they hurt me -> a little more respect
        # U-shape: desperate when clearly behind, a little bold when clearly ahead
        self.risk += (0.15 if eval_now < -1.5 else 0.05 if eval_now > 6 else 0.0) * r
        # resting point for confidence: the baseline, pulled down when the bot thinks it is losing and
        # a little up when it thinks it is winning. The bot's own eval, so it can still misjudge.
        lean = (LEAN_DOWN if eval_now < 0 else LEAN_UP) * r * math.tanh(eval_now / 4)
        for name, neutral in self.base.items():
            if name == "confidence":
                neutral = max(LOW[name], min(1.0, neutral + lean))
            v = max(LOW[name], min(1.0, getattr(self, name)))
            v += (neutral - v) * DECAY
            setattr(self, name, max(LOW[name], min(1.0, v)))
        if g > 0 and self.confidence < c_prev:
            self.confidence = min(1.0, c_prev + delta * (1 - DECAY))
        elif g < 0 and self.confidence > c_prev:
            self.confidence = max(-1.0, c_prev + delta * (1 - DECAY))


def bend(prof, weights, state, elo, names):
    """Return (profile, weights) after the state has pushed on them. Nerves and carelessness make it
    play worse (shallower, sloppier); confidence, risk and respect only change its style."""
    r = reactivity(elo)
    sure, unsure = max(0.0, state.confidence), max(0.0, -state.confidence)
    nerv = max(0.0, state.nervousness - NEUTRAL["nervousness"])
    careless = max(0.0, NEUTRAL["respect"] - state.respect)  # facing someone who looks weaker
    awe = max(0.0, state.respect - NEUTRAL["respect"])  # facing someone who looks stronger
    prof = replace(
        prof,
        # fractional: the bot rolls it to whole plies, so moderate nerves cost a ply some of the time
        # instead of never (round() needed nervousness above 0.62 for a single ply)
        horizon=max(1.0, prof.horizon - r * (1.2 * nerv + 0.8 * careless)),
        candidates=max(4, round(prof.candidates * (1 - 0.5 * r * nerv))),
        # confidence is left out on purpose: skipping the reply check made a winning bot grab defended pieces
        safety_check=max(0.0, prof.safety_check - r * (0.2 * nerv + 0.1 * careless)),
        temperature=prof.temperature * (1 + r * nerv) / (1 + 0.4 * r * awe),
    )
    w = dict(zip(names, weights))
    # safety weighs 0 by default, so it has to be added to, not multiplied
    w["safety"] += r * (0.4 * nerv + 0.3 * unsure + 0.2 * awe)
    w["simplify"] += 0.5 * r * sure
    w["threat"] -= 0.2 * r * unsure  # shaken: sit tight instead of starting things
    w["activity"] -= 0.2 * r * unsure
    bold = state.risk - NEUTRAL["risk"]  # zero at neutral, so a calm bot is not nudged
    # Behind and gambling: go for tactics and threats, keep pieces on. Not "sharpness": it counts the
    # opponent's forcing replies, so pushing it rewarded leaving pieces hanging.
    w["tactic"] += r * bold * 0.5
    w["threat"] += r * bold * RISK_THREAT
    w["simplify"] -= r * bold * RISK_TRADES
    return prof, [w[n] for n in names]
