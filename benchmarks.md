# Alexandrite benchmarks

Alexandrite 1.0.0 runs on one thread with a 33,000-node search budget per move.

The fixed samples are 24 Bratko-Kopec positions, 300 Win at Chess positions, 879 ECM positions, 1,500 STS positions, 200 DeepMind ChessBench puzzles and 750 held-out Maia-2 positions. STS awards up to 10 points per position. The Maia-2 sample includes 250 positions per rating group after the first 10 plies. The ChessBench sample uses `random.Random(0).sample` on the 10,000-puzzle file.

## Results at seed 0

| Benchmark | Setting | Alexandrite 1.0.0 |
| --- | --- | ---: |
| Bratko-Kopec | 100 | 2/24 |
| Bratko-Kopec | 400 | 2/24 |
| Bratko-Kopec | 800 | 2/24 |
| Bratko-Kopec | 1200 | 3/24 |
| Bratko-Kopec | 1600 | 4/24 |
| Bratko-Kopec | 2000 | 4/24 |
| Bratko-Kopec | 2400 | 4/24 |
| Bratko-Kopec | 3000 | 4/24 |
| Win at Chess | 100 | 51/300 |
| Win at Chess | 400 | 60/300 |
| Win at Chess | 800 | 62/300 |
| Win at Chess | 1200 | 64/300 |
| Win at Chess | 1600 | 120/300 |
| Win at Chess | 2000 | 130/300 |
| Win at Chess | 2400 | 128/300 |
| Win at Chess | 3000 | 127/300 |
| ECM | 1200 | 89/879 |
| STS points | 1200 | 5333/15000 |
| ChessBench puzzles (200 sample) | 100 | 83/200 |
| ChessBench puzzles (200 sample) | 400 | 98/200 |
| ChessBench puzzles (200 sample) | 800 | 100/200 |
| ChessBench puzzles (200 sample) | 1200 | 105/200 |
| ChessBench puzzles (200 sample) | 1600 | 129/200 |
| ChessBench puzzles (200 sample) | 2000 | 131/200 |
| ChessBench puzzles (200 sample) | 2400 | 131/200 |
| ChessBench puzzles (200 sample) | 3000 | 136/200 |
| Human move match (750) | player's rating | 271/750 |
| Human move match (750) | 1200 | 261/750 |
| Human move match (750) | 1600 | 271/750 |

## Reproducing

```bash
uv run python bench/run.py --data DATA --suite bk wac ecm sts puzzles human --elo 1200 --out results/alexandrite-v1.csv
uv run python bench/run.py --data DATA --suite human --elo 0 --out results/alexandrite-v1-human.csv
```

`bench/run.py` writes scores to CSV and seeds each position by index. For human move matching, `--elo 0` uses the recorded player rating. Set `BENCH_SEED` to shift the seeds. To run all six suites, use `--suite bk wac ecm sts puzzles human` and supply the Bratko-Kopec, Win at Chess and ECM EPDs, STS 1-15 v3, DeepMind's `searchless_chess` `puzzles.csv`, and the Maia-2 example test set. The repository keeps the benchmark code and results. Retrieve the inputs from their original sources.
