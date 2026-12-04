"""Before/after table from two result folders written by run.py (one CSV per suite).

    uv run python bench/compare.py results/base results/new [results/stockfish]
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ORDER = ("bk", "wac", "ecm", "sts", "puzzles", "human")
NAMES = {"bk": "Bratko-Kopec", "wac": "Win at Chess", "ecm": "ECM", "sts": "STS points", "puzzles": "ChessBench puzzles (200 sample)",
         "human": "Human move match (750)"}


def load(folder):
    scores = Counter()
    samples = defaultdict(Counter)
    for s in ORDER:
        p = Path(folder) / f"{s}.csv"
        if not p.exists():
            continue
        with p.open(newline="") as csv_file:
            for r in csv.DictReader(csv_file):
                k = (s, int(r["elo"]))
                scores[k] += int(r["score"])
                samples[k][r["id"]] += 1
    return {k: (score, samples[k]) for k, score in scores.items()}


def main():
    base, new = load(sys.argv[1]), load(sys.argv[2])
    sf = load(sys.argv[3]) if len(sys.argv) > 3 else {}
    print("| Benchmark | Setting | Before | After | Change |" + (" Stockfish 19 |" if sf else ""))
    print("| --- | --- | ---: | ---: | ---: |" + (" ---: |" if sf else ""))
    incomplete = False
    settings = base.keys() | new.keys()
    for s in ORDER:
        for key in sorted(k for k in settings if k[0] == s):
            elo = key[1]
            setting = "player's rating" if elo == 0 else str(elo)
            if key not in base or key not in new:
                missing = "before" if key not in base else "after"
                print(f"{NAMES[s]} at {setting}: missing from {missing}", file=sys.stderr)
                incomplete = True
                continue
            (b, before_ids), (a, after_ids) = base[key], new[key]
            if before_ids != after_ids:
                print(f"{NAMES[s]} at {setting}: before and after position IDs differ "
                      f"({before_ids.total()} before, {after_ids.total()} after)", file=sys.stderr)
                incomplete = True
                continue
            n = before_ids.total()
            top = 10 * n if s == "sts" else n
            ref = ""
            if sf:
                score = next((score for (suite, _), (score, ids) in sf.items()
                              if suite == s and ids == before_ids), None)
                ref = f" {score}/{top} |" if score is not None else " |"
            print(f"| {NAMES[s]} | {setting} | {b}/{top} | {a}/{top} | {a - b:+d} |{ref}")
    return int(incomplete)


if __name__ == "__main__":
    sys.exit(main())
