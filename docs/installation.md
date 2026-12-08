# Installation and builds

Check out the [Alexandrite v1 release](https://github.com/TheTinyIntelLab/alexandrite/releases/tag/v1.0.0)
for desktop and UCI binaries for Windows x86-64, macOS (Apple silicon and Intel) and Linux
x86-64, plus the Python wheel. Install the downloaded wheel
into your own Python environment with `python -m pip install path/to/alexandrite-1.0.0-py3-none-any.whl`.

From a source checkout, run `uv sync --python 3.14`, then
`uv run alexandrite --elo 1600 --me 1400` for the browser game or
`uv run alexandrite-uci` for UCI. The browser listens on port 8765 by default.
Set `ALEXANDRITE_HOST=0.0.0.0` and `PORT` to serve it to other machines.

The desktop app opens in its own window when Chrome or Edge is available, or
in your browser otherwise. It displays the bot's mood throughout the game.
Hold the right mouse button and drag to draw an arrow on a position.

Stockfish is optional for local play. Set `STOCKFISH` to the executable for
move review, or install it under `.engines/stockfish/`. Tests that need it
skip if it is missing.

Build the app and the engine for your system with:

```bash
uv run --with pyinstaller python packaging/build.py --stockfish /path/to/stockfish
```

The outputs go to `dist/`. The app bundles the supplied Stockfish executable.
See the [third-party notices](../packaging/THIRD-PARTY.md) for distribution terms.

Pushing a `v*` tag builds the app and the engine for every system on GitHub Actions,
starts each app to check that it plays, and attaches the files to the release.

Run `uv build` to build Python distributions, `uv run pytest` to run the tests,
and `tectonic paper/main.tex` to rebuild the preprint.

To replay the original band-match protocol or run a Stockfish calibration:

```bash
uv run python -m alexandrite.match 100 400 800 1200 1600 2000 --games 10 --out logs/band-matches
uv run python -m alexandrite.calibrate 1200 1600
```

Band matches write PGNs with mood values in the move comments. See the
[match reports](../matches/) and [tuning guide](../CONTRIBUTING.md) for the
classical-game protocol.
