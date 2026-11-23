<div align="center">
  <h1>Alexandrite</h1>
  <p>A human-like chess engine that acts on emotion vectors</p>
</div>

<div align="center">
  <a href="https://thetinyintelligencelab.vercel.app/"><img src="images/lab_badge.svg" alt="The Tiny Intelligence Lab" /></a>
  <img src="images/status_badge.svg" alt="Version 0.1.0" />
</div>

<p align="center">
  <a href="#how-it-works">How it works</a> &middot;
  <a href="#install">Quick start</a> &middot;
  <a href="#use">Use</a> &middot;
  <a href="#results">Results</a> &middot;
  <a href="#license">License</a>
</p>

Alexandrite plays chess like a person of a chosen Elo. It has its own judgement engine (a position evaluation plus an alpha-beta search), and it picks moves by bending what that engine sees with four emotion vectors: confidence, nervousness, risk and respect. It doesn't copy move statistics, it has no trained model, and it never asks Stockfish what to play.

## How it works

<img src="images/overview.svg" alt="The engine scores moves, the vectors bend that score, and a softmax picks. Every move, the player's and the bot's own, is judged and fed back into the vectors." width="100%">

1. `engine.py` scores a position (material, where pieces stand, pawn advances, king safety, bishop pair) and searches ahead with alpha-beta, settling captures at the end of each line.
2. `foresight.py` sets how the bot uses the engine at its Elo: how many plies it looks ahead, how many moves per node, how often it spots a fork or pin, and how often it bothers to check what the opponent can do back. A 400 bot grabs a defended pawn. A 2000 bot sees the recapture.
3. `tactics.py` and `features.py` add personality on top of the engine score: threats, tactics, king safety, activity, structure, sharpness and trades.
4. `state.py` holds the vectors. They start on a baseline set by the opponent's Elo (facing someone stronger, the bot starts nervous and respectful), plus a small random wobble, and they drift back to it.
5. Every move gets judged with the same engine, at the bot's own depth and with its band's noise, so low bands misjudge more. A player blunder cuts respect and lifts confidence. The bot's own blunder stings the moment it lets go of the piece, so the player's next move (often just taking it) doesn't drag confidence down a second time.
6. `bot.py` bends depth, care and weights with the state, scores the candidates and picks with a softmax. Nervous bots look shorter and pick looser, confident ones trade down, and desperate ones go for complications.

Stockfish (`judge.py`) only grades finished games and anchors strength in `calibrate.py`.

## Install

Use Python 3.11 or newer with [uv](https://docs.astral.sh/uv/). From this repository:

```bash
uv sync
uv run pytest
```

Stockfish is optional. It's expected at `.engines/stockfish/` (or set `STOCKFISH`), and the tests that need it skip if it's missing.

To build a single Linux executable that needs no Python (about 10 MB):

```bash
uv run --with pyinstaller pyinstaller --onefile --name alexandrite --distpath dist \
  --workpath /tmp/pyi-work --specpath /tmp/pyi-work --paths . --exclude-module pytest launcher.py
```

`./alexandrite` opens the browser game and `./alexandrite --uci` runs it as a UCI engine.

## Use

Play it in your browser at http://localhost:8765:

```bash
uv run python -m alexandrite.gui
```

Put your own rating in "Your Elo" so the bot knows who it's facing. The page has takeback and redo (the bot's mood rewinds with the board), resign, a large board and an OLED theme.

Run it as a UCI engine for any chess GUI:

```bash
uv run python -m alexandrite.play
# setoption name UCI_Elo value 1200
# setoption name UCI_Opponent value none 1500 human you
```

Play the bands against each other and keep every game:

```bash
uv run python -m alexandrite.match 100 400 800 1200 1600 2000 --games 10 --out matches
```

Each game is saved as a replayable PGN, with the bot's mood after every move in the move comments. `matches/results.md` lists who won every game and each pairing's score. To anchor bands against limited Stockfish, run `uv run python -m alexandrite.calibrate 1200 1600`.

## Results

Latest band matches, 10 games per pairing with colours alternating. Every game is in [`matches/`](matches/results.md).

| Pairing | Higher band's points | Score |
| --- | ---: | ---: |
| 400 vs 100 | 5 | 0.50 |
| 800 vs 400 | 6.5 | 0.65 |
| 1200 vs 800 | 9 | 0.90 |
| 1600 vs 1200 | 7.5 | 0.75 |
| 2000 vs 1600 | 7.5 | 0.75 |

**From 1200 up the order holds.** The two lowest bands mostly trade everything off and then draw, because they can't mate with what's left.

The vectors react to what actually happened. After the blunder fix, sharp confidence drops (more than 0.15) on player moves that gave away less than half a pawn went to 0 in 126 moves at 1200 and 0 in 158 at 1600. The few left at 400 are the bot noticing a threat it had missed. Thinking time is under 0.1 s per move up to 1600 and capped near 1.5 s at the top bands.

`alexandrite/fetch.py` pulls games through the [Citrine](https://github.com/RomanticTinkerer/citrine) API (Lichess GM accounts, plus PGN Mentor collections of Kasparov, Anand, Carlsen, Karpov, Fischer, Tal, Nakamura, Caruana, Ding, Gukesh and Morphy), and `alexandrite/tune.py` compares the bot with those players on the same positions, using Stockfish only as the referee. The latest measurement is in [tuning.md](tuning.md): from 100 to 800 the bot can match real players, but from 2000 up it gives away about 10% win chance per move against 1 to 2% for GMs, so the top bands need a stronger engine before tuning can help.

## Limitations

Band labels aren't real Elo yet. The Stockfish anchor games in `calibrate.py` need a rerun with the new engine and at least 40 games per band. The search has no transposition table or repetition check, so the top bands are slow and low bands sometimes shuffle into threefold repetition. A Python engine won't reach grandmaster strength, and the browser game holds one shared game for every open tab.

## Documentation and repository

- `alexandrite/`: the engine, the vectors, the browser game, UCI, band matches and calibration.
- `tests/`: the test suite, run with `uv run pytest`.
- `matches/`: PGNs and the results table from the latest band matches.
- `images/`: the badges and the overview diagram.

## License

No license has been chosen yet. The repository is private, and all rights are reserved until one is added.
