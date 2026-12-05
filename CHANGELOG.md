# Changelog

## 1.0.0 (December 2026)

The first stable release. The engine, the mood and the app are the same as in 0.2.0. From here on, version numbers follow semantic versioning: the UCI options, the command-line flags and the Python entry points only change in a new major version.

## 0.2.0 (December 2026)

The first public release.

### Engine
- Faster search: principal variation search, late move reductions, null move, check extensions, history and killer ordering, and pruning of losing captures on deep looks. With the same 33,000-node budget, the 3000 band looks 5.2 plies ahead instead of 3.75.
- The evaluation's weights are fitted to who won 96,000 classical tournament games, never to engine scores.
- A small learned habit prior (`habits.py`) ranks the moves the bot notices and nudges its pick toward moves people at its rating play. It switches off when the bot skips checking the opponent's reply.
- The 1600 and 2000 bands are tuned on FIDE classical games from the Lichess broadcast database.

### License
- Alexandrite's code is now under the Apache License 2.0. The ready-made builds bundle GPL software (python-chess, Stockfish) and say so in THIRD-PARTY.md.

### Mood
- The mood compares the bot's views at the same depth, so a quiet reply no longer looks like a gift.
- Confidence settles lower while the bot thinks it is losing, and higher while it thinks it is winning.
- Respect only drops on mistakes the bot is sure of (1.5 pawns or more).
- Confidence no longer makes the bot skip checking the reply, and only even or better captures count as trades.
- Risk now pushes toward threats and tactics and away from trades.
- Mood swings are counted in winning chances, so a lost bot doesn't cheer every time the opponent fails to finish it off.

### Desktop app
- A desktop app for Windows, macOS and Linux with Stockfish built in. A start screen picks the bot's rating, your color and whether Stockfish plays for you. You can move by dragging or clicking. Every move gets a rating from Brilliant to Blunder, a coach line names the best move with an arrow on the board, and there's an evaluation bar. Right-drag draws your own arrows, kept per position. The game ends with a review: accuracy for both sides, a count of each rating, and an evaluation graph you can click.
- A separate `alexandrite-engine` build for chess programs.

### Tools
- The browser game charts the mood after every move, can let Stockfish play your side, and gives each visitor their own game. `ALEXANDRITE_HOST` and `PORT` set where it listens.
- `alexandrite-review` reviews a finished game with Stockfish's move ratings next to the bot's mood.
- A benchmark harness in `bench/`, with results in `benchmarks.md`.
- Command-line entry points: `alexandrite`, `alexandrite-uci` and `alexandrite-review`.
- In a terminal, `alexandrite` asks for the bot's rating (and yours) before opening the game. `--elo` and `--me` skip the questions.
- Chess programs can start `alexandrite` with no flags and get a UCI engine. The UCI side now offers `UCI_LimitStrength`, waits for `stop` in infinite analysis, keeps the bot's mood only while the game continues, and reports bad commands instead of crashing.

### Paper
- Revised for the new engine, the tuning and the mood fixes, with a direct test of whether the mood changes play.

## 0.1.0 (November 2026)

The first preprint: the search, the band profiles, the four-part mood, low-band tuning on one amateur's games, and band matches.
