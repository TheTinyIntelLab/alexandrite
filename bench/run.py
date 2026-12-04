"""Benchmark harness: classic EPD suites, STS, ChessBench puzzles and human move matching.

    uv run python bench/run.py --data ../data --suite wac --elo 1200 3000 --workers 8 --out results/wac.csv

Every position is scored with a fresh Bot seeded by the position's index, so runs are repeatable.
Samples (puzzles, human) are drawn with a fixed seed, so every comparison uses the same positions.
Stockfish is only used by --engine stockfish, as a reference row. It never feeds the bot.
"""
import argparse
import csv
import io
import multiprocessing as mp
import os
import random
import re
import sys
import time
from pathlib import Path

import chess
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SUITES = ("bk", "wac", "ecm", "sts", "puzzles", "human")
DEV = ("bwtc", "mes", "pdev", "hdev")  # development sets, kept apart from the reported benchmarks


def _epd(path):
    out = []
    for line in open(path, encoding="utf8", errors="ignore"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) > 5 and parts[4].isdigit() and parts[5].isdigit():
            del parts[4:6]  # "fen 0 1 bm ..." -> plain EPD
        line = re.sub(r'\bid ([^";]+);', r'id "\1";', " ".join(parts))
        board, ops = chess.Board.from_epd(line)
        out.append((board, ops))
    return out


def load(suite, data, sample=None):
    """[(id, fen_or_payload, scoring info)] for a suite."""
    data = Path(data)
    items = []
    if suite in ("bk", "wac", "ecm", "bwtc", "mes"):
        name = {"bk": "bk.epd", "wac": "WAC_sje.epd", "ecm": "ECM.epd", "bwtc": "BWTC.epd", "mes": "MES.epd"}[suite]
        step = {"bwtc": 5, "mes": 6}.get(suite, 1)
        for i, (b, ops) in enumerate(_epd(data / name)[::step]):
            bm = [m.uci() for m in ops.get("bm", [])]
            am = [m.uci() for m in ops.get("am", [])]
            items.append(dict(id=str(ops.get("id", i)), fen=b.fen(), bm=bm, am=am))
    elif suite == "sts":
        for i, (b, ops) in enumerate(_epd(data / "sts.epd")):
            pts = dict(zip(ops["c9"].split(), (int(x) for x in ops["c8"].split())))
            items.append(dict(id=str(ops.get("id", i)), fen=b.fen(), pts=pts))
    elif suite in ("puzzles", "pdev"):
        rows = list(csv.DictReader(open(data / "puzzles.csv")))
        test = set(random.Random(0).sample(range(len(rows)), 200))
        idx = sorted(test)
        if suite == "pdev":
            idx = sorted(random.Random(1).sample([i for i in range(len(rows)) if i not in test], 200))
        for i in idx:
            r = rows[i]
            items.append(dict(id=r["PuzzleId"], pgn=r["PGN"], moves=r["Moves"].split(), rating=int(r["Rating"])))
    elif suite in ("human", "hdev"):
        groups = {"<1600": [], "1600-2000": [], "2000+": []}
        for r in csv.DictReader(open(data / "maia2_test.csv")):
            if int(r["move_ply"]) <= 10:
                continue
            e = int(r["active_elo"])
            groups["<1600" if e < 1600 else "1600-2000" if e < 2000 else "2000+"].append(r)
        per = (sample or 750) // 3
        for g, rows in groups.items():
            picked = random.Random(0).sample(rows, 250)
            if suite == "hdev":
                ids = {id(r) for r in picked}
                picked = random.Random(1).sample([r for r in rows if id(r) not in ids], 100)
            else:
                picked = picked[:per]
            for r in picked:
                items.append(dict(id=f"{r['game_id']}:{r['move_ply']}", fen=r["board"], move=r["move"], group=g,
                                  active=int(r["active_elo"]), opponent=int(r["opponent_elo"])))
    return items


_SF = None


def _stockfish(nodes):
    global _SF
    import chess.engine
    if _SF is None:
        _SF = chess.engine.SimpleEngine.popen_uci(os.environ["STOCKFISH"])
        _SF.configure({"Threads": 1, "Hash": 16})
    return lambda board: _SF.play(board, chess.engine.Limit(nodes=nodes)).move


def _patch():
    """BENCH_PATCH='{"bot.WEIGHTS.tactic": 0, "foresight.PROFILE.3000": [8, 20, 1, 1, 60, 0.05]}'
    overrides module settings in the workers, for experiments without editing the code."""
    import importlib
    import json
    for path, val in json.loads(os.environ.get("BENCH_PATCH", "{}")).items():
        mod, *keys = path.split(".")
        obj = importlib.import_module(f"alexandrite.{mod}")
        for k in keys[:-1]:
            obj = obj[int(k) if k.isdigit() else k] if isinstance(obj, dict) else getattr(obj, k)
        last = keys[-1]
        if isinstance(obj, dict):
            obj[int(last) if last.isdigit() else last] = tuple(val) if isinstance(val, list) else val
        else:
            setattr(obj, last, val)


def _player(engine, elo, seed, opponent=None):
    if engine == "stockfish":
        return _stockfish(int(os.environ.get("SF_NODES", 33000)))
    from alexandrite.bot import Bot
    bot = Bot(elo, seed=seed + int(os.environ.get("BENCH_SEED", 0)), opponent_elo=opponent)
    return bot.choose


def run_one(args):
    suite, k, item, elo, engine = args
    t0 = time.time()
    if suite in ("puzzles", "pdev"):
        board = chess.pgn.read_game(io.StringIO(item["pgn"])).end().board()
        play = _player(engine, elo, k)
        ok, got = True, ""
        for i, mv in enumerate(item["moves"]):
            if i % 2 == 1:
                pred = play(board).uci()
                got += pred + " "
                if pred != mv:
                    board.push(chess.Move.from_uci(pred))
                    ok = board.is_checkmate()
                    break
            board.push(chess.Move.from_uci(mv))
        score, move = int(ok), got.strip()
    else:
        board = chess.Board(item["fen"])
        if suite in ("human", "hdev"):
            e = elo if elo else item["active"]
            play = _player(engine, e, k, opponent=item["opponent"])
        else:
            play = _player(engine, elo, k)
        move = play(board).uci()
        if suite == "sts":
            score = item["pts"].get(move, 0)
        elif suite in ("human", "hdev"):
            score = int(move == item["move"])
        else:
            score = int((move in item["bm"]) if item["bm"] else (move not in item["am"]))
    extra = item.get("group", item.get("rating", ""))
    return dict(suite=suite, id=item["id"], elo=elo, move=move, score=score, extra=extra, secs=round(time.time() - t0, 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).resolve().parents[2] / "data"))
    ap.add_argument("--suite", nargs="+", default=list(SUITES), help=f"any of {SUITES + DEV}, or 'dev'")
    ap.add_argument("--elo", nargs="+", type=int, default=[1200])
    ap.add_argument("--engine", default="alexandrite")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--limit", type=int, help="first N positions of each suite (a subsample)")
    ap.add_argument("--every", type=int, default=1, help="every k-th position (a subsample)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    jobs = []
    suites = [x for s in a.suite for x in (DEV if s == "dev" else (s,))]
    for s in suites:
        items = load(s, a.data)[:: a.every]
        if a.limit:
            items = items[: a.limit]
        for elo in a.elo:
            for k, it in enumerate(items):
                jobs.append((s, k, it, elo, a.engine))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rows = []
    with mp.Pool(a.workers, initializer=_patch) as pool:
        for r in pool.imap_unordered(run_one, jobs, chunksize=1):
            rows.append(r)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary(rows)
    print(f"{len(rows)} positions in {time.time() - t0:.0f}s")


def summary(rows):
    agg = {}
    for r in rows:
        key = (r["suite"], int(r["elo"]))
        s, n = agg.get(key, (0, 0))
        agg[key] = (s + int(r["score"]), n + 1)
    for (suite, elo), (s, n) in sorted(agg.items()):
        top = 10 * n if suite == "sts" else n
        print(f"{suite:8s} {elo:5d} {s:6d}/{top:<6d} {100 * s / top:5.1f}%")


if __name__ == "__main__":
    main()
