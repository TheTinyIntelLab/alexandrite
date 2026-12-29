# Alexandrite v2: a brief for agents

Read all of this before you run or change anything. You're here to carry out `v2/PLAN.md` on a fast PC: run the measurements, make the code changes in order, check each against its pass bar, and open one pull request to `main`.

## What Alexandrite is

A chess engine that tries to play like a person of a chosen rating. It doesn't predict moves the way Maia does. It has a small search of its own, a few habits of attention, a learned habit prior over moves, and a four-number mood (confidence, nervousness, risk, respect) that bends how it looks at the board. A "band" (100, 400, 800, 1200, 1600, 2000, 2400, 3000) is one row of settings in `alexandrite/foresight.py`. Band names are targets, not measured ratings. Plain Python with python-chess. No GPU.

## The rules

A pull request that breaks one gets closed.

1. **Stockfish is a referee, never a teacher.** It grades moves and plays rating anchors, nothing else. Don't fit or train anything on Stockfish scores, don't let it pick the bot's moves, and don't import `judge.py` from anything the bot runs at play time.
2. **Strip engine output from game data.** Lichess games carry Stockfish evals in comments and `?!`/`??` marks made from them. `v2/run.py` and `fetch.py` strip both. Any new data source strips them too.
3. **The Maia-2 test set is test-only.** Never train or tune on it. Tune with `--suite hdev` (a separate dev sample from the same file). Report `--suite human`.
4. **Don't commit data, weights you didn't mean to ship, or binaries.** No PGN or game files, no Stockfish, no `runs/`, no `.venv/`.
5. **Don't edit tests to make them pass.** If a change breaks a test and you believe the test is wrong, say why in the pull request and change it in its own commit.
6. **Don't change the 1.0 surface.** The scripts, flags and UCI options pinned in `tests/test_surface.py` stay as they are.
7. **Change the mood only through the knobs in `v2/MOOD-RUNS.md`** (`state.py`, and the mood code in `bot.py`), one knob per commit, each checked by the mood runs.
8. **Commits:** small, one logical change each, lowercase, no trailing period (`fold the habit tables left to right`). No `Co-Authored-By` trailers and no "Generated with" lines, in commits or the pull request.
9. **Writing:** plain language, short sentences, no em dashes, no hype. This covers the pull request, `tuning.md`, `benchmarks.md` and code comments.

## Repository map

```
alexandrite/
  engine.py        alpha-beta search with a node budget; evaluation comes from rules.py
  rules.py         the evaluation: 57 weights fitted to who won 96,000 classical games
  foresight.py     PROFILE, one row of settings per band. tune.py rewrites it
  bot.py           picks a move: candidates, glance, search, softmax. NODES and HABIT_BETA live here
  habits.py        the habit prior: a linear score per legal move from simple facts about it
  train_habits.py  fits habits.py to moves people played (conditional logit, L-BFGS)
  features.py      personality terms (threats, activity, tactics) added to the search score
  state.py         the mood (leave alone)
  tune.py          tunes bands against held-out human games, Stockfish grading
  calibrate.py     bands against Stockfish at a limited rating
  match.py         bands against each other
  net.py, train_net.py   the opt-in learned eval. Task 1 deletes them
bench/run.py       benchmark suites: human, hdev, wac, sts, ...
packaging/         PyInstaller builds of the app and the engine
v2/PLAN.md         what v2 changes and why. Read it
v2/run.py          the runner
v2/MOOD-RUNS.md    the mood checks and their knobs; v2/mood/ holds the scripts
```

## Setup

You need git, [uv](https://docs.astral.sh/uv/), and a few GB of free disk next to the repo.

```
git clone https://github.com/TheTinyIntelLab/alexandrite
cd alexandrite
git switch v2
uv run --python 3.14 --with scipy python v2/run.py --smoke
```

The smoke run does every step on a little data in about 15 minutes. It downloads Stockfish 19 into `.engines/` if `STOCKFISH` isn't set. Results go to `runs/smoke/summary.md`.

**Benchmark data.** The bench step needs `maia2_test.csv`, `WAC_sje.epd` and `sts.epd` in `../data` (or pass `--bench-data PATH`). Use the same files as the 1.0 benchmark report. `maia2_test.csv` is the Maia-2 example test set (github.com/CSSLab/maia2). Missing files are skipped with a warning, but the human match is the main number, so get that one.

## The work, in order

Every step below ends with a check. Write down the numbers. They go in the pull request.

### 0. The "before" run (unattended, hours)

```
uv run --python 3.14 --with scipy python v2/run.py
```

It streams one Lichess month (rated rapid and classical games, no bots, up to 10,000 games per 200-point rating band, stopping after 20 million games read), fetches 12 months of FIDE classical games, then benchmarks the bot, retrains today's habit layout on 100,000 of the new positions (about 5 GB of RAM) and grades the bot against held-out games. Downloads go to `../v2-data`. A stopped run picks up from the last finished step when you start it again. Nothing in the repo changes.

`runs/before/summary.md` holds the baseline. Its habits number is a first look at today's layout on the new games. It isn't comparable with the old 36.7%, which came from different data. The real bar is layout A in task 2, trained on the same positions as the others.

### M. The mood runs (1 to 2 hours, plus a rerun per knob)

Follow `v2/MOOD-RUNS.md` until every pass bar there holds, or you've tried each knob once. Do this before task 1, because tasks 2 to 5 measure a bot whose mood is settled.

### 1. Drop numpy and the net (PLAN step 1)

- Delete `net.py`, `net.npz` and `train_net.py`, plus the `ALEXANDRITE_EVAL=net` branch in `engine.py` and their tests. Remove `net.npz` from `packaging/build.py`.
- Store the habit weights as raw little-endian float32 (`habits.bin`). Load them with `array("f", path.read_bytes())`. Convert the current `habits.npz` once, with no change in values. Keep the file in the wheel (check `pyproject.toml` package data).
- Move numpy to a `train` dependency group with scipy. `tune_rules.py` and `train_habits.py` import numpy inside functions or say how to install the group.
- Update `v2/run.py`'s habits step if the trainer's output name changes.

Check: `uv run pytest -q` passes. `uv build` gives a wheel of 60 KB or less whose metadata lists only `chess`. `uv run python bench/run.py --suite human --elo 0` gives exactly the same score as before (same weights, same seeds). Build the engine with `uv run --with pyinstaller python packaging/build.py` and note its size.

### 2. The habit prior (PLAN step 2)

1. Make `train_habits.py` build numpy arrays per chunk instead of Python lists. Today it takes about 50 KB of RAM per position, so 500,000 positions would need 25 GB. Aim for under 8 GB and note the peak.
2. Add a way to train each layout in `v2/PLAN.md` (A to D) on the same positions and the same held-out games. Every layout goes through the same `move_features` path. Don't fork the feature code per layout.
3. Train A to D on `../v2-data/lichess` with `--positions 500000`. Print held-out top-1 and log loss, overall and per rating band (under 1000, 1000 to 1600, 1600 to 2000, 2000 and up).
4. Pick the smallest layout within 0.3 points of the best held-out top-1.
5. Swap the straight rating line for the five rating bins, then try the new flags one at a time. Keep a flag only if it adds 0.2 points or more held-out top-1.
6. Ship the winner as `habits.bin`. Re-tune `HABIT_BETA` in `bot.py` on `--suite hdev` at 800, 1200, 1600 and 2000, one value per band if that helps.

Check: held-out top-1 beats layout A on the same positions, with 900 weights or fewer. `bench/run.py --suite human --elo 0` gives 300 or more of 750 (271 today). If both can't hold, ship the more accurate layout and say so in the pull request.

### 3. Separate the top bands (PLAN step 3)

- Give 1600, 2000, 2400 and 3000 their own breadth, candidates and node budget. A move must take 6 seconds or less on this PC at 3000. Note the time per move (`bench/run.py` prints `secs` per position).
- From horizon 5 up, shrink `WEIGHTS["tactic"]` so the search and the bonus don't count the same tactic twice.

Check: `bench/run.py --suite wac --elo 1600 2000 2400 3000` rises with the band. `python -m alexandrite.match 1600 2000 2400 3000 --games 40` gives the higher band 60% or more in every pairing. `--suite human --elo 0` doesn't fall more than 5 below step 2.

### 4. Tune (PLAN step 4)

```
uv run --python 3.14 python -m alexandrite.tune ../v2-data/lichess --bands 400 800 1200 --positions 3000 --depth 16 --every-setting --apply
uv run --python 3.14 python -m alexandrite.tune ../v2-data/fide --classical --bands 1600 2000 --positions 3000 --depth 16 --every-setting --apply
```

Add `--workers N` and `--timeout` (seconds per band) to fit the PC. Tuning only edits `foresight.py` and writes `tuning.md`. Keep both `tuning.md` tables (Lichess and FIDE) in the final file.

Check: `v2/run.py --label after --steps check` shows the bot's mistake rates closer to the humans' than `runs/before` for each tuned band.

### 5. The "after" run (unattended, hours)

```
uv run --python 3.14 --with scipy python v2/run.py --label after --steps setup bench check ladder test
```

The ladder plays 40 games per band against Stockfish at the band's rating (Stockfish's floor is 1320) and 40 games between neighbouring bands.

Then update the docs from `runs/after/summary.md`:
- `benchmarks.md`: the new human, WAC and STS numbers next to 1.1.0's.
- `matches/`: replace `matches/stockfish/` and the band match results with the ladder's `results.md` files and PGNs.
- `README.md`: the Results paragraph. Keep the layout.
- `CHANGELOG.md`: a `2.0.0 (unreleased)` entry in the existing style. Leave the version number in `pyproject.toml` alone.

## The pull request

1. Last commit: `git rm -r AGENTS.md CLAUDE.md v2` with the message `drop the v2 runbook`. These files are for this run only and don't belong on `main`.
2. Push the branch and open the pull request against `main`, titled `v2: mood that changes play, smaller habit prior, no numpy, separate top bands, tuned low bands`.
3. Body: one short paragraph per task saying what changed, then this table filled from `runs/before` and `runs/after`, then the machine line from the summary.

| What | 1.1.0 | v2 |
|---|---:|---:|
| Human move match (of 750) | 271 | |
| Habit prior held-out top-1 (new data) | layout A: | |
| Habit weights | 1,599 | |
| Numbers shipped | 395,954 | |
| Wheel | 812 KB | |
| Engine download (this OS) | 27 MB | |
| WAC 1600 / 2000 / 2400 / 3000 | 120 / 130 / 128 / 127 | |
| Each band against the one below (40 games) | | |
| Band ratings against Stockfish | | |
| Moves the mood changes, 800-1200 / 1600-2000 | `-onmain` numbers | |
| Tilt above 0.2, 800-1200 | | |

Say plainly where a target was missed. A missed target with honest numbers is fine. A hidden one isn't.

## If something breaks

- A step failed: read `runs/<label>/<step>.log`, fix the cause, then rerun that step with `--steps <step> --redo`.
- The Lichess download is slow: the database server limits speed. Let it run, or pass `--max-read` with a smaller number. The 2400+ band is rare (about 1 game in 5,000), so it may end up short. That's fine.
- Out of memory in the habits step: lower `--positions` and note it.
- Unsure whether a change breaks a rule above: don't make it. Ask in the pull request.
