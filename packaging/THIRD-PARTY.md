# Third-party software in the Alexandrite builds

Alexandrite's own code is under the Apache License 2.0. The ready-made app and engine also contain other
people's free software, which keeps its own license:

- **python-chess** (both builds): the chess rules library the bot is built on, by Niklas Fiekas and contributors,
  under the GNU General Public License version 3 or later. Source: https://github.com/niklasf/python-chess
- **NumPy** (both builds): under the BSD 3-Clause license. Source: https://github.com/numpy/numpy
- **Stockfish 19** (the app only): the free chess engine by the Stockfish developers (see STOCKFISH-AUTHORS),
  under the GNU General Public License version 3. The apps carry the unmodified official build, except the Intel
  Mac app, which carries an unmodified build of the same release's source (tag sf_19), made with
  `make build ARCH=x86-64-sse41-popcnt`. Source and releases: https://github.com/official-stockfish/Stockfish

Because the builds include GPL software, each build as a whole is distributed under the terms of the GNU General
Public License version 3, whose text is in STOCKFISH-Copying.txt. Alexandrite's source code on its own stays under
Apache 2.0, and Apache 2.0 code may be combined into GPL-3.0 works.

Alexandrite only uses Stockfish to rate moves and show an evaluation. The bot never uses it to choose a move.
