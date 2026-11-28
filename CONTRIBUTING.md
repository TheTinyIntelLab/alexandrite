# Tuning Alexandrite on your own machine

Tuning puts the bot on the same positions real players faced and adjusts each band's settings in `alexandrite/foresight.py` until the bot's mistakes match theirs. It's slow: every setting it tries means the bot plays every position again, and Stockfish grades every move. Stockfish only grades. Nothing it says goes into the engine.

The flow is fork, tune, open a pull request with the results.

On Windows, `tune.ps1` runs every step below for you, with heavier defaults. If an agent is doing the work, point it at [AGENTS.md](AGENTS.md) first: it has the full lay of the land, the rules and a runbook.

## 1. Set up

You need Python 3.14 (the FIDE download uses its built-in zstd) and [uv](https://docs.astral.sh/uv/).

```bash
git clone <your fork> alexandrite && cd alexandrite
uv sync
uv run pytest
```

Put Stockfish (19 is what the current numbers use) at `.engines/stockfish/stockfish-linux-x86-64-universal`, or point `STOCKFISH` at it.

## 2. Get the games

```bash
uv run python -m alexandrite.fetch --fide --months 6 --raw-dir ../fide
```

This saves FIDE-rated over-the-board games from the Lichess broadcast database (CC0) into `../fide/`, one PGN per month, about 30,000 games each. Lichess's Stockfish evals and `?!` marks are stripped on the way in. Six months is plenty, since tuning uses about 1,000 positions per band. If it stops, run it again and it carries on from the last month it finished.

## 3. Measure before tuning

```bash
uv run python -m alexandrite.tune ../fide --classical --bands 1600 2000 --check --positions 500 --depth 12
```

Save the table it prints. It compares the bot with the humans on held-out games: one game in ten, picked by its moves, which tuning never sees.

## 4. Tune

```bash
uv run python -m alexandrite.tune ../fide --classical --bands 1600 2000 --positions 1000 --depth 12 --timeout 14400 --apply
```

This uses every core, rewrites the two bands in `foresight.py` and writes the result table to `tuning.md`. As a rough guide, expect a few CPU-hours per band, divided by your core count. `--timeout` is the most seconds it spends on one band.

## 5. Check the result

```bash
uv run python -m alexandrite.tune ../fide --classical --bands 1600 2000 --check --positions 500 --depth 12
uv run python -m alexandrite.match 800 1200 1600 2000 2400 --games 10 --out matches
uv run pytest
```

The bot should now be closer to the humans on the held-out games, and in the band matches each band should still beat the one below it.

## 6. Open the pull request

Include `alexandrite/foresight.py`, `tuning.md` and `matches/`. In `tuning.md`, add the before and after tables from steps 3 and 5, your Stockfish version, your CPU, and how long the run took.

Leave out the game files, the Stockfish binary, and any change to the engine or the tests. Those belong in a separate pull request.

## Rules

- Stockfish is a referee only. Don't fit any evaluation weight to its scores or train anything on them.
- Tune only bands that have real players behind them. FIDE ratings start at 1400, so FIDE has no data for 1200 and below. Leave those bands alone (100 to 800 are already tuned on online games).
- 2400 and 3000 aren't worth tuning yet. The engine itself is the limit there, so tuning would just max out every setting.

## Reviewing a tuning pull request

```bash
gh pr checkout <number>
uv run pytest
uv run python -m alexandrite.tune <your fide pgns> --classical --bands 1600 2000 --check --positions 150 --depth 12
```

Your held-out games won't be the same as the contributor's, and 150 positions is noisy, so expect to land within a point or so of their "after" numbers, not on them exactly.
