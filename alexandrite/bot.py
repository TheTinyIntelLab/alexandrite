"""Pick a move the way a person of a given Elo would.

The engine (engine.py) scores the candidate moves at the bot's depth. The state vector
(confidence, nervousness, risk, respect) bends how deep and wide it looks, how careful it is,
and how much it cares about tactics, sharpness and trades. A softmax then picks.
After every player move the bot judges that move with the same engine, at its own depth
and with its own band's noise, and the state moves with what it sees.
"""
import math
import random
from dataclasses import replace

from . import engine, habits
from .features import NAMES, all_features
from .foresight import noticed, profile, salient
from .state import NEUTRAL, State, bend

# The engine score already holds material and safety, so those two features weigh nothing by
# default. The rest is personality on top of the engine, and the state bends it.
WEIGHTS = dict(
    material=0.0, safety=0.0, threat=0.15, tactic=0.5, king_safety=0.1,
    activity=0.2, structure=0.1, sharpness=0.0, simplify=0.0,
)
DEEP = 6  # candidates that get the full look at 1200 and below
CAP = 50  # clamp so a found mate dominates without overflowing the softmax
# Work allowed for the full look, about 1.5 s on a Ryzen AI 330. It keeps the last depth it finished.
# A node count and not a clock, so a band plays the same on every machine, tuning included.
NODES = 33_000
HABIT_ORDER = True  # order the candidates by the learned habits instead of shuffling the quiet ones (worth +28/750 human matches at 1200)
HABIT_BETA = 1.5  # weight of the habit log-odds in the final softmax (logits, not pawns)
# The mood's weight nudges also count straight in logits, like the habit prior (about 5.6 logits of
# spread), so a band whose temperature barely scales them up still feels its mood. A starting guess.
MOOD_BETA = 1.5
HABIT_GLANCE = 0.0  # pawns per habit logit when shortlisting after the glance
WINDOW = 3.0  # pawns below the best move that still get an exact score, before temperature widens it


def score(vec, weights):
    return sum(w * v for w, v in zip(weights, vec))


class Bot:
    def __init__(self, elo, seed=None, emotions=True, opponent_elo=None):
        self.elo = elo
        self.base = profile(elo)
        self.rng = random.Random(seed)
        self.emotions = emotions
        self.state = State.baseline(elo, opponent_elo, self.rng) if opponent_elo else State()
        self.after = None  # how the position looked to the bot right after its last move
        # judging depth: low bands only settle captures, high bands look a couple of plies on
        self.judge_plies = min(2, (self.base.horizon - 1) // 2)
        self.trace = []  # (moves played, mood) every time the mood moved, for the GUI's charts
        self._mark(0)

    def _mark(self, ply):
        mood = {k: getattr(self.state, k) for k in NEUTRAL}
        if self.trace and self.trace[-1][0] == ply:
            self.trace.pop()
        self.trace.append((ply, mood))

    def _noise(self):
        return self.rng.gauss(0, 0.5 * self.base.temperature)  # low bands misjudge more

    def look(self, board, ahead=0):
        """How good the position looks to the side to move, at the bot's judging depth plus `ahead`.
        Full width: a capped list here made the bot miss replies and swing on quiet moves."""
        return engine.position(board, self.judge_plies + ahead)

    def observe(self, board):
        """Judge the player's last move and let the state react."""
        if self.after is None or not self.emotions or not board.move_stack:
            return
        now = self.look(board)
        prev = board.copy()
        last = prev.pop()
        error = engine.judge(prev, last, 1 + self.judge_plies, self.base.breadth) + self._noise()
        self.state.judge(max(0.0, error), self.elo)
        # only what the player's move changed; the bot's own mistakes already stung in choose()
        swing = now - self.after + self._noise()
        self.state.observe(max(-15, min(15, swing)), max(-15, min(15, now)), self.elo)

    def choose(self, board):
        self.observe(board)
        self._mark(len(board.move_stack))
        if not any(board.legal_moves):
            return None
        prof, rng = self.base, self.rng
        weights = flat = [WEIGHTS[n] for n in NAMES]
        if self.emotions:
            prof, weights = bend(prof, weights, self.state, self.elo, NAMES)
            tilt, self.state.tilt = self.state.tilt, self.state.tilt / 2
            # a horizon of 4.3 looks 5 deep 30% of the time; rolled in every mood, so a mood never
            # shifts the dice the rest of the move uses
            h = max(1.0, prof.horizon - tilt)
            prof = replace(prof, horizon=int(h) + (rng.random() < h % 1), temperature=prof.temperature * (1 + tilt),
                           safety_check=max(0.0, prof.safety_check - 0.3 * tilt))
        careful = rng.random() < prof.safety_check  # otherwise it skips "what can they do back?"
        feats = all_features(board, sees=lambda t: noticed(rng, prof, t))
        prior = None
        model = habits.get() if (HABIT_ORDER or HABIT_BETA or HABIT_GLANCE) else None
        if model:
            prior = model.logits(board, self.elo)
        cands = salient(board, rng, prior if HABIT_ORDER else None)[: prof.candidates]
        settle = careful and prof.horizon >= 3
        # The glance settles captures whenever the full look does: an unsettled glance loves grabbing
        # defended pieces and threw good moves out before the full look ever saw them.
        glance = engine.scores(board, cands, 1, settle=settle)
        # Weak players shortlist a few moves; from 1200 up the shortlist grows to every candidate at 2000.
        keep = DEEP + round((len(cands) - DEEP) * min(1.0, max(0.0, (self.elo - 1200) / 800)))
        hg = HABIT_GLANCE if prior else 0.0
        deep = sorted(cands, key=lambda m: glance[m] + score(feats[m], weights) + (hg * prior[m] if hg else 0.0),
                      reverse=True)[:max(DEEP, keep)]
        plies = prof.horizon if careful else 1
        # Moves far enough below the best get no weight in the softmax, so the search only has to
        # prove they are worse, not by how much. The window widens with temperature.
        seen = engine.scores(board, deep, plies, prof.breadth, settle, NODES, window=WINDOW + 15 * prof.temperature)
        # Scores relative to the best move before clamping: two mates (or a mate and a move only proved
        # worse than it) must not both clamp to CAP and tie.
        best = max(seen[m] for m in deep)
        mood = [b - a for a, b in zip(flat, weights)]
        vals = [max(-CAP, min(CAP, seen[m] - best + score(feats[m], weights))) / prof.temperature
                + MOOD_BETA * score(feats[m], mood) for m in deep]
        # Habit pulls toward the moves people play; a nervous, hotter bot leans on it more. Only when
        # the bot looked for the reply: habits know "that square is covered", and adding them after a
        # skipped safety check would quietly undo the blunders a shaken mood is meant to cause.
        if prior and HABIT_BETA and careful:
            vals = [v + HABIT_BETA * prior[m] for v, m in zip(vals, deep)]
        top = max(vals)
        pick = rng.choices(deep, [math.exp(v - top) for v in vals])[0]
        board.push(pick)
        # One ply deeper, so this ends with the bot to move, like the look after the opponent replies.
        # At equal depth whoever is to move looks about half a pawn better, and every reply looked like a gift.
        self.after = -self.look(board, 1)
        board.pop()
        if self.emotions:  # it judges its own move the same way it judges the player's, once it lets go
            self.state.regret(engine.judge(board, pick, 1 + self.judge_plies, self.base.breadth), self.elo)
        self._mark(len(board.move_stack) + 1)
        return pick
