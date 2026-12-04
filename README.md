<div align="center">
  <h1>Alexandrite</h1>
  <p>A human-like chess engine that acts on emotion vectors</p>
</div>

<div align="center">
  <a href="https://thetinyintelligencelab.vercel.app/"><img src="images/lab_badge.svg" alt="The Tiny Intelligence Lab" /></a>
  <img src="images/status_badge.svg" alt="Version 0.1.0" />
  <a href="paper/main.pdf"><img src="images/paper_badge.svg" alt="Research preprint draft" /></a>
</div>

<p align="center">
  <a href="#how-it-works">How it works</a> &middot;
  <a href="#the-psychology-behind-it">Psychology</a> &middot;
  <a href="#what-we-learned-building-it">What we learned</a> &middot;
  <a href="#install">Quick start</a> &middot;
  <a href="#results">Results</a> &middot;
  <a href="#citation">Citation</a>
</p>

<p align="center"><a href="paper/main.pdf">Read the research preprint</a></p>

Alexandrite plays chess like a person of a chosen Elo. Engines like Maia learn to predict the moves people play. Alexandrite tries to model how they think instead: it has a shallow search of its own, a few human habits of attention, and a mood made of four numbers (confidence, nervousness, risk and respect) that reacts to every move. Its only learned parts are small and readable: evaluation weights fitted to who won FIDE classical games, and a logistic move-habit prior fitted to human games. It never asks Stockfish what to play.

## How it works

<img src="images/overview.svg" alt="The engine scores moves, the vectors bend that score, and a softmax picks. Every move, the player's and the bot's own, is judged and fed back into the vectors." width="100%">

1. `engine.py` is the bot's own judgement. It scores a position with named rules (material, piece placement and mobility, passed, doubled and isolated pawns, rook files, king safety, the bishop pair) whose weights are fitted to game results (`rules.py`, `tune_rules.py`), and searches ahead with alpha-beta, settling captures at the end of each line. Inside the band's short list it uses standard search refinements (principal variation search, late move reductions, null move, check extensions, history ordering), so the same node budget looks deeper.
2. `foresight.py` sets how the bot uses that engine at its Elo: how many plies it looks ahead, how many replies it tries, how often it spots a fork or pin, how often it bothers to check what the opponent can do back, and how random its final pick is.
3. `bot.py` lists candidate moves in the order people notice them, glances at each, searches a shortlist and picks with a softmax. `tactics.py` and `features.py` add personality on top of the engine score: threats, tactics, king safety, activity, structure, sharpness and trades. `habits.py` adds a learned pull toward the moves people of that rating play, applied only when the bot actually checked the reply.
4. `state.py` holds the mood. After every move, the player's and its own, the bot judges the move with its own engine, at its own depth and with its band's noise, so a weak bot misjudges and its feelings follow what it believes happened.

Stockfish only grades moves in the developer tools (`judge.py`, `calibrate.py`, `tune.py`). Nothing the bot runs at play time imports it, and no evaluation weight is fitted to it.

## The psychology behind it

Each part of the bot borrows an idea from research on how people play and decide. The [paper](paper/main.pdf) has the formulas and the references.

- **Candidate moves.** De Groot found that masters don't search much deeper than club players; they look at better moves first. So the bot considers captures, promotions, checks and rescues of loose pieces before quiet moves, and stronger bands consider more of them.
- **Recognition.** Chase and Simon showed that strong players spot familiar patterns without calculating. Spotting a fork, pin or discovered attack is a per-band chance that doesn't depend on how deep the bot looks.
- **Loss aversion.** People feel losses more than equal gains. Bad news moves confidence 0.9 times the room left, while good news moves it only 0.5 times.
- **Anxiety narrows attention.** A nervous bot looks fewer plies ahead, considers fewer moves, checks the opponent's reply less often and picks more loosely.
- **Gambling when behind.** People who are losing take risks they would refuse when ahead. A bot more than three pawns down leans toward tactics and sharp positions, and a confident bot leans toward trades.
- **Respect.** It starts from the rating gap (facing someone stronger, the bot starts nervous and respectful), rises slowly with accurate moves and drops fast after a blunder. A bot that stops respecting its opponent gets careless.
- **Regret.** The bot compares its own move with the best one it saw, the moment it plays it, and a real blunder shakes it right then.
- **Composure.** Reactions are full strength up to 1600 and fade to a tenth at 3000, on the guess that strong players keep their feelings off the board. We haven't tested that guess.

## What we learned building it

Most of what we learned came from bugs, and several of them looked a lot like ways people misread a game.

1. **A mood driven only by surprise is too calm.** The first version reacted to the gap between what the bot expected and what happened. From 800 up, the search usually saw a blunder coming, so a queen walking into a pawn left confidence at 0.0. A person who knowingly drops a piece still feels it. Once the bot counted the actual loss, the same blunder sent confidence to -0.76 and nervousness from 0.2 to 0.71.
2. **Feelings landed on the wrong move.** The bot's own blunder only stung after the player's next move, which was usually just taking the piece, so the bot blamed a good move for its own mistake. Judging its move at the moment it plays it took sharp confidence drops on harmless moves at 1200 from 17 in three games to none in 126 moves.
3. **The drift back to calm needs care at the edges.** Near the limits it could outweigh the update, so hanging a queen at confidence -0.9 raised confidence. And because it ran before clamping, four bad moves pinned nervousness at 1.0 for the rest of the game.
4. **Real beginners were more careful than we guessed.** Our first profile pictured a beginner as someone who often skips checking the reply and picks almost at random, and that bot blundered two to five times as often as real players. The human games asked for one more ply of lookahead and a near-constant safety check. Their mistakes look more like short sight than carelessness. That comes from one player's mostly fast games, so it's a lead to test and not a general finding.
5. **Matching the average doesn't pin down the player.** The same mean error can come from deep but sloppy play or shallow but careful play. Left free, the tuner made the bands nearly identical, and 1600 scored only 0.25 against 1200. The tuner now keeps each band's lookahead within one ply of where it started.
6. **Time control matters as much as rating.** The grandmaster games on Lichess were almost all bullet, where even grandmasters blunder a lot, so we left them out of tuning.
7. **How the bot picked among its engine's moves cost more than the engine did.** At 2000 a quick one-ply glance threw out good quiet moves before the real search saw them, doubling the engine's mistakes. Fixing it cut blunders from 15% to 4.7%.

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

To rebuild the paper, run `tectonic paper/main.tex`.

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

Benchmark suites (Bratko-Kopec, Win at Chess, ECM, STS, ChessBench puzzles, human move matching) before and after the search, evaluation and habit changes are in [benchmarks.md](benchmarks.md), with A/B games against the previous version.

The original band matches used 10 games per pairing with colours alternating. The [game replays](matches/results.md) and the preprint cover that run. See the [latest tuning report](tuning.md) for the FIDE classical experiment.

The FIDE experiment cut held-out win chance loss from 7.3% to 6.2% at 1600 and from 7.8% to 6.5% at 2000. The 2000 band beat 1600 in the [follow-up matches](matches/fide-classical.md), while 2400 lost to 2000.

| Pairing | Higher band's points | Score |
| --- | ---: | ---: |
| 400 vs 100 | 8.5 | 0.85 |
| 800 vs 400 | 10 | 1.00 |
| 1200 vs 800 | 7 | 0.70 |
| 1600 vs 1200 | 9.5 | 0.95 |
| 2000 vs 1600 | 8 | 0.80 |

Every band beats the one below it, and 48 of the 50 games end in checkmate.

Bands 100 to 800 are tuned against 450 real chess.com games, with Stockfish only as the referee and the mood switched off. "Loss" is the mean win chance given away per move; a blunder gives away 30% or more.

| Band | Humans: loss / blunders | Bot before tuning | Bot after tuning |
| --- | ---: | ---: | ---: |
| 100 | 8.7% / 9.0% | 13.7% / 18.7% | 8.2% / 9.0% |
| 400 | 6.8% / 6.0% | 20.7% / 30.7% | 7.8% / 8.0% |
| 800 | 4.8% / 3.0% | 10.1% / 14.0% | 4.8% / 3.0% |

`alexandrite/fetch.py` pulls games through the [Citrine](https://github.com/RomanticTinkerer/citrine) API (Lichess GM accounts, plus PGN Mentor collections of Kasparov, Anand, Carlsen, Karpov, Fischer, Tal, Nakamura, Caruana, Ding, Gukesh and Morphy), and `alexandrite/tune.py` compares the bot with those players on the same positions. On classical GM games the bot at 2000 gives away 6.8% per move, against 1 to 2.5% for the humans and 4.9% for its own engine picking alone. The top bands aren't tuned, because the engine itself is the limit there.

The search uses a node budget so a faster CPU finishes the same work sooner. The older profiles in the preprint took under 0.5 seconds per move up to 1600 and about 2.5 seconds at the top bands on a Ryzen AI 330.

There's also an experimental learned evaluation, `alexandrite/net.py`: fixed piece values plus a small net (about 400K parameters) that learns everything positional from who went on to win 38,655 classical games. It never sees a Stockfish score. Training also asks that a quiet move barely change the score, so the bot's mood doesn't jump. It predicts results on held-out games a little better than the hand-written rules and runs three times faster, but it doesn't play better yet: on held-out grandmaster positions the bot gives away 6.7 to 7.1% per move with it, against 7.0 to 8.2% with the rules, which is within the noise. So it's off by default. Turn it on with `ALEXANDRITE_EVAL=net`, and retrain it with `uv run python -m alexandrite.train_net ../data/citrine/games.jsonl`.

## Limitations

Band numbers are profile labels rather than measured ratings. Bands 100 to 800 match one player's mistake rates from mostly fast games (about half 10-minute and a third 1-minute), so they may play differently in slower games or against other players. The 1200 band still lacks enough human games for tuning. The mood's constants are hand-set and untested against real people. Low confidence affects play through nervousness, which always hurts play. The pure Python search limits the top bands, and the browser game holds one shared game across open tabs.

## Documentation and repository

- `alexandrite/`: the engine, the mood, the browser game, UCI, band matches, fetching, tuning and the experimental evaluation net.
- `paper/`: the preprint (`main.tex`, `references.bib` and the built `main.pdf`).
- `tests/`: the test suite, run with `uv run pytest`.
- `matches/`: band match results and replays from the original run.
- [`tuning.md`](tuning.md): the latest tuning run.
- [`CONTRIBUTING.md`](CONTRIBUTING.md): how to tune the bands on your own machine and send the results.
- `images/`: the badges and the overview diagram.

## License

No license has been chosen yet. The repository is private, and all rights are reserved until one is added.

## Citation

If you use Alexandrite, cite the preprint:

```bibtex
@misc{alexandrite2026,
  title  = {Alexandrite: a chess engine that plays from a mood},
  author = {Singh, Animesh},
  year   = {2026},
  note   = {The Tiny Intelligence Lab, preprint draft},
  url    = {https://github.com/TheTinyIntelLab/alexandrite}
}
```
