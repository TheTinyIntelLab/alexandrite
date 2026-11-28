# Prompt: run Alexandrite's heavy tuning and report back

You're running a long tuning job for Alexandrite, a chess engine that plays like a person of a chosen rating, on this Windows PC (an Intel i7-14700K). Your job is to run the job, watch it, check the results, open a pull request and write a report. **You don't change any code.** If something in the code blocks you, stop and report it.

The repository is `TheTinyIntelLab/alexandrite`. Before you do anything, read `AGENTS.md` in the repository root from top to bottom. It explains the project, the rules, how tuning works, and the script you'll run (`tune.ps1`). This prompt tells you what to do and when. `AGENTS.md` tells you why. If they ever disagree, stop and ask.

## The goal

Tune the 1600 and 2000 bands against FIDE-rated classical games, so the bot's mistakes at those bands match real players'. Then measure the result on games the tuner never saw, and send it back as a pull request with an honest report.

The likely outcome is that tuning closes part of the gap to the humans but not all of it, because the engine itself is the limit near 2000. That's a fine result. Report it as it is.

## Hard rules

Break none of these. If following one means you can't finish, stop and report.

1. Don't edit any `.py` file, any test, `pyproject.toml` or `uv.lock`. The only files the pull request changes are `alexandrite/foresight.py`, `tuning.md` and `matches/`.
2. Don't hand-edit `foresight.py`. Every number in it must come from the tuner.
3. Stockfish only grades moves. Don't use it for anything else, and don't change how it's used.
4. Don't commit game files, `logs/`, `.engines/`, `.venv/` or anything else outside the three paths in rule 1.
5. Don't change `NODES` in `bot.py`, don't tune bands other than 1600 and 2000, and don't use rapid or blitz games.
6. Commit messages are short and lowercase with no trailing period. No `Co-Authored-By` lines and no "Generated with" lines, in commits or the pull request.
7. Don't invent numbers. Every figure in the report comes from a log file.

## Steps

Run every command from the repository root in PowerShell. If a step fails, look at the matching file in `logs\`, and see "When to stop" below before you retry anything.

### 1. Get the code

1. Fork `TheTinyIntelLab/alexandrite`, clone the fork, and create a branch from `main` called `tune-fide-classical`.
2. Write down the commit hash you started from (`git rev-parse --short HEAD`). It goes in the report.
3. Check that `AGENTS.md`, `tune.ps1` and `CONTRIBUTING.md` exist. If they don't, you have the wrong branch or an old clone. Stop and report.

### 2. Check the machine

1. Record the CPU, cores and threads, RAM, Windows version and BIOS version.
2. Ask Arjun whether the BIOS has Intel's microcode `0x12B` or later (see `AGENTS.md`). If it doesn't or he isn't sure, say so in the report and don't start the heavy run until he says to.
3. Ask him to pause Windows Updates for the day, and to keep the PC plugged in and on.
4. If uv is missing, install it: `powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"`, then open a new terminal.

### 3. Smoke run

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Smoke
```

It should take 20 to 40 minutes. It runs every step on a little data and doesn't change the band settings.

It passes if:
- every step finishes and the script prints "Smoke run done";
- `logs\summary.md` has three tables (before, after, tuning), each with rows for 1600 and 2000;
- `logs\setup-test.log` and `logs\test.log` end with a passing line ("N passed") and no failures.

Then undo what it touched and confirm the tree is clean:

```powershell
git checkout -- tuning.md matches
git status
```

`git status` should show nothing to commit.

If the smoke run fails, stop. Report the step, the last 50 lines of its log, and what you tried.

### 4. Heavy run

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1
```

Use the defaults. Don't change `-Positions`, `-Depth`, `-Rounds` or `-Bands`. The one setting you may change is `-Workers`, to keep temperatures safe. Expect 8 to 12 hours.

While it runs:
- For the first 15 minutes, check the CPU temperature every few minutes (HWiNFO or similar). If it stays at 95 °C or above for more than a minute, stop with Ctrl+C and restart with `-Workers 16`. Note this in the report.
- After that, check about once an hour that the current step's log in `logs\` is still growing and that CPU use is high. A step that shows near-zero CPU for more than 15 minutes is stuck. See "When to stop".
- Don't use the machine for anything heavy meanwhile. It skews nothing, since the search is capped by work and not time, but it slows the run down.

If the run stops partway through, finish with `-Step`. For example, if `after` failed:

```powershell
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step after
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step matches
powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step test
```

If `tune` itself died, run `-Step tune` again from the start, then `after`, `matches` and `test`. Each rerun of a step overwrites its own log, so copy `logs\summary.md` somewhere first if you want to keep it.

### 5. Check the results

Do these checks before you commit anything. Each one goes in the report.

1. **Did the tuning help on unseen games?** In `logs\summary.md`, compare the before and after held-out tables. For each band, is the bot's loss per move closer to the humans' after tuning?
2. **What changed?** Run `git diff alexandrite/foresight.py`.
   - Only the `PROFILE` rows should change. 1600 and 2000 are expected to change. 2400 and 3000 may change too, because the tuner raises higher bands so they stay at least as strong (look for "Clamped" lines in `logs\tune.log`). Any other change to the file is a problem.
   - List every setting that ended at a limit: horizon one ply from where it started, breadth 12 or 2, recognition 1.0 or 0, safety check 1.0, candidates 80 or 6, temperature 0.05.
3. **Are the bands still in order?** Open `matches\results.md`. Every band should score more than half its points against the band below it.
4. **Do the tests pass?** `logs\test.log` ends with "N passed" and no failures.
5. **Is the tree clean?** `git status` shows changes only in `alexandrite/foresight.py`, `tuning.md` and `matches/`.

### 6. Write tuning.md

The tuner wrote `tuning.md` with its command and table. Keep both, and add these sections under them in plain, short sentences (no em dashes, no hype):

- **Held-out check:** the before and after tables from `logs\summary.md`.
- **Band matches:** the pairing scores from `matches\results.md`.
- **Settings at their limits:** the list from check 2, and any "Clamped" lines.
- **Run:** CPU, RAM, workers, Stockfish version and depth, months of games, and how long each step took (from `logs\summary.md`).
- **Reading:** one paragraph on how much of the gap to the humans tuning closed at each band, what's left, and whether anything looked wrong.

### 7. Commit and open the pull request

```powershell
git add alexandrite/foresight.py tuning.md matches
git status
git commit -m "tune 1600 and 2000 on fide classical games"
git push -u origin tune-fide-classical
```

Before you commit, read the `git status` output: only those three paths should be staged.

Open a pull request from `tune-fide-classical` in the fork to `main` on `TheTinyIntelLab/alexandrite`, titled `tune 1600 and 2000 on fide classical games`. The body is the report below.

Open it as a **draft** if any of these is true:
- the after check is worse than the before check at either band;
- a band lost to the band below it in the matches;
- a test failed;
- you had to work around anything.

Say why at the top of the body.

## When to stop and ask

Stop, don't work around it, and report to Arjun if:
- a step fails twice in a row with the same error;
- anything asks you to edit code, tests or dependencies to continue;
- a step is stuck (near-zero CPU for 15 minutes), even after one restart;
- temperatures stay at 95 °C or above even with `-Workers 16`;
- `git diff` shows changes outside the three allowed paths that you didn't make on purpose;
- the numbers look impossible: a loss of 0.0% across hundreds of positions, a band with 0 positions, or the bot beating the humans by a wide margin.

When you stop, end any leftover `python` or `stockfish` processes in Task Manager.

## The report

Write this as the pull request body. Also give Arjun the same report in chat. If you stopped early, send it anyway: fill in what you have and mark the rest "not reached".

```markdown
## Status
Completed / Draft because ... / Stopped at step N because ...

## Run
- Started from commit: <hash>
- Machine: <CPU>, <cores>/<threads>, <RAM> GB, Windows <version>, BIOS <version>, microcode <version or "unknown">
- Stockfish <version>, depth <n>; Python <version>; workers <n>
- Data: <months> months, folder size <MB>
- Step times: setup <h>, fetch <h>, before <h>, tune <h>, after <h>, matches <h>, test <h>
- Smoke run: passed in <minutes>
- Peak CPU temperature: <°C>; worker changes: <none or what and why>

## Held-out check (games the tuner never saw)
<before table>
<after table>

## Tuning
<tuner table from tuning.md>
- Settings at their limits: <list or "none">
- Clamped: <lines from tune.log or "none">

## Band matches
<pairing scores from matches/results.md>

## Tests
<the final line of logs\test.log>

## Reading
<One honest paragraph. How much of the gap to the humans closed at 1600 and at 2000, what's left, and anything that looked off.>

## Problems
<Every error, retry, restart, warning or workaround, with the log file it came from. "None" if none.>
```

Attach `logs\summary.md`, `logs\tune.log`, `logs\before.log` and `logs\after.log` to the pull request as a comment (drag them in, or zip them). Don't commit them. Log paths may include the Windows user name, which is fine to share in this private repo.
