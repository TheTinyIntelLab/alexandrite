# Tuning Alexandrite on your own machine

Tuning puts the bot on positions real players faced and searches for band settings that bring its average loss and blunder rate closer to theirs. Every trial runs the bot across the sample again, with Stockfish grading the moves.

Start from an up-to-date `main` in your fork or in the upstream repository if you have write access. Use a branch for the pull request. For the full Windows run, follow [the runbook](AGENTS.md#runbook). The commands below are a smaller run you can perform by hand.

## 1. Set up

You need Python 3.14 (the FIDE download uses its built-in zstd) and [uv](https://docs.astral.sh/uv/).

```bash
git clone <your fork> alexandrite && cd alexandrite
uv sync --python 3.14
uv run --python 3.14 pytest
```

Put Stockfish (19 is what the current numbers use) at `.engines/stockfish/stockfish-linux-x86-64-universal`, or point `STOCKFISH` at it.

## 2. Get the games

```bash
uv run --python 3.14 python -m alexandrite.fetch --fide --months 6 --raw-dir ../fide
```

This saves FIDE-rated over-the-board games from the Lichess broadcast database (CC0) into `../fide/`, one PGN per month, about 30,000 games each. Lichess's Stockfish evals and `?!` marks are stripped on the way in. Six months is plenty, since tuning uses about 1,000 positions per band. If it stops, run it again and it carries on from the last month it finished.

## 3. Measure before tuning

```bash
uv run --python 3.14 python -m alexandrite.tune ../fide --classical --bands 1600 2000 --check --positions 500 --depth 12
```

Save the table it prints. It compares the bot with the humans on held-out games: one game in ten, picked by its moves, which tuning never sees.

## 4. Tune

```bash
uv run --python 3.14 python -m alexandrite.tune ../fide --classical --bands 1600 2000 --positions 1000 --depth 12 --timeout 14400 --apply
```

This writes candidate profiles to `foresight.py` and saves the result table to `tuning.md`. The tuner may also adjust higher bands to preserve the ordering of individual settings. It checks the time limit between groups of trials, so a band can run past `--timeout` while it finishes a group. The search has no checkpoints.

## 5. Check the result

```bash
uv run --python 3.14 python -m alexandrite.tune ../fide --classical --bands 1600 2000 --check --positions 500 --depth 12
uv run python -m alexandrite.match 800 1200 1600 2000 2400 --games 10 --out matches
uv run pytest
uv build
```

Use the same data and check arguments as before tuning. Compare each band's distance from the human benchmark and flag any adjacent pairing the higher band ties or loses.

## 6. Open the pull request

Include `alexandrite/foresight.py`, `tuning.md` and `matches/`. In `tuning.md`, add the before and after tables from steps 3 and 5, your Stockfish version, your CPU, and how long the run took.

Keep downloaded games, raw replay files from the run, build output, logs, and Stockfish local. Include the match scores in Markdown. Engine and test changes belong in separate pull requests.

## Rules

- Stockfish is a referee only. Don't fit any evaluation weight to its scores or train anything on them.
- Tune only bands that have real players behind them. FIDE ratings start at 1400, so FIDE has no data for 1200 and below. Leave those bands alone (100 to 800 are already tuned on online games).
- 2400 and 3000 aren't worth tuning yet. The engine itself is the limit there, so tuning would just max out every setting.

## Reviewing a tuning pull request

```bash
gh pr checkout <number>
uv run pytest
uv run --python 3.14 python -m alexandrite.tune ../fide --classical --bands 1600 2000 --check --positions 150 --depth 12
```

A 150-position check is a quick sanity check. To reproduce the reported numbers, use the same game months, Stockfish version and depth, and sample size.
