# alexandrite

A chess engine that plays like a person of a chosen Elo. It has its own judgement engine (an evaluation plus an alpha-beta search), and it picks moves by bending what that engine sees with a small emotional state. It does not copy move statistics and it has no trained model.

## How it picks a move

1. `engine.py` is the bot's own judgement engine. It scores a position (material, where pieces stand, pawn advances, king safety, bishop pair) and searches ahead with alpha-beta, settling captures at the end of each line.
2. `foresight.py` sets how the bot uses it for its Elo: how many plies ahead (horizon), how many moves per node (breadth), how often it spots a fork or pin, and how often it bothers to check what the opponent can do back. A 400 bot looks one ply and grabs a defended pawn. A 2000 bot sees the recapture.
3. `tactics.py` and `features.py` add personality on top of the engine score: threats, tactics, king safety, activity, structure, sharpness and trades.
4. `state.py` holds confidence, nervousness, risk and respect, the vectors. They start on a baseline set by the opponent's Elo (facing someone stronger, the bot starts nervous and respectful), with a small random wobble, and drift back to it.
5. After every player move the bot grades that move with its own engine, at its own depth and with its band's noise, so a low band misjudges more. A blunder by the player cuts respect and lifts confidence. The bot's own blunders crush confidence and raise nervousness.
6. `bot.py` bends the profile and weights with the state, scores the candidates, and picks with a softmax. Nervous bots look shorter and pick looser, confident ones trade down, desperate ones go for complications.

Stockfish (`judge.py`) only grades finished games and anchors strength in `calibrate.py`. The bot never calls it.

## Run

```
uv sync
python -m alexandrite.gui                        # play it in your browser at http://localhost:8765
python -m alexandrite.play                       # UCI engine, setoption name UCI_Elo value 1200
                                                 # and UCI_Opponent value none 1500 human you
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

The browser game has takeback and redo (the bot's mood rewinds with the board), resign, a large board, and an OLED theme with a pure black background. Put your own Elo in "Your Elo" so the bot knows who it is facing.

## Where it stands

- Band matches (`python -m alexandrite.match 100 400 800 1200 1600 2000 --games 10`) save every game as a PGN in `matches/`, with the bot's mood after each move in the move comments. `matches/results.md` lists who won every game. Latest run, 10 games per pairing: 400 vs 100 scored 0.50, 800 vs 400 0.65, 1200 vs 800 0.90, 1600 vs 1200 0.75, 2000 vs 1600 0.75. From 1200 up the order holds. The two lowest bands mostly trade everything off and then draw, since they can't mate with what's left.
- The bot judges its own moves with the same engine it uses on the player's. A blunder stings the moment it plays it, so the player's next move (often just taking the piece) no longer drags confidence down.
- Thinking time per move is under 0.1 s up to 1600 and capped near 1.5 s at the top bands.
- Band labels are not real Elo yet. The Stockfish anchor games in `calibrate.py` need a rerun with the new engine and at least 40 games per band.
- The bot will not reach grandmaster strength in Python. The top bands need a faster core (or a transposition table and repetition checks, which the search skips for now).

How it's made: I write long, detailed prompts describing what to build, Claude writes most of the code from them, and I review, test and ship it.
