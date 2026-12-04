"""A/B games between two versions of the bot, each run as its own UCI process.

    uv run python bench/ab.py --a ../baseline --b . --elo 3000 --pairs 20 --out results/ab.pgn

Each opening (8 plies from a real game) is played twice, colours swapped. Adjudication uses one
White-relative Stockfish score on even plies only. It declares a winner after the same side leads
by more than 600 centipawns for four consecutive checks.
"""
import argparse
import csv
import json
import multiprocessing as mp
import os
import random
import sys
from contextlib import ExitStack
from pathlib import Path

import chess
import chess.engine
import chess.pgn


def openings(data, n, seed=0):
    seen, out = set(), []
    rows = list(csv.DictReader(open(Path(data) / "maia2_test.csv")))
    games = {}
    for r in rows:
        games.setdefault(r["game_id"], []).append(r)
    ids = sorted(games)
    random.Random(seed).shuffle(ids)
    for gid in ids:
        moves = [r["move"] for r in sorted(games[gid], key=lambda r: int(r["move_ply"]))][:8]
        if len(moves) < 8 or tuple(moves) in seen:
            continue
        seen.add(tuple(moves))
        out.append(moves)
        if len(out) == n:
            break
    return out


def _engine(tree, env):
    e = dict(os.environ)
    e.update(env)
    e["PYTHONPATH"] = str(Path(tree).resolve())
    return chess.engine.SimpleEngine.popen_uci([sys.executable, "-m", "alexandrite.play"], cwd=str(Path(tree).resolve()), env=e)


def play_game(job):
    a, b, env_a, env_b, elo, opening, a_white, max_plies = job
    board = chess.Board()
    for m in opening:
        board.push_uci(m)
    streak, leader, result = 0, None, None
    with ExitStack() as engines:
        ea = engines.enter_context(_engine(a, env_a))
        eb = engines.enter_context(_engine(b, env_b))
        ea.configure({"UCI_Elo": elo})
        eb.configure({"UCI_Elo": elo})
        white, black = (ea, eb) if a_white else (eb, ea)
        stockfish = os.environ.get("STOCKFISH")
        sf = engines.enter_context(chess.engine.SimpleEngine.popen_uci(stockfish)) if stockfish else None
        while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
            eng = white if board.turn else black
            mv = eng.play(board, chess.engine.Limit(time=600)).move
            board.push(mv)
            if sf and board.ply() % 2 == 0:
                sc = sf.analyse(board, chess.engine.Limit(nodes=20000))["score"].white().score(mate_score=10000)
                if abs(sc) > 600:
                    side = sc > 0
                    streak = streak + 1 if side == leader else 1
                    leader = side
                else:
                    streak, leader = 0, None
                if streak >= 4:
                    result = "1-0" if leader else "0-1"
                    break
        for eng in (ea, eb, sf):
            if eng:
                eng.quit()
        if result is None:
            result = board.result(claim_draw=True) if board.is_game_over(claim_draw=True) else "1/2-1/2"
    s = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[result]
    score_a = s if a_white else 1 - s
    g = chess.pgn.Game.from_board(board)
    g.headers.update(White="A" if a_white else "B", Black="B" if a_white else "A", Result=result, Event=f"ab {elo}")
    return score_a, str(g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--env-a", default="{}")
    ap.add_argument("--env-b", default="{}")
    ap.add_argument("--elo", type=int, default=3000)
    ap.add_argument("--pairs", type=int, default=20)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--max-plies", type=int, default=240)
    ap.add_argument("--data", default=str(Path(__file__).resolve().parents[2] / "data"))
    ap.add_argument("--out", required=True)
    x = ap.parse_args()
    ops = openings(x.data, x.pairs)
    jobs = [(x.a, x.b, json.loads(x.env_a), json.loads(x.env_b), x.elo, o, w, x.max_plies) for o in ops for w in (True, False)]
    with mp.Pool(x.workers) as pool:
        res = pool.map(play_game, jobs, chunksize=1)
    Path(x.out).parent.mkdir(parents=True, exist_ok=True)
    with open(x.out, "w") as f:
        f.write("\n\n".join(r[1] for r in res) + "\n")
    pts = sum(r[0] for r in res)
    w = sum(r[0] == 1 for r in res); d = sum(r[0] == 0.5 for r in res); l = sum(r[0] == 0 for r in res)
    n = len(res)
    import math
    sc = pts / n
    elo = -400 * math.log10(1 / sc - 1) if 0 < sc < 1 else float("inf") * (1 if sc else -1)
    print(f"B vs A at {x.elo}: B scored {n - pts}/{n} ... A scored {pts}/{n} (A W{w} D{d} L{l}); A elo diff {elo:+.0f}")


if __name__ == "__main__":
    main()
