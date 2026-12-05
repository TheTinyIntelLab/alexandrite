# Alexandrite benchmarks

These results compare the engine shipped in Alexandrite 1.0.0 with the previous engine on the same positions and seeds. Version 1.0.0 uses the same engine and checkpoint as 0.2.0, so the original measurements carry forward. Alexandrite uses one thread and a 33,000-node search budget per move. Stockfish 19 runs without an Elo cap as an external reference for each suite.

The fixed samples are 24 Bratko-Kopec positions, 300 Win at Chess positions, 879 ECM positions, 1,500 STS positions, 200 DeepMind ChessBench puzzles and 750 held-out Maia-2 positions. STS awards up to 10 points per position. The Maia-2 sample includes 250 positions per rating group after the first 10 plies. The ChessBench sample uses `random.Random(0).sample` on the 10,000-puzzle file.

## Results at seed 0

| Benchmark | Setting | Previous engine | Alexandrite 1.0.0 | Change | Stockfish 19 |
| --- | --- | ---: | ---: | ---: | ---: |
| Bratko-Kopec | 100 | 0/24 | 2/24 | +2 | 17/24 |
| Bratko-Kopec | 400 | 1/24 | 2/24 | +1 | 17/24 |
| Bratko-Kopec | 800 | 1/24 | 2/24 | +1 | 17/24 |
| Bratko-Kopec | 1200 | 2/24 | 3/24 | +1 | 17/24 |
| Bratko-Kopec | 1600 | 4/24 | 4/24 | +0 | 17/24 |
| Bratko-Kopec | 2000 | 4/24 | 4/24 | +0 | 17/24 |
| Bratko-Kopec | 2400 | 5/24 | 4/24 | -1 | 17/24 |
| Bratko-Kopec | 3000 | 5/24 | 4/24 | -1 | 17/24 |
| Win at Chess | 100 | 43/300 | 51/300 | +8 | 236/300 |
| Win at Chess | 400 | 45/300 | 60/300 | +15 | 236/300 |
| Win at Chess | 800 | 59/300 | 62/300 | +3 | 236/300 |
| Win at Chess | 1200 | 69/300 | 64/300 | -5 | 236/300 |
| Win at Chess | 1600 | 112/300 | 120/300 | +8 | 236/300 |
| Win at Chess | 2000 | 116/300 | 130/300 | +14 | 236/300 |
| Win at Chess | 2400 | 124/300 | 128/300 | +4 | 236/300 |
| Win at Chess | 3000 | 124/300 | 127/300 | +3 | 236/300 |
| ECM | 1200 | 117/879 | 89/879 | -28 | 585/879 |
| STS points | 1200 | 4254/15000 | 5333/15000 | +1079 | 12595/15000 |
| ChessBench puzzles (200 sample) | 100 | 62/200 | 83/200 | +21 | 198/200 |
| ChessBench puzzles (200 sample) | 400 | 90/200 | 98/200 | +8 | 198/200 |
| ChessBench puzzles (200 sample) | 800 | 89/200 | 100/200 | +11 | 198/200 |
| ChessBench puzzles (200 sample) | 1200 | 98/200 | 105/200 | +7 | 198/200 |
| ChessBench puzzles (200 sample) | 1600 | 122/200 | 129/200 | +7 | 198/200 |
| ChessBench puzzles (200 sample) | 2000 | 124/200 | 131/200 | +7 | 198/200 |
| ChessBench puzzles (200 sample) | 2400 | 123/200 | 131/200 | +8 | 198/200 |
| ChessBench puzzles (200 sample) | 3000 | 121/200 | 136/200 | +15 | 198/200 |
| Human move match (750) | player's rating | 243/750 | 271/750 | +28 | 308/750 |
| Human move match (750) | 1200 | 205/750 | 261/750 | +56 | 308/750 |
| Human move match (750) | 1600 | 244/750 | 271/750 | +27 | 308/750 |

## What the results show

With the engine set to each player's rating, human move matching rose from 243 to 271 out of 750. The release combines faster search, evaluation weights fitted to FIDE classical results and a learned move-habit prior. The combined comparison measures their joint effect.

At 1200, ECM fell from 117 to 89 solved positions. Win at Chess also fell at that setting on seed 0, from 69 to 64. Bratko-Kopec has only 24 positions, so one position can move the score by more than four percentage points.

## Reproducing

```bash
uv run python bench/run.py --data DATA --suite bk wac puzzles --elo 1200 3000 --out results/new/x.csv
uv run python bench/compare.py results/base results/new results/stockfish
```

`bench/run.py` writes one CSV per suite and seeds each position by index. Set `BENCH_SEED` to shift the seeds. To run all six suites, use `--suite bk wac ecm sts puzzles human` and supply the Bratko-Kopec, Win at Chess and ECM EPDs, STS 1-15 v3, DeepMind's `searchless_chess` `puzzles.csv`, and the Maia-2 example test set. The repository keeps the benchmark code and results. Retrieve the inputs from their original sources.
