"""Before/after table from two result folders written by run.py (one CSV per suite).

    uv run python bench/compare.py results/base results/new [results/stockfish]
"""
import csv
import sys
from pathlib import Path

ORDER = ("bk", "wac", "ecm", "sts", "puzzles", "human")
NAMES = {"bk": "Bratko-Kopec", "wac": "Win at Chess", "ecm": "ECM", "sts": "STS points", "puzzles": "ChessBench puzzles (200 sample)",
         "human": "Human move match (750)"}


def load(folder):
    out = {}
    for s in ORDER:
        p = Path(folder) / f"{s}.csv"
        if not p.exists():
            continue
        with p.open(newline="") as csv_file:
            for r in csv.DictReader(csv_file):
                k = (s, int(r["elo"]))
                a, n = out.get(k, (0, 0))
                out[k] = (a + int(r["score"]), n + 1)
    return out


def main():
    base, new = load(sys.argv[1]), load(sys.argv[2])
    sf = load(sys.argv[3]) if len(sys.argv) > 3 else {}
    print("| Benchmark | Setting | Before | After | Change |" + (" Stockfish 19 |" if sf else ""))
    print("| --- | --- | ---: | ---: | ---: |" + (" ---: |" if sf else ""))
    for s in ORDER:
        for (ss, elo) in sorted(k for k in new if k[0] == s):
            if (ss, elo) not in base:
                continue
            (b, n), (a, after_n) = base[(ss, elo)], new[(ss, elo)]
            if after_n != n:
                raise SystemExit(f"{NAMES[s]} at {elo}: before has {n} positions, after has {after_n}")
            top = 10 * n if s == "sts" else n
            setting = "player's rating" if elo == 0 else str(elo)
            ref = ""
            if sf:
                v = next((sf[k] for k in sf if k[0] == s), None)
                ref = f" {v[0]}/{10 * v[1] if s == 'sts' else v[1]} |" if v else " |"
            print(f"| {NAMES[s]} | {setting} | {b}/{top} | {a}/{top} | {a - b:+d} |{ref}")


if __name__ == "__main__":
    main()
