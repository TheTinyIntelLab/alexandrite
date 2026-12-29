# Alexandrite v2: smaller, fewer parameters, more human

v2 has three goals: a smaller download, fewer numbers that decide a move, and more moves that match what people actually play. Most of the work needs a long run on a fast PC, so it's set up as one script plus a brief for coding agents (`AGENTS.md`).

## Where 1.1.0 stands

| What | 1.1.0 | Where the number comes from |
|---|---:|---|
| Human move match (Maia-2 test, 750 moves) | 271 (36.1%) | `benchmarks.md`. Stockfish 19 gets 308 |
| Habit prior, held-out top-1 | 36.7% | 1,599 weights trained on 80,000 positions |
| Numbers used to pick a move | about 1,713 | rules 57, habits 1,599, band table 48, bot weights 9 |
| Numbers shipped | 395,954 | the above plus `net.npz` (394,241), which only runs with `ALEXANDRITE_EVAL=net` |
| Wheel | 812 KB | `net.npz` is 771 KB of it |
| Engine download, Linux and Windows | 27 MB | numpy and OpenBLAS (56 MB unpacked) are most of it. The macOS engine is 14 MB |
| App download | 90 to 105 MB | mostly Stockfish, which rates the player's moves |
| Win at Chess, 1600 / 2000 / 2400 / 3000 | 120 / 130 / 128 / 127 | the top three bands play alike: same node cap, same breadth |
| 2400 against 2000 | 5.5 / 20 | `matches/fide-classical.md` |

## Targets

| What | Target |
|---|---|
| Human move match | 300 or more of 750 |
| Habit prior | beats a retrain of today's layout on the same new data, with 900 weights or fewer |
| Numbers shipped | about 1,000 or fewer (from 395,954) |
| Wheel | 60 KB or less, and numpy no longer installed with it |
| Engine download, Linux and Windows | about 10 MB |
| Bands | 1600 < 2000 < 2400 < 3000 on Win at Chess, and each band scores 60% or more against the one below over 40 games |
| Ratings | every band from 800 up gets a measured rating against Stockfish, with the score and game count shown |

Cutting parameters and gaining accuracy pull against each other, so the accuracy has to come from somewhere else. It comes from better data: 80,000 positions from a narrow set of games become about 200,000 or more from rated rapid and classical games across every rating from 400 to 2400+. With that much data, a smaller model that shares strength across squares should match or beat today's 1,599 weights. The run checks this instead of assuming it.

## What changes

### 0. A mood that changes play
This branch carries the mood fixes: negative confidence, high respect and nerves now reach the weights, depth cuts are smooth instead of a rounding cliff, mood nudges count in logits next to the habit prior, and a short post-blunder tilt makes play worse for a few moves. Today the real mood changes 13% of moves, against 42% for a new seed. The target is 25% or more at 800 to 1200 and 15% at 1600 to 2000, without breaking band order. Tilt fires too often so far. `v2/MOOD-RUNS.md` has the checks and the knobs.

### 1. Drop numpy and the unused net (size)
- `net.py`, `net.npz` and `train_net.py` go. The net is opt-in, loses to the rules on STS (204 vs 235 of 600), and is 99.6% of the shipped numbers. The paper and git history keep the experiment.
- `habits.npz` becomes a plain float32 file read with the standard library's `array` module. A list lookup is also about 3x faster than indexing numpy, though it's a small part of each move.
- numpy, scipy and the trainers move to a `train` dependency group. Playing needs only python-chess.
- Expected: the wheel shrinks from 812 KB to about 50 KB, and the Linux and Windows engines from 27 MB to about 10 MB. The app also loses about 15 MB.

### 2. A smaller habit prior trained on far more games (parameters and accuracy)
Today 1,536 of the 1,599 weights sit in four piece-by-square tables: from-square, to-square, to-square scaled by rating, and to-square scaled by how much of an endgame it is. The plan tries layouts that share weights across squares:

| Layout | Weights | Idea |
|---|---:|---|
| A, today | 1,599 | the baseline, retrained on the new data |
| B | about 1,000 | keep from and to; rating and endgame tables become piece x rank |
| C | about 590 | B, with from and to folded left-right (a-file = h-file) |
| D | about 500 | every table becomes piece x file plus piece x rank |

The rating also stops being one straight line (`(elo - 1500) / 500`). Five rating bins (centred on 600, 1000, 1400, 1800 and 2200) interact with the move flags, so a 600 and a 2200 player can weigh "it gives check" differently without one slope covering both.

Then a few cheap new flags, each kept only if it earns its place: move distance, moving a piece out of attack, capturing while ahead, and an "it's still the opening" flag (ply 16 or less).

The pick: the smallest layout within 0.3 points of the best held-out top-1. The trainer also has to stop building Python lists (today it needs about 50 KB of RAM per position, so 500,000 would take 25 GB) and build numpy arrays per chunk instead.

### 3. Separate the top bands (accuracy at the top)
- 1600, 2000, 2400 and 3000 all use breadth 10, 60 candidates and the same 33,000-node cap, so they finish the same depth. Give each band its own breadth, candidates and node budget, capped at 6 seconds a move on a laptop.
- `features.py` adds the tactic bonus on top of a search that has already seen the tactic. From horizon 5 up, shrink the bonus so it isn't counted twice.

### 4. Tune 400 to 1200 on many players
400 and 800 were tuned on about 450 games from one account, 37% of them 1-minute bullet. 1200 has never been tuned on humans. The Lichess month in the run fills that gap. 1600 and 2000 are checked again on FIDE classical games after step 3. 2400 and 3000 aren't tuned, since no human data sits behind them.

### 5. Measure every band
40 games per band against Stockfish limited to the band's rating, plus 40 games between neighbouring bands. These numbers go in the README and `benchmarks.md` in place of the old 10-game estimates.

## Also in v2, outside this run (app work)

- **App.** A Lite build without Stockfish (about 15 MB, no move ratings unless it finds a Stockfish), auto-save and resume, a hint button, keyboard play, a light theme, and signed macOS and Windows downloads (that one needs money: Apple $99 a year, Windows certificates from about EUR 49).

## Order

0, then 1, 2, 3, 4 and 5. The mood comes first so later steps measure a settled bot. Step 1 changes the habit file format, so it comes before the retrain. The tuning in step 4 reads the band settings that step 3 changes. The ratings come last, after every change to how the bot plays.

## The run

`v2/run.py` does the long parts: it downloads the games, retrains the habit prior, grades the bot against held-out human games, plays the rating ladder and runs the tests. Every result lands in `runs/<label>/summary.md`. `AGENTS.md` says what to run when, and what an agent changes in between.
