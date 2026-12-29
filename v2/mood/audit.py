"""Many games against limited Stockfish: does the mood follow the real game, and does it stay sane?

Run from the folder that holds the `alexandrite` package you want to test (the repo, or before/):
    STOCKFISH=... python v2/mood/audit.py GAMES_PER_BAND OUT.json   (WORKERS=n processes, default 8)
    python audit.py --score OUT.json [OUT2.json ...]
"""
import json
import os
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, ".")
BANDS = (800, 1200, 1600, 2000)


def work(args):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fullgame
    band, seed = args
    sf_elo = max(1320, band)
    bot, board, bot_white = fullgame.play(band, sf_elo, seed)
    rows = fullgame.grade(bot, board, bot_white, band)
    return {"band": band, "seed": seed, "white": bot_white, "base": bot.state.base, "rows": rows,
            "result": board.result(claim_draw=True)}


def resumable(work, jobs, out, key, job_key=tuple):
    """Runs work(job) in a pool and saves each result as it lands, so a stopped run picks up where it left off."""
    part = Path(out + ".part")
    done = [json.loads(line) for line in part.open() if line.endswith("\n")] if part.exists() else []
    seen = {key(r) for r in done}
    with ProcessPoolExecutor(int(os.environ.get("WORKERS", 8))) as pool, part.open("a") as f:
        for fut in as_completed([pool.submit(work, j) for j in jobs if job_key(j) not in seen]):
            done.append(fut.result())
            f.write(json.dumps(done[-1]) + "\n")
            f.flush()
    json.dump(done, open(out, "w"))
    part.unlink()


def pct(xs):
    return f"{100 * sum(xs) / len(xs):.0f}% of {len(xs)}" if xs else "none"


def score(path):
    games = json.load(open(path))
    print(f"\n# {path}: {len(games)} games")
    for band in sorted({g["band"] for g in games}) + ["all"]:
        gs = [g for g in games if band == "all" or g["band"] == band]
        lv_c, lv_w, by_pos, felt, sound, real = [], [], {"lost": [], "unclear": [], "won": []}, [], [], []
        gloomy = cocky = n = 0
        resp6, resp_all, blun, alarm, jumps = [], [], [], [], []
        for g in gs:
            rows = g["rows"]
            for r in rows:
                n += 1
                lv_c.append(r["confidence"]); lv_w.append(r["sf"])
                by_pos["lost" if r["sf"] < 15 else "won" if r["sf"] > 85 else "unclear"].append(r["confidence"] - g["base"]["confidence"])
                gloomy += r["confidence"] < -0.3 and r["sf"] > 40
                cocky += r["confidence"] > 0.3 and r["sf"] < 30
                resp_all.append(r["respect"] - g["base"]["respect"])
            resp6.append(rows[min(12, len(rows) - 1)]["respect"] - g["base"]["respect"])
            for p, r in zip(rows, rows[1:]):
                jumps.append(abs(r["confidence"] - p["confidence"]))
                if r["by"] == "sf" and "swing" in r and abs(r["swing"]) < 14 and abs(p["sfp"]) < 8:
                    (sound if r["sfp"] - p["sfp"] < 0.2 else real).append(r["swing"])
                if r["by"] == "bot" and abs(p["sfp"]) < 8:
                    loss, regret = p["sfp"] - r["sfp"], r["nervousness"] - p["nervousness"] > 0.005
                    if loss >= 2:
                        blun.append(regret)
                    elif loss < 0.3:
                        alarm.append(regret)
        print(f"## {band}: {len(gs)} games, {n} plies")
        print(f"  confidence follows the position (rank corr with Stockfish win%): {st.correlation(lv_c, lv_w, method='ranked'):+.2f}")
        print("  confidence vs its baseline: " + ", ".join(f"{k} {st.mean(v):+.2f} (n={len(v)})" for k, v in by_pos.items() if v))
        print(f"  gloomy in a fine position {100 * gloomy / n:.1f}%, cocky in a bad one {100 * cocky / n:.1f}%")
        print(f"  felt gain on Stockfish's sound moves: median {st.median(sound) if sound else float('nan'):+.2f}, phantom (>0.3) {pct([s > 0.3 for s in sound])}; "
              f"on its real mistakes: median {st.median(real) if real else float('nan'):+.2f}")
        print(f"  respect vs baseline: after move 6 {st.mean(resp6):+.2f}, whole game {st.mean(resp_all):+.2f}")
        print(f"  own blunders (>=2 pawns) it felt: {pct(blun)}; regret on fine moves: {pct(alarm)}")
        print(f"  confidence jumps over 0.5 in one ply: {sum(j > 0.5 for j in jumps)} of {len(jumps)}")


def main():
    if sys.argv[1] == "--score":
        for path in sys.argv[2:]:
            score(path)
        return
    n, out = int(sys.argv[1]), sys.argv[2]
    resumable(work, [(b, s) for b in BANDS for s in range(n)], out, lambda g: (g["band"], g["seed"]))
    score(out)


if __name__ == "__main__":
    main()
