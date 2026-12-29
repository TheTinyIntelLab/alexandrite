"""Does each mood bend play the way the paper says? Same positions, same seeds, only the mood differs.

Run from the folder that holds the `alexandrite` package you want to test (the repo, or before/):
    STOCKFISH=... python v2/mood/bends.py OUT.json
    python bends.py --score OUT.json
"""
import json
import math
import os
import random
import statistics as st
import sys
from pathlib import Path

import chess
import chess.engine
import chess.pgn

sys.path.insert(0, ".")
CONDS = {
    "neutral": {},
    "nervous": {"nervousness": 0.9},
    "careless": {"respect": 0.0},
    "confident": {"confidence": 0.9},
    "unconfident": {"confidence": -0.9},
    "risky": {"risk": 0.9},
}
BANDS, SEEDS, POSITIONS = (1200, 1600), (0, 1, 2), 80
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
GAMES = Path("matches/stockfish")  # run from the repo root


def sf_path():
    from alexandrite.judge import DEFAULT
    return os.environ.get("STOCKFISH") or str(DEFAULT)


def win(sf, board):
    from alexandrite.review import win_pct
    s = sf.analyse(board, chess.engine.Limit(depth=12))["score"].pov(board.turn).score(mate_score=10000)
    return win_pct(s)


def positions():
    """Middlegame positions from the Stockfish games, kept only if Stockfish calls them unclear (20-80%)."""
    pool = []
    for f in sorted(GAMES.glob("*.pgn")):
        g = chess.pgn.read_game(open(f))
        b = g.board()
        for i, m in enumerate(g.mainline_moves()):
            b.push(m)
            if 12 <= i <= 60 and i % 4 == 0 and not b.is_game_over():
                pool.append(b.fen())
    random.Random(1).shuffle(pool)
    out = []
    with chess.engine.SimpleEngine.popen_uci(sf_path()) as sf:
        for fen in pool:
            if 20 <= win(sf, chess.Board(fen)) <= 80:
                out.append(fen)
            if len(out) == POSITIONS:
                break
    return out


def work(args):
    from alexandrite.bot import Bot
    from alexandrite.features import NAMES, all_features
    band, fen, seed = args
    board = chess.Board(fen)
    feats = all_features(board)
    row = {"band": band, "fen": fen, "seed": seed}
    with chess.engine.SimpleEngine.popen_uci(sf_path()) as sf:
        before = win(sf, board)
        for name, mood in CONDS.items():
            bot = Bot(band, seed=seed)
            for k, v in mood.items():
                setattr(bot.state, k, v)
            move = bot.choose(board.copy())
            b = board.copy()
            b.push(move)
            after = 100 - win(sf, b) if not b.is_game_over() else (100 if b.is_checkmate() else 50)
            f = dict(zip(NAMES, feats[move]))
            cap = board.piece_at(move.to_square)
            mover = VAL[board.piece_at(move.from_square).piece_type]
            row[name] = {"move": move.uci(), "loss": max(0.0, before - after),
                         "trade": bool(cap) and VAL[cap.piece_type] >= mover,
                         "grab": bool(cap) and VAL[cap.piece_type] < mover,
                         "check": board.gives_check(move), "threat": f["threat"], "tactic": f["tactic"]}
    return row


def ci(diffs):
    m = st.mean(diffs)
    h = 1.96 * st.stdev(diffs) / math.sqrt(len(diffs))
    return f"{m:+6.2f} ±{h:4.2f}{'*' if abs(m) > h else ' '}"


def score(path):
    rows = json.load(open(path))
    metrics = [("loss", "win% lost"), ("trade", "even trades"), ("grab", "grabs"), ("threat", "threat"), ("tactic", "tactic")]
    for band in sorted({r["band"] for r in rows}) + ["all"]:
        rs = [r for r in rows if band == "all" or r["band"] == band]
        print(f"\n## {band} ({len(rs)} position-seed pairs). Difference from the neutral bot, 95% interval, * = clear")
        print(f"  {'':12}" + "".join(f"{label:>16}" for _, label in metrics) + "   changed  blunders")
        print(f"  {'neutral':12}" + "".join(f"{st.mean(float(r['neutral'][k]) for r in rs):>16.2f}" for k, _ in metrics)
              + f"{'':>10}{sum(r['neutral']['loss'] >= 30 for r in rs):>9}")
        for c in CONDS:
            if c == "neutral":
                continue
            cells = "".join(f"{ci([float(r[c][k]) - float(r['neutral'][k]) for r in rs]):>16}" for k, _ in metrics)
            changed = sum(r[c]["move"] != r["neutral"]["move"] for r in rs) / len(rs)
            print(f"  {c:12}{cells}{100 * changed:>9.0f}%{sum(r[c]['loss'] >= 30 for r in rs):>9}")


def main():
    if sys.argv[1] == "--score":
        return score(sys.argv[2])
    fens = positions()
    from audit import resumable
    resumable(work, [(b, f, s) for b in BANDS for f in fens for s in SEEDS], sys.argv[1], lambda r: (r["band"], r["fen"], r["seed"]))
    score(sys.argv[1])


if __name__ == "__main__":
    main()
