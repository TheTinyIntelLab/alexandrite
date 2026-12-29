# Mood runs

This checks whether the v2 mood changes how the bot plays, and tunes it if it doesn't. The mood code is already on this branch (five commits from `let negative confidence, high respect and nerves reach the weights` to `add a short post-blunder tilt`). The test scripts are in `v2/mood/`. Results go to `runs/mood/`, which git ignores.

On a 20-thread or bigger PC the whole thing takes 1 to 2 hours, mostly waiting. PowerShell comes first in every step, with bash under it.

## 1. Set up the terminal

Do the smoke run in `AGENTS.md` first, so Stockfish is in `.engines/`. Then, in the repo root, in one terminal:

```powershell
$env:STOCKFISH = (Get-ChildItem .engines\stockfish -Recurse -Filter "stockfish*.exe" | Select-Object -First 1).FullName
$env:WORKERS = [Math]::Max(1, [Environment]::ProcessorCount - 4)
$env:OPENBLAS_NUM_THREADS = "1"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
New-Item -ItemType Directory -Force runs\mood | Out-Null
```

```bash
export STOCKFISH="$(find "$PWD/.engines" -type f -name 'stockfish-*' -perm -u+x | head -1)"
export WORKERS=$(( $(nproc) - 4 )) OPENBLAS_NUM_THREADS=1
mkdir -p runs/mood
```

Check it (2 minutes). The tests pass and the second command prints a table:

```powershell
uv run --python 3.14 pytest -q
uv run --python 3.14 python v2\mood\realmood.py --score v2\mood\baseline\realmood.json
```

```bash
uv run --python 3.14 pytest -q
uv run --python 3.14 python v2/mood/realmood.py --score v2/mood/baseline/realmood.json
```

## 2. Play audit games (15 to 30 minutes)

40 games each for 800, 1200, 1600 and 2000 against limited Stockfish. If a run stops, run the same command again: it picks up from the `.part` file.

```powershell
uv run --python 3.14 python v2\mood\audit.py 40 runs\mood\audit-v2.json
```

```bash
uv run --python 3.14 python v2/mood/audit.py 40 runs/mood/audit-v2.json
```

## 3. Replay with and without the mood (15 to 30 minutes)

```powershell
uv run --python 3.14 python v2\mood\realmood.py runs\mood\audit-v2.json runs\mood\realmood-v2.json
```

```bash
uv run --python 3.14 python v2/mood/realmood.py runs/mood/audit-v2.json runs/mood/realmood-v2.json
```

## 4. Check each mood bend (5 to 10 minutes)

The first minute or two uses one core while it picks positions. That's normal.

```powershell
uv run --python 3.14 python v2\mood\bends.py runs\mood\bends-v2.json
```

```bash
uv run --python 3.14 python v2/mood/bends.py runs/mood/bends-v2.json
```

## 5. Replay the same games on the code without the mood changes (15 to 30 minutes)

`v2/mood/baseline/realmood.json` was made before 1.0, so it isn't a fair "before" number. This replays your new games on `main`, in a second folder next to this one. The scripts import whichever `alexandrite` is in the folder they run from.

```powershell
git worktree add ..\alexandrite-main main
Push-Location ..\alexandrite-main
uv run --python 3.14 python ..\alexandrite\v2\mood\realmood.py ..\alexandrite\runs\mood\audit-v2.json ..\alexandrite\runs\mood\realmood-v2-onmain.json
Pop-Location
```

```bash
git worktree add ../alexandrite-main main
(cd ../alexandrite-main && uv run --python 3.14 python ../alexandrite/v2/mood/realmood.py ../alexandrite/runs/mood/audit-v2.json ../alexandrite/runs/mood/realmood-v2-onmain.json)
```

If your clone isn't called `alexandrite`, change that name in the paths. Remove the second folder when you're done with `git worktree remove ..\alexandrite-main`.

## 6. Put every score in one file (1 minute)

```powershell
& {
  uv run --python 3.14 python v2\mood\realmood.py --score v2\mood\baseline\realmood.json
  uv run --python 3.14 python v2\mood\realmood.py --score runs\mood\realmood-v2-onmain.json
  uv run --python 3.14 python v2\mood\realmood.py --score runs\mood\realmood-v2.json
  uv run --python 3.14 python v2\mood\bends.py --score v2\mood\baseline\bends-after.json
  uv run --python 3.14 python v2\mood\bends.py --score runs\mood\bends-v2.json
  uv run --python 3.14 python v2\mood\audit.py --score v2\mood\baseline\audit-after2.json runs\mood\audit-v2.json
} | Tee-Object runs\mood\scores-v2.txt
```

```bash
{
  uv run --python 3.14 python v2/mood/realmood.py --score v2/mood/baseline/realmood.json
  uv run --python 3.14 python v2/mood/realmood.py --score runs/mood/realmood-v2-onmain.json
  uv run --python 3.14 python v2/mood/realmood.py --score runs/mood/realmood-v2.json
  uv run --python 3.14 python v2/mood/bends.py --score v2/mood/baseline/bends-after.json
  uv run --python 3.14 python v2/mood/bends.py --score runs/mood/bends-v2.json
  uv run --python 3.14 python v2/mood/audit.py --score v2/mood/baseline/audit-after2.json runs/mood/audit-v2.json
} | tee runs/mood/scores-v2.txt
```

## 7. Check the band order (10 to 25 minutes)

20 games between each pair of neighbouring bands. It uses every core and prints nothing until all games are done.

```powershell
uv run --python 3.14 python -m alexandrite.match 100 400 800 1200 1600 2000 --games 20 --out runs\mood\match-v2
Get-Content runs\mood\match-v2\results.md -TotalCount 12
```

```bash
uv run --python 3.14 python -m alexandrite.match 100 400 800 1200 1600 2000 --games 20 --out runs/mood/match-v2
head -12 runs/mood/match-v2/results.md
```

## Pass bars

| Check | Where to look | Pass |
|---|---|---|
| Mood changes moves, 800 and 1200 | `realmood-v2`, "moves the real mood changed" | 25% or more |
| Mood changes moves, 1600 and 2000 | same line | 15% or more |
| Risk doesn't cost too much | `bends-v2`, "all" table, `risky` row, "win% lost" | +3.0 or less |
| Band order | `match-v2/results.md`, "Score" column | every pair above 0.50 |
| Tilt is a short burst | `realmood-v2`, the `tilt` line | above 0.2 on 10 to 20% of moves at 800 and 1200, fewer higher up |

A pair between 0.40 and 0.60 is too close to call on 20 games. Run just that pair again with `--games 60` and a new `--out` folder.

Tilt is known to fire too often: a 2-game check had it above 0.2 on 34 of 52 bot moves. Expect to fix it (knob 5).

## If a bar misses

Turn one knob at a time.

1. Mood changes too few moves: raise `MOOD_BETA` in `alexandrite/bot.py` (now 1.5, try 2.5).
2. Still too few, mostly when confidence is low: raise the unconfident nudges in `bend()` in `alexandrite/state.py` (the `0.3 * unsure` on safety, and the `0.2 * r * unsure` on threat and activity).
3. Risk costs more than +3.0: lower `RISK_THREAT` in `alexandrite/state.py` (now 0.25).
4. Band order breaks: lower `MOOD_BETA`.
5. Tilt fires too often: make it come only from real shocks. In `regret()`, build tilt from only the part of a loss beyond `SURE` (1.5 pawns), and make the `observe()` trigger (`swing <= -1.5`) stricter. Don't change the `loss < 0.5` threshold that confidence and nerves use. Add a test in `tests/` that a small slip leaves tilt at 0 and a hung piece raises it.

After any change, run `pytest`, then steps 2, 3, 4, 6 and 7 again with a new suffix (`-v2b`, `-v2c`), in the step 6 file names too. Delete any leftover `runs/mood/*.part` first, or the run reuses results from the old code. Commit each knob change on its own (`raise mood beta to 2.5`).

## For the pull request

Paste the realmood, bends and match lines from the last `scores-*.txt` into the pull request, next to the `-onmain` numbers, and say which bars passed.
