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
2. `foresight.py` sets how the bot uses the engine at its Elo: how many plies it looks ahead, how many moves per node, how often it spots a fork or pin, how often it bothers to check what the opponent can do back, and how random its final pick is. Bands 100 to 800 are tuned so the bot gives away about as much per move as real players at that rating (see [tuning.md](tuning.md)).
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
| 400 vs 100 | 8.5 | 0.85 |
| 800 vs 400 | 10 | 1.00 |
| 1200 vs 800 | 7 | 0.70 |
| 1600 vs 1200 | 9.5 | 0.95 |
| 2000 vs 1600 | 8 | 0.80 |

**Every band beats the one below it.** 48 of the 50 games end in checkmate.

Bands 100 to 800 are tuned against 450 real chess.com games, with Stockfish only as the referee. "Loss" is the mean win chance given away per move; a blunder gives away 30% or more.

| Band | Humans: loss / blunders | Bot before tuning | Bot after tuning |
| --- | ---: | ---: | ---: |
| 100 | 8.7% / 9.0% | 13.7% / 18.7% | 8.2% / 9.0% |
| 400 | 6.8% / 6.0% | 20.7% / 30.7% | 7.8% / 8.0% |
| 800 | 4.8% / 3.0% | 10.1% / 14.0% | 4.8% / 3.0% |

`alexandrite/fetch.py` pulls games through the [Citrine](https://github.com/RomanticTinkerer/citrine) API (Lichess GM accounts, plus PGN Mentor collections of Kasparov, Anand, Carlsen, Karpov, Fischer, Tal, Nakamura, Caruana, Ding, Gukesh and Morphy), and `alexandrite/tune.py` compares the bot with those players on the same positions. On classical GM games the bot gives away 6 to 7% per move at 2000, 2400 and 3000, against 1 to 2.5% for the humans, whatever its settings. So the top bands aren't tuned: the engine itself is the limit there.

Thinking time is under 0.5 s per move up to 1600 and about 2.5 s at the top bands.

## Limitations

Bands 100 to 800 match real players' mistake rates, but 1200 and up have no human data at their rating yet, and 2000 and up are held back by the engine: in pure Python it reaches only 2 or 3 plies in 1.5 s, so it won't reach grandmaster strength. The tuning data is one account's chess.com games, about half 10-minute and a third 1-minute, so it may not match slower play or other players. The browser game holds one shared game for every open tab.

## Documentation and repository

- `alexandrite/`: the engine, the vectors, the browser game, UCI, band matches and calibration.
- `tests/`: the test suite, run with `uv run pytest`.
- `matches/`: PGNs and the results table from the latest band matches.
- `images/`: the badges and the overview diagram.

## License

No license has been chosen yet. The repository is private, and all rights are reserved until one is added.
