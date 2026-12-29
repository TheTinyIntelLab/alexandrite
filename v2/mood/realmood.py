"""Do the moods matter in real games, or are they for show?

For every bot move in audit games, replays the position three ways with fresh bots on the same seed:
the mood it really had, its resting mood (no reaction to the game), and its resting mood on another
seed (the noise floor). If the real mood changes moves no more often than a new seed, it is decoration.

Run from the repo:  STOCKFISH=... python v2/mood/realmood.py AUDIT.json OUT.json
                    python realmood.py --score OUT.json
"""
import json
import os
import statistics as st
import sys

import chess

sys.path.insert(0, ".")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
KEYS = ("confidence", "nervousness", "risk", "respect", "tilt")


def pick(band, fen, mood, seed):
    from alexandrite.bot import Bot
    bot = Bot(band, seed=seed)
    for k in KEYS:
        setattr(bot.state, k, mood[k])
    return bot.choose(chess.Board(fen)).uci()


def work(job):
    import chess.engine
    from bends import sf_path, win
    band, fen, mood, base, seed = job
    moves = {"real": pick(band, fen, mood, seed), "rest": pick(band, fen, base, seed), "reseed": pick(band, fen, base, seed + 7919)}
    board, loss = chess.Board(fen), {}
    with chess.engine.SimpleEngine.popen_uci(sf_path()) as sf:
        before = win(sf, board)
        for m in set(moves.values()):
            b = board.copy()
            b.push_uci(m)
            after = 100 - win(sf, b) if not b.is_game_over() else (100 if b.is_checkmate() else 50)
            loss[m] = max(0.0, before - after)
    return {"band": band, "fen": fen, "seed": seed, "mood": mood, "base": base, "moves": moves,
            "loss": {k: loss[m] for k, m in moves.items()}}


def jobs(audit):
    out = []
    for g in json.load(open(audit)):
        board, rows = chess.Board(), g["rows"]
        for i, r in enumerate(rows[1:], 1):
            if r["by"] == "bot" and abs(rows[i - 1]["sfp"]) < 8:  # skip decided games: every move is the same there
                mood = {k: rows[i - 1].get(k, 0.0) for k in KEYS}  # old games have no tilt
                out.append((g["band"], board.fen(), mood, {"tilt": 0.0, **g["base"]}, 1000 * g["seed"] + i))
            board.push_san(r["san"])
    return out


def score(path):
    rows = json.load(open(path))
    for r in rows:  # the resting mood has no tilt, and neither do old result files
        r["mood"].setdefault("tilt", 0.0)
        r["base"].setdefault("tilt", 0.0)
    print(f"\n# {path}")
    for band in sorted({r["band"] for r in rows}) + ["all"]:
        rs = [r for r in rows if band == "all" or r["band"] == band]
        far = lambda r: max(abs(r["mood"][k] - r["base"][k]) for k in KEYS)
        diff = lambda a, b: [r for r in rs if r["moves"][a] != r["moves"][b]]
        mood, seed = diff("real", "rest"), diff("rest", "reseed")
        cost = [r["loss"]["real"] - r["loss"]["rest"] for r in mood]
        print(f"## {band}: {len(rs)} bot moves, mood off its resting point by {st.mean(map(far, rs)):.2f} on average")
        print(f"  moves the real mood changed: {100 * len(mood) / len(rs):.1f}%   (a new seed alone: {100 * len(seed) / len(rs):.1f}%)")
        if mood:
            print(f"  when it did: win% cost {st.mean(cost):+.1f} (median {st.median(cost):+.1f}), "
                  f"better {sum(c < -2 for c in cost)}, same {sum(abs(c) <= 2 for c in cost)}, worse {sum(c > 2 for c in cost)}")
        for k in KEYS:
            big = [r for r in rs if abs(r["mood"][k] - r["base"][k]) > 0.2]
            if big:
                ch = sum(r["moves"]["real"] != r["moves"]["rest"] for r in big)
                print(f"  {k:12} off by >0.2 on {100 * len(big) / len(rs):4.0f}% of moves; changed {100 * ch / len(big):.0f}% of those")


def main():
    if sys.argv[1] == "--score":
        return score(sys.argv[2])
    from audit import resumable
    resumable(work, jobs(sys.argv[1]), sys.argv[2], lambda r: (r["band"], r["fen"], r["seed"]), lambda j: (j[0], j[1], j[4]))
    score(sys.argv[2])


if __name__ == "__main__":
    main()
