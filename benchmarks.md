# Benchmarks: before and after `bench-improvements`

Same positions and scoring rules as the Stockfish 19 comparison: 1 thread, 33,000 nodes per move for the bot's own search.
"Before" is `main` at cceb7cf; "after" is this branch. Harness: `bench/run.py` (results as CSV per suite),
table: `bench/compare.py before/ after/ stockfish/`. A/B games: `bench/ab.py`.

Samples (fixed, identical for every column): Bratko-Kopec 24, Win at Chess 300 (sje revision), ECM 879,
STS 1-15 1,500 positions (points as in the STS files, max 10 each), DeepMind ChessBench puzzles 200
(`random.Random(0).sample` of the 10k file), human moves 750 Maia-2 test rows (ply > 10, 250 per rating group).
The bot is seeded by position index, so a run is repeatable; `BENCH_SEED` shifts the seeds.
Stockfish 19 is a reference column only; it never feeds the bot.

Note: my reproduction of the classic rows differs slightly from the numbers in the original image
(for example BK 2/24 rather than 4/24 at 1200) because the bot is stochastic and the seeds differ.
Both columns below come from the same harness and seeds.

## Results (seed 0, final commit)

Stockfish 19 was run at 3000 only (its column repeats the same value on every row of a suite).
Rows measured on the final commit: BK, WAC and puzzles at all 8 bands; ECM and STS at 1200; human at the
player's rating and 1200. The remaining rows (ECM and STS 2000/3000, human 1600 to 3000) are from the
candidate commit 8729748, which differs from the final code only in the safety-gated habit pull and
capture-search pruning on 5+ ply looks. The 1600 human row with the gated fix was re-measured at 271, the same.

| Benchmark | Setting | Before | After | Change | Stockfish 19 |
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
| ECM | 2000 | 154/879 | 158/879 | +4 | 585/879 |
| ECM | 3000 | 159/879 | 158/879 | -1 | 585/879 |
| STS points | 1200 | 4254/15000 | 5333/15000 | +1079 | 12595/15000 |
| STS points | 2000 | 5385/15000 | 5880/15000 | +495 | 12595/15000 |
| STS points | 3000 | 5352/15000 | 5723/15000 | +371 | 12595/15000 |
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
| Human move match (750) | 2000 | 251/750 | 271/750 | +20 | 308/750 |
| Human move match (750) | 2400 | 243/750 | 261/750 | +18 | 308/750 |
| Human move match (750) | 3000 | 249/750 | 257/750 | +8 | 308/750 |

## A/B games against the previous version

`bench/ab.py`: 10 balanced openings, each played with both colours (20 games per band), moods on,
1 thread / 33k nodes per move each side; Stockfish only adjudicates finished-but-unresolved games.
Played with commit 8729748 (before the late fixes: safety-gated habit pull and capture-search pruning only on 5+ ply looks, which change only low bands and rare blunder paths). Not replayed on the final commit.

| Band | New version's points | Score | W / D / L | Elo difference (approx.) |
| --- | ---: | ---: | --- | ---: |
| 1200 | 15 / 20 | 0.75 | 15 / 0 / 5 | +191 |
| 2000 | 13 / 20 | 0.65 | 12 / 2 / 6 | +108 |
| 3000 | 14.5 / 20 | 0.73 | 14 / 1 / 5 | +168 |

20 games per band is a small sample (roughly ±150 Elo at 95%), but all three bands point the same way.

## What changed and what each change was worth

Development sets, kept apart from the reported samples: BWTC every 5th (201), MES every 6th (210),
200 other ChessBench puzzles (pdev), 300 other Maia-2 rows (hdev).

### Not architectural (the bot's pipeline is unchanged)

| Change | Measured effect |
| --- | --- |
| Search refinements in `engine.py`: PVS, late move reductions, null move, check extension, history/killer ordering with losing captures after quiet moves, capture-search pruning of losing/futile captures, mate-distance-safe transposition table, root window for moves the softmax would ignore, use of a partial last iteration | Depth reached at 3000 within 33k nodes: 3.75 -> 5.15 plies; same 401 positions in 287 s instead of 940 s. Each switchable by name (`ALEXANDRITE_OFF=lmr,null,...`) |
| Capture-search pruning only on looks of 5+ plies (`QPRUNE_FROM`) | ECM@1200 (220-position probe) 21 -> 26; full ECM@1200 83 -> 89 (the gated-habit fix is in that number too) |
| Mate-score clamp fix in `bot.py` (score relative to the best move before clamping) | Without it, the root window made every move clamp to the same value next to a mate: pdev@3000 144 -> 65. Also fixes a latent mate-in-N vs mate-in-N+1 tie in the original |
| Evaluation as named terms × weights (`rules.py`); the hand-set weights reproduce the old evaluation exactly (max diff 2e-14) | No change by itself; makes fitting possible |
| Weights fitted to FIDE classical OTB results (`tune_rules.py`, 96k games, 579k quiet positions, both players FIDE >= 1800) | Held-out log loss 0.6353 -> 0.6277. Dev tactics sum at 1200/3000: hand weights 567, Lichess-rapid fit 576, FIDE fit 579 |
| Harness fixes: EPD parsing (numeric fields, unquoted ids), seeded repeatable runs, `BENCH_PATCH`, `BENCH_SEED` | Needed for any of this to be measured |

### Architectural (new parts, wired in around the mood)

| Change | Measured effect |
| --- | --- |
| `habits.py`: a learned move-habit prior (1,599-weight logistic model over move features, conditioned on rating and phase; trained with `train_habits.py` on Maia-2 training games, no overlap with the test rows). Held-out top-1 36.7% on its own | Orders the noticed candidates inside each attention group: human match@1200 238 -> 266 with it (s10 vs s7) |
| Habit log-odds added to the softmax (`HABIT_BETA = 1.5`), only when the bot checked the reply that move | hdev: beta 0 103, 1.0 109, 1.5 113, 2.5 112. Gating on the safety check restores mood-driven blunders (300 band hangs the queen in 9/200 seeds instead of 0/200; `tests/test_bot.py::test_weak_bot_sometimes_does` was failing without it) |

### Tried and dropped

| Experiment | Result |
| --- | --- |
| History-heuristic ordering with losing captures last | pdev@3000 144 -> 136; pushed key moves past the breadth cut. Replaced by the ordering above (`ALEXANDRITE_ON=order` keeps the old experiment) |
| Habits not ordering candidates (`HABIT_ORDER = False`) | ECM@1200 probe unchanged (26 vs 26), human match@1200 266 -> 238. Reverted |
| Habit weight 0.75 or 0 at 1200 | ECM probe 26 / 25 vs 26: no effect on tactics, so no per-band weight |
| Weights fitted to Lichess rapid (Maia-2) games | Held-out log loss 0.5962 -> 0.5916 on Lichess, dev tactics 576 vs 579 for the FIDE fit; FIDE fit kept (any weight file loads with `ALEXANDRITE_RULES=path.json`) |
| Single-feature search ablations at 1200 (lmr, null, pvs, window, partial) | No effect at 3-ply looks (21 each vs 21) |

## Known regressions and noise

- **ECM at 1200** is still below the old version (89 vs 117 over all 879; 26 vs 33 on the 220-position probe). The probes put most of the gap on the
  combination of the human-habit short list and the new search at 3-ply looks; no single switch
  closes it (hand weights 28, old search 27, no habit order 26, base 33 on the 220-position probe).
  Turning the habits off would cost most of the human-matching gain at the default band, so it stays.
- **Win at Chess at 1200** (seed 0) is noise: over four seeds the old version averages 63.0/300 and
  the new one 62.5/300.
- Bratko-Kopec is 24 positions; ±1 at a band is noise (4-seed mean at 1200: 1.75 old vs 1.25 new).

## Multi-seed rows at 1200 (seeds 0, 1000, 2000, 3000; commit 8729748)

| Suite | Before (mean) | After (mean) |
| --- | ---: | ---: |
| Win at Chess /300 | 63.0 (69, 62, 58, 63) | 62.5 (60, 66, 65, 59) |
| Bratko-Kopec /24 | 1.75 | 1.25 |
| ChessBench puzzles /200 | 100.75 | 105.75 |

## The emotions core

`state.py` (mood vector of confidence, nervousness, risk and respect; its reactions, decay, squash and
`bend`) is byte-identical to `main`. In `bot.py`, `bend()` still reshapes the band profile and the
feature weights before every move, `observe()` and `regret()` still judge every move with the bot's
own engine at its own depth, and the mood still decides how far the bot looks, how many moves it
considers, whether it checks the reply and how hot the softmax is. The new parts all sit inside that
loop: the search and the fitted weights make the engine the mood judges with more accurate, and the
habit prior is added to the same softmax the mood heats or cools, only when the mood let the bot
check the reply. All state tests pass (`uv run pytest`).

## Reproducing

```
uv run python bench/run.py --data DATA --suite bk wac puzzles --elo 1200 3000 --out results/new/x.csv
uv run python bench/compare.py results/base results/new results/stockfish
uv run python bench/ab.py --help
```
Data files are not in the repo: Bratko-Kopec and WAC/ECM EPDs (sje revision), STS 1-15 (v3),
DeepMind `searchless_chess` puzzles.csv, the Maia-2 example test set.
