# alexandrite

A chess engine that plays like a person of a chosen Elo. It does not copy move statistics and it has no trained model. Every move is picked from a vector of features, weighted by a small emotional state.

## How it picks a move

1. `tactics.py` finds forks, pins, discovered attacks and mates, each tagged with how many plies until it pays off.
2. `features.py` turns every legal move into a vector: material, safety, threat, tactic, king safety, activity, structure, sharpness, simplify.
3. `foresight.py` sets how far the bot sees for its Elo (horizon, breadth, how often it spots a quiet tactic, how often it checks that a move is safe). A low band cannot see a fork or mate setup that a higher band sees.
4. `state.py` holds confidence, nervousness, risk and respect. They move with how good the opponent's moves look to the bot, small for small swings and big for big ones, then bend the profile and the weights.
5. `bot.py` scores each candidate, then picks with a softmax. Low bands pick more randomly.

Stockfish (`judge.py`) only grades finished games and anchors strength in `calibrate.py`. The bot never calls it.

## Run

```
uv sync
python -m alexandrite.gui                        # play it in your browser at http://localhost:8765
python -m alexandrite.play                       # UCI engine, setoption name UCI_Elo value 1200
python -m alexandrite.play --match 1600 800 10   # self-play
python -m alexandrite.calibrate 1200 1600        # bands vs limited Stockfish
uv run pytest
```

Stockfish is expected at `.engines/stockfish/` (or set `STOCKFISH`). Tests that need it skip if it is missing.

## Build a Linux executable

```
uv run --with pyinstaller pyinstaller --onefile --name alexandrite --distpath ../ExportBench1 \
  --workpath /tmp/pyi-work --specpath /tmp/pyi-work --paths . --exclude-module pytest launcher.py
```

`./alexandrite` opens the browser game. `./alexandrite --uci` runs as a UCI engine. About 10 MB, no Python needed.

## Where it stands

- Strength order holds: 1200 beats 800 (0.81), 1600 beats 1200 (0.56), every band beats a random mover.
- The emotion state costs strength, as it should: about 20 Elo at 400, 65 at 1200, up to 140 at 1600 (small samples).
- Band labels are not real Elo yet. Against Stockfish limited to 1320, band 1600 scored about 0.35 and band 2000 about 0.10 (10 games each, very noisy). The lookahead counts material only, so the bot is weaker than its label. Calibrating `PROFILE` in `foresight.py` is the next job, with more games per band.
- The bot will not reach grandmaster strength in Python with a material-only lookahead. Top bands need a faster core and a better evaluation.
