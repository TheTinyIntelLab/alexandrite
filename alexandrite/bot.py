"""Pick a move: feature vector per candidate, weighted into a score, softmax pick.

The weights are fixed for now. The state vector (confidence, nervousness, ...) will replace them.
"""
import math
import random

from .features import NAMES, all_features
from .foresight import lookahead, noticed, profile, salient

WEIGHTS = dict(
    material=1.0, safety=1.0, threat=0.3, tactic=1.0, king_safety=0.2,
    activity=0.5, structure=0.2, sharpness=0.0, simplify=0.0,
)
DEEP = 6  # candidates that get the full lookahead
CAP = 50  # clamp so a found mate dominates without overflowing the softmax


def score(vec, weights):
    return sum(w * v for w, v in zip(weights, vec))


class Bot:
    def __init__(self, elo, seed=None):
        self.elo = elo
        self.prof = profile(elo)
        self.rng = random.Random(seed)

    def choose(self, board):
        prof, rng = self.prof, self.rng
        weights = [WEIGHTS[n] for n in NAMES]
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
        return rng.choices(moves, [math.exp(v - top) for v in vals])[0]
