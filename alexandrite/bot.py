"""Pick a move: feature vector per candidate, weighted into a score, softmax pick.

The weights are fixed for now. The state vector (confidence, nervousness, ...) will replace them.
"""
import math
import random

from .features import NAMES, all_features
from .foresight import lookahead, material, noticed, outlook, profile, salient
from .state import State, bend

WEIGHTS = dict(
    material=1.0, safety=1.0, threat=0.3, tactic=1.0, king_safety=0.2,
    activity=0.5, structure=0.2, sharpness=0.0, simplify=0.0,
)
DEEP = 6  # candidates that get the full lookahead
CAP = 50  # clamp so a found mate dominates without overflowing the softmax


def score(vec, weights):
    return sum(w * v for w, v in zip(weights, vec))


class Bot:
    def __init__(self, elo, seed=None, emotions=True):
        self.elo = elo
        self.base = profile(elo)
        self.rng = random.Random(seed)
        self.emotions = emotions
        self.state = State()
        self.expected = None  # material the bot thought it would hold after its last move
        self.before = None  # material before its last move
        self.expected_horizon, self.expected_breadth = self.base.horizon, self.base.breadth

    def observe(self, board):
        """React to the opponent's move: how far is the position from what the bot expected?"""
        if self.expected is None or not self.emotions:
            return
        h, breadth = self.expected_horizon, self.expected_breadth
        # same leaf parity as `expected` (searched h plies from the bot's own move), or the swing is biased
        now = outlook(board, max(0, h - 2), breadth, h >= 3)
        swing = now - self.expected
        # A loss the bot saw coming is no surprise, but it still stings: material actually lost
        # over its move and the reply, with captures settled so an even trade does not count.
        lost = outlook(board, 0, breadth, True) - self.before
        if lost < 0:
            swing = min(swing, lost)
        self.state.observe(max(-15, min(15, swing)), max(-15, min(15, now)), self.elo)

    def choose(self, board):
        self.observe(board)
        prof, rng = self.base, self.rng
        weights = [WEIGHTS[n] for n in NAMES]
        if self.emotions:
            prof, weights = bend(prof, weights, self.state, self.elo, NAMES)
        if rng.random() >= prof.safety_check:  # blind spot: skipped the "is it safe?" check
            weights[NAMES.index("safety")] = 0.0
        feats = all_features(board, sees=lambda t: noticed(rng, prof, t))
        cands = salient(board, rng)[: prof.candidates]
        scored = {m: score(feats[m], weights) for m in cands}
        if prof.horizon > 1:
            mat = NAMES.index("material")
            deep = sorted(cands, key=scored.get, reverse=True)[:DEEP]
            scored = {}
            for m in deep:
                f = list(feats[m])
                f[mat] = lookahead(board, m, prof.horizon, prof.breadth)
                scored[m] = score(f, weights)
        moves = list(scored)
        vals = [max(-CAP, min(CAP, scored[m])) / prof.temperature for m in moves]
        top = max(vals)
        pick = rng.choices(moves, [math.exp(v - top) for v in vals])[0]
        self.expected = min(CAP, material(board) + lookahead(board, pick, prof.horizon, prof.breadth))
        self.before = material(board)
        self.expected_horizon = prof.horizon
        self.expected_breadth = prof.breadth
        return pick
