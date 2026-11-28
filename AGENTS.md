# Alexandrite: a brief for agents

Read all of this before you run or change anything. It covers what this project is, how the code fits together, the rules you can't break, and a complete runbook for the job you're most likely here to do: tuning the Elo bands on a Windows machine and sending the results back as a pull request.

If you're short on time, read [The rules](#the-rules), then [The tuning job](#the-tuning-job), then [Runbook](#runbook).

## What Alexandrite is

Alexandrite is a chess engine that tries to play like a person of a chosen rating. Most human-like engines (Maia is the well-known one) are neural nets trained to predict the move a person would play. Alexandrite doesn't predict anything. It has a small search of its own, a few human habits of attention, and a mood made of four numbers (confidence, nervousness, risk and respect) that reacts to every move and bends how the bot looks at the board.

A "band" is a named group of settings: 100, 400, 800, 1200, 1600, 2000, 2400 and 3000. The names are targets, not measured ratings. Tuning is how a band's settings get matched to real players at that rating.

The project is written in plain Python with python-chess and numpy. It has no trained model in its default path and no GPU work. The preprint in `paper/` explains the psychology and what building it taught us. Skim its introduction if you want the why.

## The rules

These aren't style preferences. A pull request that breaks one gets closed.

1. **Stockfish is a referee, never a teacher.** It grades moves (how much winning chance each move gave away) and nothing else. Don't fit any evaluation weight to Stockfish scores, don't train anything on them, don't use them to pick the bot's moves, and don't import `judge.py` from anything the bot runs at play time. Stockfish appears only in `judge.py`, `tune.py` and `calibrate.py`.
2. **Strip engine output from game data.** Lichess broadcast games carry Stockfish evals in comments and `?!`/`??` marks computed from them. `fetch.py` strips both. If you add a data source, strip it there too.
3. **A tuning pull request changes settings, not code.** It touches `alexandrite/foresight.py` (the band settings), `tuning.md` (the report) and `matches/` (band-vs-band games), and nothing else. If you find a bug or need a code change to finish, stop and put it in a separate pull request with its own explanation and tests.
4. **Don't commit data or binaries.** No PGN or JSONL game files, no Stockfish, no `logs/`, no `.venv/`. Games live outside the repository (the script uses `..\fide-games`).
5. **Don't edit the tests to make them pass.** If a test fails after tuning, report it. The tests guard behaviour the bot depends on (for example, its mood mustn't jump on quiet moves).
6. **Don't tune bands without real players behind them.** FIDE ratings start at 1400, so FIDE data has nothing for 1200 and below. Bands 100 to 800 were tuned on online games already. 2400 and 3000 are limited by the engine, so tuning them only maxes out every setting. The default is 1600 and 2000.
7. **Commits:** short, lowercase, no trailing period, one logical change each (`tune 1600 and 2000 on fide classical games`). No `Co-Authored-By` trailers and no "Generated with" lines, in commits or the pull request.
8. **Writing:** plain language, short sentences, no em dashes, no hype. This applies to `tuning.md`, the pull request and commit messages.

## Repository map

```
alexandrite/
  engine.py     the bot's own judgement: hand-written evaluation plus alpha-beta search
                (transposition table, killer moves, quiescence). The search is capped by a node
                budget, not by time.
  foresight.py  PROFILE: the settings for each band. This is what tuning rewrites.
  bot.py        picks a move: lists candidates the way people notice them, glances, searches a
                shortlist, picks with a softmax. NODES (the search budget) lives here.
  state.py      the mood: four numbers and how they react to moves.
  tactics.py    forks, pins, discovered attacks, hanging pieces.
  features.py   personality terms added to the engine score (threats, activity, sharpness...).
  judge.py      Stockfish wrapper and Lichess's win% curve. Referee only.
  tune.py       the tuner. Samples positions from real games, plays the bot on them, compares
                its mistakes with the humans', searches the band settings, rewrites foresight.py.
  fetch.py      downloads games. --fide streams FIDE-rated games from the Lichess broadcast
                database and saves them as PGN.
  match.py      bands play each other; saves PGNs and matches/results.md.
  calibrate.py  anchors a band against Stockfish at a limited strength.
  gui.py, play.py   browser game and UCI engine.
  net.py, train_net.py   an experimental learned evaluation, off by default. Leave it alone.
tests/          pytest suite. Tests that need Stockfish skip if it's missing.
paper/          the preprint (LaTeX source and built PDF).
matches/        the latest band matches.
tuning.md       the report of the latest tuning run. The tuner overwrites it.
tune.ps1        the Windows runbook as a script.
CONTRIBUTING.md the short human version of this file.
```

## How a band plays

Every band is one row of `PROFILE` in `alexandrite/foresight.py`:

```python
# elo: (horizon plies, breadth, recognition, safety check, candidates examined, temperature)
1600: (4, 5, 0.60, 1.00, 24, 0.24),
```

| Setting | What it does | Effect of raising it |
| --- | --- | --- |
| horizon | how many plies the full search looks ahead | stronger, slower |
| breadth | how many replies the search tries at each inner node, like a person's short list | stronger, slower |
| recognition | chance the bot spots a quiet tactic (fork, pin, discovery) without calculating it | stronger |
| safety check | chance the bot checks what the opponent can do back. When it skips the check, it only looks one ply | stronger |
| candidates | how many moves, in the order people notice them, the bot considers at all | stronger, slower |
| temperature | how loosely the softmax picks among the moves it scored | higher is weaker and more random |

For each move, `bot.py`:
1. lists the legal moves in the order people notice them (captures, promotions, checks, rescuing a loose piece, then quiet moves);
2. keeps the first `candidates`;
3. glances at each one ply deep;
4. searches a shortlist up to `horizon` plies with `breadth` replies per node;
5. adds the personality terms and picks with a softmax at `temperature`.

The mood bends all of these during a game, but **tuning switches the mood off** (`emotions=False`), so it measures the settings alone.

### The node budget, and why your CPU doesn't matter

The full search stops after `NODES = 33_000` nodes past its first pass and keeps the deepest pass it finished. That's about 1.5 seconds on the maintainer's laptop (a Ryzen AI 330). It used to be a 1.5-second clock. With a clock, a fast CPU searched deeper than a slow one, and settings tuned on a 14700K would have described a stronger bot than the one people actually play. With a node budget, a band makes the same moves on any machine, so your results transfer exactly. Don't change `NODES` in a tuning pull request.

One consequence: at 2000 and above, the budget usually runs out before the full horizon finishes. So raising the horizon at those bands often changes nothing, and that's expected.

## How tuning works

`tune.py` does this for each band you ask for:

1. **Sample positions.** It reads games (PGN or JSONL, files or whole folders) and takes up to three positions per game, skipping the first 8 plies. Each position goes to the band nearest the rating of the player to move. `--classical` keeps only games with more than 60 minutes each for 60 moves (FIDE's line for standard play), because fast games are full of blunders that have nothing to do with rating.
2. **Hold some out.** One game in ten, chosen by a hash of its moves, is never used for tuning. `--check` measures the bot on those games only. The split is deterministic, so the before and after checks use the exact same positions.
3. **Grade the humans.** Stockfish (at `--depth`) scores each position before and after the human's move, and turns the scores into a win chance with Lichess's curve. A move's *loss* is the win chance it gave away. A *blunder* gives away 30 points or more.
4. **Search the settings.** It runs a coordinate search: it moves one setting at a time to the value that brings the bot's mean loss and blunder rate closest to the humans', and repeats for up to `--rounds` rounds until nothing improves. By default it searches horizon, safety check and temperature. `--every-setting` adds breadth, recognition and candidates, which roughly doubles the work. Horizon may move at most one ply from its start, so bands keep their character and don't all collapse onto the same depth.
5. **Keep strength rising with rating.** After tuning, every setting is clamped so a higher band is never weaker than a lower one (temperature the other way around).
6. **Write it out.** `--apply` rewrites the tuned rows in `foresight.py`. The table always goes to `tuning.md`, along with the exact command that produced it.

Both the bot's moves and the Stockfish grading run in parallel on `--workers` processes. Each worker opens its own Stockfish for a batch of positions and closes it afterwards.

## The data

The games come from the [Lichess broadcast database](https://database.lichess.org/#broadcasts): over-the-board tournament games that Lichess relays live, released monthly under CC0. `fetch.py --fide` keeps only finished standard games where both players have a FIDE ID and a rating, and saves each month as `lichess_db_broadcast_YYYY-MM.pgn` in the data folder.

- About 30,000 to 40,000 kept games per month, a bit over 40% of them classical.
- In one month of classical games, the player to move lands nearest 1600 about 5,500 times, nearest 2000 about 11,000 times, and nearest 2400 about 6,400 times. 1200 gets almost nothing (17), because FIDE's rating floor is 1400.
- Downloading is resumable: a month that finished is skipped, and a half-done month (`.part`) starts over.
- 12 months is about 400,000 games and about 600 MB of PGN. Reading them takes around ten minutes, once per tuner run.

## What to expect

Be honest in the report, whatever the numbers say. A result that shows the limit is still a useful result.

Measured before this brief was written (Stockfish 19 at depth 8, only 40 held-out positions per band, so rough):

| Band | FIDE classical humans: loss / blunders | Bot: loss / blunders |
| ---: | ---: | ---: |
| 1600 | 2.5% / 0.0% | 6.1% / 5.0% |
| 2000 | 1.5% / 0.0% | 6.1% / 0.0% |

The bot gives away far more per move than FIDE classical players do. Earlier work found the same against grandmasters: at 2000 the bot gave away 6.8% per move, its engine picking alone gave away 4.9%, and the humans gave away 1 to 2.5%. So expect tuning to push 1600 and 2000 toward their strongest settings (low temperature, recognition near 1, more candidates and breadth) and still fall short, especially at 2000.

Don't be surprised if a band's horizon goes down while its breadth goes up. The search is capped by a node budget, so a wider and shallower search can find more within the same work. A smoke run at 2000 did exactly that (horizon 5 to 4, breadth 6 to 7).

Falling short is the most likely outcome, and it's still worth measuring properly with thousands of positions instead of 40. The report should say how much of the gap tuning closed and how much is left. If the "after" bot is still far weaker than the humans, say so plainly. The fix for that is a faster engine, which is a separate job.

What a good result looks like:
- the after check is closer to the humans than the before check at both bands;
- 2000 is still stronger than 1600 in the band matches, and every band still beats the one below it;
- all tests pass.

What to flag:
- **The after check is worse than the before check.** The tuning positions and the held-out positions disagree. Report it and don't apply.
- **A band now loses to the band below it.**
- **Settings pinned at their limits** (recognition 1.0, temperature 0.05, breadth 12, candidates 80). Note which ones. It means the search wanted to go further than the settings allow.

## The machine: an i7-14700K on Windows

The 14700K has 8 performance cores and 12 efficiency cores, so 28 threads. The script uses 24 workers by default, which keeps four threads free so the PC stays usable, and runs everything at below-normal priority. Because of the node budget, it doesn't matter which core a worker lands on: P-cores just finish sooner.

Before a long run:
- **Update the BIOS.** Intel's 13th and 14th generation desktop chips had a voltage bug that degraded some CPUs under long all-core loads, fixed by microcode `0x12B` or later in a BIOS update. Check before running all cores for many hours.
- **Watch the temperature** for the first few minutes (HWiNFO or similar). A 14700K on stock power limits can sit near 100 °C under all-core load with a weak cooler. If it does, use `-Workers 16`.
- **Pause Windows Update** for the day, or set active hours, so it doesn't reboot halfway through.
- The script keeps the PC from sleeping while it runs. Don't close the terminal.
- RAM: each worker uses up to a few hundred MB (the search's transposition table plus a Stockfish), so 24 workers need roughly 8 GB free.

How long it takes, measured here (see [Runbook](#runbook) for the steps):

- **Measured on the maintainer's laptop** (Ryzen AI 330, 4 cores and 8 threads, 8 workers): one search round over all six settings at 2000, on 40 positions, with Stockfish at depth 10, took 4 minutes 45 seconds, including 40 seconds to read one month of games. That's about 20 seconds per settings trial for 40 positions.
- **Estimated for the heavy run on a 14700K** with 24 workers: about 6 minutes per settings trial at 3,000 positions and depth 16. A band usually needs 30 to 50 trials before the search stops improving, so about 3 to 5 hours per band, and 8 to 12 hours for the whole run including the download, the two checks and the matches. `-HoursPerBand 10` is a safety cap, not a target.
- **The same run on the Ryzen AI 330** would take about two days of the laptop doing nothing else. That's why it's running on your machine.
- **The smoke run** should take 20 to 40 minutes on a 14700K.

These are estimates from one small measurement. Put the real times in the report: the script records them in `logs\summary.md`.

## Runbook

All of this is in `tune.ps1`. Run it from the repository root in PowerShell.

### 0. Prerequisites

- Git, and a clone of your fork.
- [uv](https://docs.astral.sh/uv/): `powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"`, then open a new terminal. uv downloads Python 3.14 by itself. 3.14 is required, because the FIDE download uses its built-in zstd decompression.
- Nothing else. The script downloads Stockfish 19 into `.engines\stockfish\` (git ignores it) unless `STOCKFISH` already points at a Stockfish exe.

### 1. Smoke run (do this first)

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Smoke
```

This runs every step on one month of games, 60 positions per band, a shallow Stockfish and one search round, and doesn't rewrite `foresight.py`. It proves that uv, Python, Stockfish, the download, the worker pool and the logs all work on this machine before you commit the machine for most of a day. When it finishes, undo what it touched:

```powershell
git checkout -- tuning.md matches
```

### 2. Heavy run

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1
```

Defaults:

| Parameter | Default | Meaning |
| --- | --- | --- |
| `-Bands` | `1600, 2000` | bands to tune |
| `-Months` | `12` | months of games to download |
| `-Positions` | `3000` | tuning positions per band (the earlier low-band tuning used 300) |
| `-CheckPositions` | `1500` | held-out positions per band for the before and after checks |
| `-Depth` | `16` | Stockfish depth for grading (earlier tuning used 10) |
| `-Rounds` | `8` | coordinate-search rounds, all six settings (`--every-setting`) |
| `-HoursPerBand` | `10` | the most search time per band before it stops and keeps its best |
| `-Workers` | threads minus 4 | worker processes |
| `-MatchGames` | `20` | games per band pairing in the final matches |
| `-Data` | `..\fide-games` | where the games go, outside the repo |

Steps, each logged to `logs\<step>.log`:

1. `setup`: syncs Python and dependencies, finds or downloads Stockfish, runs the tests.
2. `fetch`: downloads the games (resumable).
3. `before`: held-out check with the current settings.
4. `tune`: the long part. Rewrites `foresight.py` and `tuning.md`.
5. `after`: the same held-out check with the new settings.
6. `matches`: 800, 1200, 1600, 2000 and 2400 play each other, `-MatchGames` games per pairing.
7. `test`: the test suite again.

At the end, `logs\summary.md` collects the machine details, the Stockfish version, the step times and the three tables. It's written even when a step fails.

### 3. When something stops

The tuner itself can't resume: if it dies partway through, the `tune` step starts again from the beginning. Everything else is cheap to repeat. Run one step with `-Step`, for example:

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step tune
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step after
```

Every single step first runs `setup` again (quick) so Stockfish is on the path.

### 4. Running commands by hand

If you run `uv run python -m alexandrite.tune ...` yourself, set `$env:STOCKFISH` to the exe first. The default path in `judge.py` is the Linux binary. Pass the data folder, not `..\fide-games\*.pgn`: PowerShell doesn't expand wildcards for programs, so the tuner would get the literal text `*.pgn`.

## The pull request

Branch from `main` in your fork, for example `tune-fide-classical`. Commit:

- `alexandrite/foresight.py`, which the tune step rewrote;
- `tuning.md`. The tuner writes its command and table there. Add, in plain prose:
  - the before and after held-out tables from `logs\summary.md`;
  - the machine, Stockfish version and depth, workers, and how long each step took;
  - which settings ended at a limit;
  - an honest one-paragraph reading: how much of the gap to the humans closed, and what's left;
- `matches/`, the new band matches.

Then check `git status` and make sure nothing else is staged (no `logs\`, no game files, no `.engines\`). Title it something like `tune 1600 and 2000 on fide classical games`. In the body, paste the before/after tables, the match scores, and the test result line. No attribution lines.

The maintainer will check it out, run the tests, and rerun the held-out check on their own copy of the FIDE games with fewer positions. Their numbers should land within about a point of yours.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `running scripts is disabled on this system` | Run it as `powershell -ExecutionPolicy Bypass -File .\tune.ps1`. |
| `uv is missing` | Install uv (above) and open a new terminal so it's on the path. |
| `ModuleNotFoundError: compression` | Python older than 3.14. The script passes `--python 3.14`. If you run commands by hand, do the same: `uv run --python 3.14 ...`. |
| `FileNotFoundError` for `stockfish-linux-x86-64-universal` | `STOCKFISH` isn't set. Use the script, or set `$env:STOCKFISH` to the exe. |
| `No bands reached 150 positions` | The data folder is empty or wrong, or you passed `*.pgn` (see above), or `--classical` filtered everything because the files aren't broadcast PGNs. |
| The fetch fails on one month | Network trouble. Rerun `-Step fetch`. Finished months are skipped. |
| The PC is slow or loud | Lower `-Workers`. The priority is already below normal. |
| Very high temperatures | `-Workers 16` and check the cooler. Read the BIOS note above. |
| A step hangs with no CPU use | Stop it with Ctrl+C, then check Task Manager for leftover `stockfish` or `python` processes and end them. Report it with `logs\<step>.log`, since it shouldn't happen. |

## Things you might be tempted to do, and shouldn't

- **Train the evaluation net, or anything else.** Alexandrite's moves come from its search and its settings. Training isn't part of this job.
- **Raise `NODES` "because this machine is fast".** It would tune a bot nobody else runs.
- **Tune 1200 on FIDE data.** There are almost no FIDE players near 1200.
- **Use rapid or blitz games** to get more positions. Time pressure changes how people play, and the bands model classical-strength thinking.
- **Hand-edit settings** in `foresight.py` to make the numbers look better. Every number in a tuning pull request comes from the tuner.
- **Fix a bug inside the tuning pull request.** Open a separate one.
