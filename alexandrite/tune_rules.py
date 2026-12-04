"""Fit the evaluation weights in rules.py to game results (who went on to win), never to engine scores.

    uv run python -m alexandrite.tune_rules positions.jsonl [--l2 0.001]

positions.jsonl holds one [fen, result for white, white elo, black elo, game number] per line,
quiet positions sampled from real games. One game in ten (by game number) is held out to check the
fit. The scale is fixed first, by fitting only how sharply the hand-set rules' score predicts the
result, so the fitted weights stay in pawns. Then every weight is fitted by logistic regression,
pulled gently toward the hand-set rules.
"""
import argparse
import json
import multiprocessing as mp

import chess
import numpy as np

from . import rules


def _row(line):
    fen, res, *_rest = json.loads(line)
    b = chess.Board(fen)
    y = res if b.turn else 1.0 - res
    return rules.terms(b), y, _rest[-1] if _rest else 0


def load(path, workers=8):
    with open(path) as f, mp.Pool(workers) as pool:
        rows = pool.map(_row, f, chunksize=500)
    X = np.array([r[0] for r in rows], np.float64)
    y = np.array([r[1] for r in rows], np.float64)
    g = np.array([r[2] for r in rows])
    return X, y, g


def loss(z, y):
    p = 1 / (1 + np.exp(-z))
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def fit(X, y, w0, k, l2, iters=300, frozen=()):
    """Newton steps on mean log loss of sigmoid(k * X w) + l2 * |w - w0|^2. `frozen` weights stay put."""
    w = w0.copy()
    n = len(y)
    free = np.array([i not in frozen for i in range(len(w))])
    if not free.all():
        rest = X[:, ~free] @ w0[~free]
        wf = fit_offset(X[:, free], y, w0[free], k, l2, rest, iters)
        w[free] = wf
        return w
    for _ in range(iters):
        z = k * (X @ w)
        p = 1 / (1 + np.exp(-z))
        grad = k * X.T @ (p - y) / n + 2 * l2 * (w - w0)
        H = (k * k) * (X.T * (p * (1 - p))) @ X / n + 2 * l2 * np.eye(len(w))
        step = np.linalg.solve(H, grad)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w


def fit_offset(X, y, w0, k, l2, offset, iters):
    w = w0.copy()
    n = len(y)
    for _ in range(iters):
        z = k * (X @ w + offset)
        p = 1 / (1 + np.exp(-z))
        grad = k * X.T @ (p - y) / n + 2 * l2 * (w - w0)
        H = (k * k) * (X.T * (p * (1 - p))) @ X / n + 2 * l2 * np.eye(len(w))
        step = np.linalg.solve(H, grad)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("positions")
    ap.add_argument("--l2", type=float, default=1e-3)
    ap.add_argument("--out", default="fitted_weights.json")
    ap.add_argument("--freeze", default="", help="comma-separated weight names to keep at the hand-set value")
    a = ap.parse_args()
    X, y, g = load(a.positions)
    hold = (g % 10) == 0
    if not (~hold).any():
        ap.error("no training positions remain after the held-out split")
    w0 = np.array(rules.weights_vector(rules.HAND_SET))
    e0 = X @ w0
    ks = np.linspace(0.1, 2.0, 191)
    k = ks[np.argmin([loss(kk * e0[~hold], y[~hold]) for kk in ks])]
    print(f"{len(y)} positions, {hold.sum()} held out; scale k={k:.3f} per pawn")
    print(f"hand-set rules: train {loss(k * e0[~hold], y[~hold]):.5f} held-out {loss(k * e0[hold], y[hold]):.5f}")
    frozen = {rules.INDEX[n] for n in a.freeze.split(",") if n}
    w = fit(X[~hold], y[~hold], w0, k, a.l2, frozen=frozen)
    print(f"fitted:         train {loss(k * (X[~hold] @ w), y[~hold]):.5f} held-out {loss(k * (X[hold] @ w), y[hold]):.5f}")
    out = {n: round(float(v), 4) for n, v in zip(rules.NAMES, w)}
    for n in rules.NAMES:
        print(f"  {n:22s} {rules.HAND_SET.get(n, 0.0):7.3f} -> {out[n]:7.3f}")
    json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
