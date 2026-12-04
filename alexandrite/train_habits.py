"""Fit habits.py's move prior to the moves real people played (game PGNs; engine comments ignored).

    uv run --with scipy python -m alexandrite.train_habits games.pgn [more.pgn ...] --positions 80000

Conditional logit: for each sampled position the legal moves compete in a softmax and the move the
human played is the target. L-BFGS with a small L2 penalty. One game in ten is held out and the
held-out top-1 match and log loss are printed.
"""
import argparse
import multiprocessing as mp
import random

import chess
import chess.pgn
import numpy as np

from . import habits


def _games(paths, per_game, seed=3):
    rng = random.Random(seed)
    gid = 0
    for p in paths:
        with open(p) as f:
            while True:
                g = chess.pgn.read_game(f)
                if g is None:
                    break
                h = g.headers
                if "FEN" in h or h.get("Variant", "Standard") != "Standard":
                    continue
                try:
                    we, be = int(h.get("WhiteElo", 0) or 0), int(h.get("BlackElo", 0) or 0)
                except ValueError:
                    continue
                if not we or not be:
                    continue
                moves = list(g.mainline_moves())
                if len(moves) < 16:
                    continue
                gid += 1
                idx = list(range(10, len(moves)))
                rng.shuffle(idx)
                b = g.board()
                want = set(idx[:per_game])
                for i, m in enumerate(moves):
                    if i in want:
                        yield (b.fen(), [x.uci() for x in b.move_stack[-1:]], m.uci(), we if b.turn else be, gid)
                    b.push(m)


def _featurise(row):
    fen, last, played, elo, gid = row
    b = chess.Board(fen)
    if last:  # move_features looks at the last move for recaptures
        prev = chess.Move.from_uci(last[0])
        b2 = chess.Board(fen)
        b2.move_stack.append(prev)  # only peek() is used
        b = b2
    feats = habits.move_features(b, elo)
    moves = list(feats)
    try:
        y = moves.index(chess.Move.from_uci(played))
    except ValueError:
        return None
    return [feats[m] for m in moves], y, gid


def main():
    from scipy import sparse
    from scipy.optimize import minimize
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn", nargs="+")
    ap.add_argument("--positions", type=int, default=80000)
    ap.add_argument("--per-game", type=int, default=5)
    ap.add_argument("--l2", type=float, default=1e-4)
    ap.add_argument("--out", default=str(habits.WEIGHTS))
    a = ap.parse_args()
    rows = []
    for r in _games(a.pgn, a.per_game):
        rows.append(r)
        if len(rows) >= a.positions:
            break
    with mp.Pool() as pool:
        data = [d for d in pool.map(_featurise, rows, chunksize=200) if d]
    hold = np.array([d[2] % 10 == 0 for d in data])
    ri, ci, vals, group, target = [], [], [], [], []
    r = 0
    for k, (fl, y, _g) in enumerate(data):
        for j, fs in enumerate(fl):
            for i, v in fs:
                ri.append(r)
                ci.append(i)
                vals.append(v)
            group.append(k)
            if j == y:
                target.append(r)
            r += 1
    X = sparse.csr_matrix((vals, (ri, ci)), shape=(r, habits.N))
    group = np.array(group)
    target = np.array(target)
    n_pos = len(data)
    starts = np.searchsorted(group, np.arange(n_pos))
    train_rows = ~hold[group]

    def split(mask_pos):
        rows_mask = mask_pos[group]
        Xs = X[rows_mask]
        g = group[rows_mask]
        _, gi = np.unique(g, return_inverse=True)
        t = np.searchsorted(np.flatnonzero(rows_mask), target[mask_pos[group[target]]])
        return Xs, gi, t

    Xtr, gtr, ttr = split(~hold)

    def nll(w, Xs, gi, t, l2):
        z = Xs @ w
        m = np.full(gi.max() + 1, -np.inf)
        np.maximum.at(m, gi, z)
        ez = np.exp(z - m[gi])
        s = np.bincount(gi, ez)
        lse = np.log(s) + m
        loss = np.mean(lse - z[t]) + l2 * w @ w
        p = ez / s[gi]
        gz = p.copy()
        gz[t] -= 1
        grad = Xs.T @ gz / len(t) + 2 * l2 * w
        return loss, grad

    w0 = np.zeros(habits.N)
    res = minimize(nll, w0, args=(Xtr, gtr, ttr, a.l2), jac=True, method="L-BFGS-B", options={"maxiter": 400})
    w = res.x

    def top1(Xs, gi, t):
        z = Xs @ w
        m = np.full(gi.max() + 1, -np.inf)
        np.maximum.at(m, gi, z)
        return float(np.mean(z[t] >= m[gi[t]]))

    print(f"{n_pos} positions ({hold.sum()} held out), {habits.N} weights")
    print(f"train loss {nll(w, Xtr, gtr, ttr, 0)[0]:.4f} top1 {top1(Xtr, gtr, ttr):.3f}")
    if hold.any():
        Xte, gte, tte = split(hold)
        print(f"held-out loss {nll(w, Xte, gte, tte, 0)[0]:.4f} top1 {top1(Xte, gte, tte):.3f}")
    np.savez_compressed(a.out, w=w.astype(np.float32))


if __name__ == "__main__":
    main()
