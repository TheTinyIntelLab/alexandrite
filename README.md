<div align="center">
  <img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/logo.png" width="160" alt="Alexandrite logo" />
  <h1>Alexandrite</h1>
  <p>A human-like chess engine that plays from a mood</p>
</div>

<div align="center">
  <a href="https://thetinyintelligencelab.vercel.app/"><img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/lab_badge.svg" alt="The Tiny Intelligence Lab" /></a>
  <a href="https://github.com/TheTinyIntelLab/alexandrite/releases/latest"><img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/status_badge.svg" alt="Version 1.1.0" /></a>
  <a href="https://github.com/TheTinyIntelLab/alexandrite/blob/main/paper/main.pdf"><img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/paper_badge.svg" alt="Research preprint" /></a>
  <a href="https://github.com/TheTinyIntelLab/alexandrite/blob/main/LICENSE"><img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/license_badge.svg" alt="Code license: Apache 2.0" /></a>
</div>

<p align="center">
  <a href="#use">Play</a> &middot;
  <a href="https://huggingface.co/TheTinyIntelLab/alexandrite">Model</a> &middot;
  <a href="#results">Evaluation</a> &middot;
  <a href="#install">Quick start</a> &middot;
  <a href="https://github.com/TheTinyIntelLab/alexandrite/releases/latest">Downloads</a> &middot;
  <a href="#license">License</a> &middot;
  <a href="#citation">Citation</a>
</p>

<p align="center"><a href="https://github.com/TheTinyIntelLab/alexandrite/blob/main/paper/main.pdf">Read the research preprint</a></p>

Alexandrite tries to play chess like a person of a chosen rating. It searches a short list of moves and adjusts how it looks ahead, checks replies and chooses a move using four numbers that change during the game: confidence, nervousness, risk and respect. The band numbers describe play settings. Their actual strength depends on the opponent and test conditions. Since 1.0.0, the UCI options, command-line flags and Python entry points only change in a new major version.

## How it works

Alexandrite notices captures, checks and rescues before quiet moves. A small logistic model learned from human games helps order the candidates and, after a safety check, helps choose among them. The engine searches that shortlist with a fixed node budget and scores positions with named rules fitted to FIDE classical game outcomes. Its own assessment of each move feeds back into the mood.

<img src="https://raw.githubusercontent.com/TheTinyIntelLab/alexandrite/main/images/overview.svg" alt="A cycle in which search scores and mood shape move choice, then the engine's assessment of each move updates the mood." width="100%" />

Stockfish grades moves for evaluation and review and can play the other side in the app. Alexandrite chooses its own moves. The [engine notes](https://github.com/TheTinyIntelLab/alexandrite/blob/main/docs/engine-design.md) cover the psychology and the behavior that changed during development.

## Install

Download the desktop app or the UCI engine for Windows x86-64, macOS (Apple silicon and Intel) or Linux x86-64 from the [latest release](https://github.com/TheTinyIntelLab/alexandrite/releases/latest). The desktop app bundles Stockfish for game review. On a Mac, both need macOS 14 or newer. On Linux, use `chmod +x` before opening the download. The downloads aren't signed yet. On Windows, click "More info" and then "Run anyway". On macOS, open the app once, then click "Open Anyway" under System Settings > Privacy & Security.

With Python 3.11 or newer, you can install it from PyPI instead. `alexandrite` opens the game in your browser:

```bash
pip install alexandrite
alexandrite
```

To run from a source checkout with [uv](https://docs.astral.sh/uv/):

```bash
uv sync --python 3.14
uv run alexandrite --elo 1600
```

Use `uv run pytest` from a checkout to test the code. See the [build notes](https://github.com/TheTinyIntelLab/alexandrite/blob/main/docs/installation.md) for packaging and rebuilding the paper.

## Use

The desktop app lets you pick the bot's rating, chart its mood after every move, and review the game. Save PGN downloads the game, and the start screen can load a PGN and carry on from its last move. Run `uv run alexandrite --elo 1600 --me 1400` to set both ratings from a source checkout. The second rating sets the bot's starting expectations.

In a chess program, add the downloaded `alexandrite-engine` as a UCI engine and set `UCI_Elo` between 100 and 3000. `UCI_Opponent` can supply your rating in clients that support it. With the Python installation, use `alexandrite-uci` or `alexandrite --uci`.

[Alexandrite on Hugging Face](https://huggingface.co/TheTinyIntelLab/alexandrite) contains the exact 1,599-weight move-habit prior used by the engine, with a CPU example for scoring legal moves on a board position. The engine already bundles these weights.

## Results

Alexandrite 1.0.0 matched 271 of 750 human moves on held-out Maia-2 positions (36.1%). At the 1200 setting, it solved 89 of 879 ECM positions. The [benchmark report](https://github.com/TheTinyIntelLab/alexandrite/blob/main/benchmarks.md) lists scores for all six suites and how to rerun them.

In a separate [FIDE classical run](https://github.com/TheTinyIntelLab/alexandrite/blob/main/tuning.md), tuning closed about a quarter of the held-out win-chance-loss gap at 1600 and 2000. In the [follow-up matches](https://github.com/TheTinyIntelLab/alexandrite/blob/main/matches/fide-classical.md), 2000 took 13 of 20 points against 1600, and 2400 took 5.5 of 20 against 2000.

## Limitations

In the preprint's replay of 548 positions, using the mood from the game changed 13% of moves versus the resting mood at the same seed. Changing the seed at the resting mood changed 42%. The mood changed some moves for the better and others for the worse.

The lowest bands were tuned on one player's mostly fast games. The FIDE tuning covers 1600 and 2000, and those bands still gave away more winning chance than the human players. The 3000 setting played well below its label in a small Stockfish calibration run.

## Documentation and repository

- [Preprint](https://github.com/TheTinyIntelLab/alexandrite/blob/main/paper/main.pdf) and [LaTeX source](https://github.com/TheTinyIntelLab/alexandrite/blob/main/paper/main.tex) cover the method, psychology and mood replay.
- [Benchmarks](https://github.com/TheTinyIntelLab/alexandrite/blob/main/benchmarks.md), [classical tuning](https://github.com/TheTinyIntelLab/alexandrite/blob/main/tuning.md) and [match reports](https://github.com/TheTinyIntelLab/alexandrite/tree/main/matches/) record results and reproduction commands.
- [Engine notes](https://github.com/TheTinyIntelLab/alexandrite/blob/main/docs/engine-design.md) cover design decisions and earlier experiments.
- [Installation and builds](https://github.com/TheTinyIntelLab/alexandrite/blob/main/docs/installation.md) covers the desktop app, UCI, Stockfish and rebuilding the paper.
- [Changelog](https://github.com/TheTinyIntelLab/alexandrite/blob/main/CHANGELOG.md) and [contribution guide](https://github.com/TheTinyIntelLab/alexandrite/blob/main/CONTRIBUTING.md) cover release history and the tuning workflow.
- `alexandrite/` contains the engine and app, `bench/` the benchmark harness, and `tests/` the test suite.

## License

Alexandrite's original code is licensed under [Apache 2.0](https://github.com/TheTinyIntelLab/alexandrite/blob/main/LICENSE). The ready-made app and engine also bundle GPL software. See the [third-party notices](https://github.com/TheTinyIntelLab/alexandrite/blob/main/packaging/THIRD-PARTY.md) for the terms that apply to those downloads.

## Citation

Use [CITATION.cff](https://github.com/TheTinyIntelLab/alexandrite/blob/main/CITATION.cff) to cite the software and the [preprint](https://github.com/TheTinyIntelLab/alexandrite/blob/main/paper/main.pdf) by Animesh Singh and Arjun Vijay Prakash of The Tiny Intelligence Lab.
