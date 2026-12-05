"""Train the evaluation net on game results. Stockfish is not used anywhere in here.

    uv run python -m alexandrite.train_net ../data/citrine/games.jsonl --out ../data/net

Every quiet position, opening included, is labelled with how the game ended for the side to
move (1, 0.5 or 0). One game in twenty is held out by id and written to test.jsonl, so the
tuner can measure the bot on games the net never saw.
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import time

import chess
import numpy as np

from .net import INPUTS, MATERIAL, PAD, PAWNS_PER_LOGIT, WEIGHTS, features

SCORE = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}
SLOTS = 32  # at most 32 pieces on the board


def held_out(game):
    return int(game["id"][:8], 16) % 20 == 0


def usable(game):
    """Classical database games, plus online games of 3 minutes or more (bullet results are noise)."""
    if game.get("result") not in SCORE or len(game.get("moves_uci", [])) < 20:
        return False
    tc = game.get("time_control") or ""
    return game.get("source") == "pgn" or (tc[:1].isdigit() and int(tc.split("+")[0]) >= 180)


def positions(line, min_ply=0):
    """(feature rows, targets) for one game: quiet positions only, where the move played next
    was not a capture or promotion and nobody is in check, so the result reflects the position."""
    game = json.loads(line)
    score, board, rows, ys, plies = SCORE[game["result"]], chess.Board(), [], [], []
    try:
        moves = [chess.Move.from_uci(u) for u in game["moves_uci"]]
        for ply, move in enumerate(moves):
            if ply >= min_ply and not board.is_check() and not board.is_capture(move) and not move.promotion:
                f = features(board)
                rows.append(f + [PAD] * (SLOTS - len(f)))
                ys.append(score if board.turn else 1.0 - score)
                plies.append(ply)
            board.push(move)
    except (ValueError, AssertionError):
        pass  # a broken game keeps the positions read before the break
    return rows, ys, plies


def prepare(paths, out):
    out.mkdir(parents=True, exist_ok=True)
    train_lines, seen = [], set()
    with (out / "test.jsonl").open("w", encoding="utf-8") as test:
        for path in paths:
            for line in Path(path).open(encoding="utf-8"):
                game = json.loads(line)
                key = tuple(game.get("moves_uci", []))
                if key in seen or not usable(game):
                    continue
                seen.add(key)
                if held_out(game):
                    test.write(line)
                else:
                    train_lines.append(line)
    rows, ys, games, plies = [], [], [], []
    with concurrent.futures.ProcessPoolExecutor() as pool:
        for i, (r, y, p) in enumerate(pool.map(positions, train_lines, chunksize=64)):
            rows.extend(r)
            ys.extend(y)
            plies.extend(p)
            games.extend([i] * len(y))
    data = dict(x=np.array(rows, np.int16), y=np.array(ys, np.float32),
                g=np.array(games, np.int32), ply=np.array(plies, np.int16))
    np.savez(out / "train.npz", **data)
    print(f"{len(train_lines)} training games, {len(ys)} positions")
    return data


def dense(idx):
    x = np.zeros((len(idx), INPUTS + 1), np.float32)
    np.put_along_axis(x, idx.astype(np.int64), 1.0, axis=1)
    return x[:, :INPUTS]


def bce(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def train(x, y, g, ply, hidden=512, epochs=8, batch=1024, lr=1e-3, decay=0.3, smooth=1.0, seed=0):
    """The net learns what material doesn't explain. Adam with decoupled weight decay, on two targets:
    - the game result, for every position;
    - consistency: a quiet move should leave the position about as good as it was, so the scores
      of two positions one ply apart should cancel (they are seen from opposite sides). This is
      the idea behind temporal-difference learning, and it keeps the score from jumping on quiet
      moves, which would rattle the bot's mood. `smooth` weighs it in logits squared.
    Validation holds out whole games (5%): positions from one game share its result, so a random
    split lets the net score well by memorising games."""
    rng = np.random.default_rng(seed)
    is_val = rng.random(g.max() + 1) < 0.05
    val, tr = np.flatnonzero(is_val[g]), np.flatnonzero(~is_val[g])
    linked = np.flatnonzero((g[:-1] == g[1:]) & (ply[1:] == ply[:-1] + 1))  # i and i+1 are one ply apart
    pairs, val_pairs = linked[~is_val[g[linked]]], linked[is_val[g[linked]]]
    params = {
        "w1": rng.normal(0, 0.09, (INPUTS, hidden)).astype(np.float32),
        "b1": np.full(hidden, 0.25, np.float32),
        "w2": rng.normal(0, 1 / np.sqrt(hidden), hidden).astype(np.float32),
        "b2": np.zeros((), np.float32),
    }
    m = {k: np.zeros_like(v) for k, v in params.items()}
    v = {k: np.zeros_like(p) for k, p in params.items()}
    step, best = 0, (np.inf, None)
    material = MATERIAL[:INPUTS] / PAWNS_PER_LOGIT

    def forward(idx):
        xb = dense(idx)
        pre = xb @ params["w1"] + params["b1"]
        h = np.clip(pre, 0.0, 1.0)
        return xb, pre, h, h @ params["w2"] + params["b2"] + material @ xb.T  # material is fixed

    def backward(xb, pre, h, d_logit):
        d_h = np.outer(d_logit, params["w2"]) * ((pre > 0) & (pre < 1))
        return {"w2": h.T @ d_logit, "b2": d_logit.sum(), "w1": xb.T @ d_h, "b1": d_h.sum(0)}

    def logits(idx):
        return np.concatenate([forward(x[idx[i:i + 8192]])[3] for i in range(0, len(idx), 8192)])

    for epoch in range(epochs):
        t0, rate = time.time(), lr * (0.3 ** (epoch // 3))
        rng.shuffle(tr)
        for i in range(0, len(tr), batch):
            b = tr[i:i + batch]
            fb = forward(x[b])
            grads = backward(*fb[:3], (1 / (1 + np.exp(-fb[3])) - y[b]) / len(b))  # BCE through the sigmoid
            if smooth:
                pb = rng.choice(pairs, batch // 2)
                fa, fn = forward(x[pb]), forward(x[pb + 1])
                d = 2 * smooth * (fa[3] + fn[3]) / len(pb)
                for extra in (backward(*fa[:3], d), backward(*fn[:3], d)):
                    for k in grads:
                        grads[k] = grads[k] + extra[k]
            step += 1
            for k, grad in grads.items():  # Adam
                m[k] = 0.9 * m[k] + 0.1 * grad
                v[k] = 0.999 * v[k] + 0.001 * grad * grad
                params[k] -= rate * ((m[k] / (1 - 0.9 ** step)) / (np.sqrt(v[k] / (1 - 0.999 ** step)) + 1e-8)
                                     + decay * params[k] * (k[0] == "w"))
        loss = bce(1 / (1 + np.exp(-logits(val))), y[val])
        jump = np.abs(logits(val_pairs) + logits(val_pairs + 1)).mean() / 0.368
        print(f"epoch {epoch + 1}: held-out games loss {loss:.4f} "
              f"(always the average: {bce(np.full(len(val), y[tr].mean()), y[val]):.4f}), "
              f"mean jump on a quiet move {jump:.2f} pawns, {time.time() - t0:.0f}s", flush=True)
        if loss < best[0]:
            best = (loss, {k: p.copy() for k, p in params.items()})
    return best[1]


def main():
    ap = argparse.ArgumentParser(description="Train Alexandrite's evaluation net on game results.")
    ap.add_argument("files", nargs="+", help="JSONL game files")
    ap.add_argument("--out", type=Path, default=Path("../data/net"), help="where data and test.jsonl go")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--hidden", type=int, default=512)
    ap.add_argument("--decay", type=float, default=0.3, help="weight decay on the weights")
    ap.add_argument("--smooth", type=float, default=1.0, help="weight of the quiet-move consistency term")
    args = ap.parse_args()
    cached = args.out / "train.npz"
    if cached.exists():
        with np.load(cached) as f:
            data = {k: f[k] for k in f.files}
    else:
        data = prepare(args.files, args.out)
    params = train(data["x"], data["y"], data["g"], data["ply"], args.hidden, args.epochs,
                   decay=args.decay, smooth=args.smooth)
    np.savez(WEIGHTS, **{k: p.astype(np.float16) for k, p in params.items()})
    print(f"saved {WEIGHTS}")


if __name__ == "__main__":
    main()
