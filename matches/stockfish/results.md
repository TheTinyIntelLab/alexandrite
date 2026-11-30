# Bands against Stockfish

Stockfish 1320 to 3190 with UCI_LimitStrength, 0.1 s per move. Bands below 1320 play it at 1320, so their estimate is a rough bound. 10 games per band, colours alternating. The estimate assumes the usual Elo curve and is clamped at 2% and 98%, so a sweep reads as about 676 points from Stockfish's rating; with so few games, treat it as a rough guide.

| Band | Stockfish Elo | Bot wins / draws / losses | Bot points | Score | Estimate |
|---:|---:|---|---:|---:|---:|
| 100 | 1320 | 0 / 0 / 10 | 0 / 10 | 0.00 | 644 |
| 400 | 1320 | 0 / 0 / 10 | 0 / 10 | 0.00 | 644 |
| 800 | 1320 | 1 / 1 / 8 | 1.5 / 10 | 0.15 | 1019 |
| 1200 | 1320 | 3 / 0 / 7 | 3 / 10 | 0.30 | 1173 |
| 1600 | 1600 | 1 / 1 / 8 | 1.5 / 10 | 0.15 | 1299 |
| 2000 | 2000 | 0 / 1 / 9 | 0.5 / 10 | 0.05 | 1488 |
| 2400 | 2400 | 0 / 4 / 6 | 2 / 10 | 0.20 | 2159 |
| 3000 | 3000 | 0 / 0 / 10 | 0 / 10 | 0.00 | 2324 |

| Band | Stockfish Elo | Game | White | Black | Result | Bot points | Plies | Ending | PGN |
|---:|---:|---:|---|---|---|---:|---:|---|---|
| 100 | 1320 | 1 | alexandrite 100 | stockfish 1320 | 0-1 | 0 | 68 | checkmate | [100-vs-sf1320-game01.pgn](100-vs-sf1320-game01.pgn) |
| 100 | 1320 | 2 | stockfish 1320 | alexandrite 100 | 1-0 | 0 | 43 | checkmate | [100-vs-sf1320-game02.pgn](100-vs-sf1320-game02.pgn) |
| 100 | 1320 | 3 | alexandrite 100 | stockfish 1320 | 0-1 | 0 | 20 | checkmate | [100-vs-sf1320-game03.pgn](100-vs-sf1320-game03.pgn) |
| 100 | 1320 | 4 | stockfish 1320 | alexandrite 100 | 1-0 | 0 | 55 | checkmate | [100-vs-sf1320-game04.pgn](100-vs-sf1320-game04.pgn) |
| 100 | 1320 | 5 | alexandrite 100 | stockfish 1320 | 0-1 | 0 | 34 | checkmate | [100-vs-sf1320-game05.pgn](100-vs-sf1320-game05.pgn) |
| 100 | 1320 | 6 | stockfish 1320 | alexandrite 100 | 1-0 | 0 | 103 | checkmate | [100-vs-sf1320-game06.pgn](100-vs-sf1320-game06.pgn) |
| 100 | 1320 | 7 | alexandrite 100 | stockfish 1320 | 0-1 | 0 | 60 | checkmate | [100-vs-sf1320-game07.pgn](100-vs-sf1320-game07.pgn) |
| 100 | 1320 | 8 | stockfish 1320 | alexandrite 100 | 1-0 | 0 | 45 | checkmate | [100-vs-sf1320-game08.pgn](100-vs-sf1320-game08.pgn) |
| 100 | 1320 | 9 | alexandrite 100 | stockfish 1320 | 0-1 | 0 | 86 | checkmate | [100-vs-sf1320-game09.pgn](100-vs-sf1320-game09.pgn) |
| 100 | 1320 | 10 | stockfish 1320 | alexandrite 100 | 1-0 | 0 | 55 | checkmate | [100-vs-sf1320-game10.pgn](100-vs-sf1320-game10.pgn) |
| 400 | 1320 | 1 | alexandrite 400 | stockfish 1320 | 0-1 | 0 | 46 | checkmate | [400-vs-sf1320-game01.pgn](400-vs-sf1320-game01.pgn) |
| 400 | 1320 | 2 | stockfish 1320 | alexandrite 400 | 1-0 | 0 | 31 | checkmate | [400-vs-sf1320-game02.pgn](400-vs-sf1320-game02.pgn) |
| 400 | 1320 | 3 | alexandrite 400 | stockfish 1320 | 0-1 | 0 | 34 | checkmate | [400-vs-sf1320-game03.pgn](400-vs-sf1320-game03.pgn) |
| 400 | 1320 | 4 | stockfish 1320 | alexandrite 400 | 1-0 | 0 | 75 | checkmate | [400-vs-sf1320-game04.pgn](400-vs-sf1320-game04.pgn) |
| 400 | 1320 | 5 | alexandrite 400 | stockfish 1320 | 0-1 | 0 | 60 | checkmate | [400-vs-sf1320-game05.pgn](400-vs-sf1320-game05.pgn) |
| 400 | 1320 | 6 | stockfish 1320 | alexandrite 400 | 1-0 | 0 | 91 | checkmate | [400-vs-sf1320-game06.pgn](400-vs-sf1320-game06.pgn) |
| 400 | 1320 | 7 | alexandrite 400 | stockfish 1320 | 0-1 | 0 | 48 | checkmate | [400-vs-sf1320-game07.pgn](400-vs-sf1320-game07.pgn) |
| 400 | 1320 | 8 | stockfish 1320 | alexandrite 400 | 1-0 | 0 | 79 | checkmate | [400-vs-sf1320-game08.pgn](400-vs-sf1320-game08.pgn) |
| 400 | 1320 | 9 | alexandrite 400 | stockfish 1320 | 0-1 | 0 | 102 | checkmate | [400-vs-sf1320-game09.pgn](400-vs-sf1320-game09.pgn) |
| 400 | 1320 | 10 | stockfish 1320 | alexandrite 400 | 1-0 | 0 | 69 | checkmate | [400-vs-sf1320-game10.pgn](400-vs-sf1320-game10.pgn) |
| 800 | 1320 | 1 | alexandrite 800 | stockfish 1320 | 0-1 | 0 | 68 | checkmate | [800-vs-sf1320-game01.pgn](800-vs-sf1320-game01.pgn) |
| 800 | 1320 | 2 | stockfish 1320 | alexandrite 800 | 1-0 | 0 | 33 | checkmate | [800-vs-sf1320-game02.pgn](800-vs-sf1320-game02.pgn) |
| 800 | 1320 | 3 | alexandrite 800 | stockfish 1320 | 0-1 | 0 | 86 | checkmate | [800-vs-sf1320-game03.pgn](800-vs-sf1320-game03.pgn) |
| 800 | 1320 | 4 | stockfish 1320 | alexandrite 800 | 0-1 | 1 | 92 | checkmate | [800-vs-sf1320-game04.pgn](800-vs-sf1320-game04.pgn) |
| 800 | 1320 | 5 | alexandrite 800 | stockfish 1320 | 0-1 | 0 | 62 | checkmate | [800-vs-sf1320-game05.pgn](800-vs-sf1320-game05.pgn) |
| 800 | 1320 | 6 | stockfish 1320 | alexandrite 800 | 1-0 | 0 | 51 | checkmate | [800-vs-sf1320-game06.pgn](800-vs-sf1320-game06.pgn) |
| 800 | 1320 | 7 | alexandrite 800 | stockfish 1320 | 0-1 | 0 | 42 | checkmate | [800-vs-sf1320-game07.pgn](800-vs-sf1320-game07.pgn) |
| 800 | 1320 | 8 | stockfish 1320 | alexandrite 800 | 1/2-1/2 | 0.5 | 118 | threefold repetition | [800-vs-sf1320-game08.pgn](800-vs-sf1320-game08.pgn) |
| 800 | 1320 | 9 | alexandrite 800 | stockfish 1320 | 0-1 | 0 | 28 | checkmate | [800-vs-sf1320-game09.pgn](800-vs-sf1320-game09.pgn) |
| 800 | 1320 | 10 | stockfish 1320 | alexandrite 800 | 1-0 | 0 | 77 | checkmate | [800-vs-sf1320-game10.pgn](800-vs-sf1320-game10.pgn) |
| 1200 | 1320 | 1 | alexandrite 1200 | stockfish 1320 | 0-1 | 0 | 56 | checkmate | [1200-vs-sf1320-game01.pgn](1200-vs-sf1320-game01.pgn) |
| 1200 | 1320 | 2 | stockfish 1320 | alexandrite 1200 | 0-1 | 1 | 74 | checkmate | [1200-vs-sf1320-game02.pgn](1200-vs-sf1320-game02.pgn) |
| 1200 | 1320 | 3 | alexandrite 1200 | stockfish 1320 | 0-1 | 0 | 64 | checkmate | [1200-vs-sf1320-game03.pgn](1200-vs-sf1320-game03.pgn) |
| 1200 | 1320 | 4 | stockfish 1320 | alexandrite 1200 | 1-0 | 0 | 187 | checkmate | [1200-vs-sf1320-game04.pgn](1200-vs-sf1320-game04.pgn) |
| 1200 | 1320 | 5 | alexandrite 1200 | stockfish 1320 | 0-1 | 0 | 174 | checkmate | [1200-vs-sf1320-game05.pgn](1200-vs-sf1320-game05.pgn) |
| 1200 | 1320 | 6 | stockfish 1320 | alexandrite 1200 | 1-0 | 0 | 105 | checkmate | [1200-vs-sf1320-game06.pgn](1200-vs-sf1320-game06.pgn) |
| 1200 | 1320 | 7 | alexandrite 1200 | stockfish 1320 | 1-0 | 1 | 97 | checkmate | [1200-vs-sf1320-game07.pgn](1200-vs-sf1320-game07.pgn) |
| 1200 | 1320 | 8 | stockfish 1320 | alexandrite 1200 | 1-0 | 0 | 41 | checkmate | [1200-vs-sf1320-game08.pgn](1200-vs-sf1320-game08.pgn) |
| 1200 | 1320 | 9 | alexandrite 1200 | stockfish 1320 | 0-1 | 0 | 76 | checkmate | [1200-vs-sf1320-game09.pgn](1200-vs-sf1320-game09.pgn) |
| 1200 | 1320 | 10 | stockfish 1320 | alexandrite 1200 | 0-1 | 1 | 70 | checkmate | [1200-vs-sf1320-game10.pgn](1200-vs-sf1320-game10.pgn) |
| 1600 | 1600 | 1 | alexandrite 1600 | stockfish 1600 | 0-1 | 0 | 78 | checkmate | [1600-vs-sf1600-game01.pgn](1600-vs-sf1600-game01.pgn) |
| 1600 | 1600 | 2 | stockfish 1600 | alexandrite 1600 | 1-0 | 0 | 15 | checkmate | [1600-vs-sf1600-game02.pgn](1600-vs-sf1600-game02.pgn) |
| 1600 | 1600 | 3 | alexandrite 1600 | stockfish 1600 | 0-1 | 0 | 64 | checkmate | [1600-vs-sf1600-game03.pgn](1600-vs-sf1600-game03.pgn) |
| 1600 | 1600 | 4 | stockfish 1600 | alexandrite 1600 | 0-1 | 1 | 212 | checkmate | [1600-vs-sf1600-game04.pgn](1600-vs-sf1600-game04.pgn) |
| 1600 | 1600 | 5 | alexandrite 1600 | stockfish 1600 | 0-1 | 0 | 56 | checkmate | [1600-vs-sf1600-game05.pgn](1600-vs-sf1600-game05.pgn) |
| 1600 | 1600 | 6 | stockfish 1600 | alexandrite 1600 | 1-0 | 0 | 91 | checkmate | [1600-vs-sf1600-game06.pgn](1600-vs-sf1600-game06.pgn) |
| 1600 | 1600 | 7 | alexandrite 1600 | stockfish 1600 | 0-1 | 0 | 86 | checkmate | [1600-vs-sf1600-game07.pgn](1600-vs-sf1600-game07.pgn) |
| 1600 | 1600 | 8 | stockfish 1600 | alexandrite 1600 | 1-0 | 0 | 43 | checkmate | [1600-vs-sf1600-game08.pgn](1600-vs-sf1600-game08.pgn) |
| 1600 | 1600 | 9 | alexandrite 1600 | stockfish 1600 | 1/2-1/2 | 0.5 | 109 | threefold repetition | [1600-vs-sf1600-game09.pgn](1600-vs-sf1600-game09.pgn) |
| 1600 | 1600 | 10 | stockfish 1600 | alexandrite 1600 | 1-0 | 0 | 55 | checkmate | [1600-vs-sf1600-game10.pgn](1600-vs-sf1600-game10.pgn) |
| 2000 | 2000 | 1 | alexandrite 2000 | stockfish 2000 | 0-1 | 0 | 78 | checkmate | [2000-vs-sf2000-game01.pgn](2000-vs-sf2000-game01.pgn) |
| 2000 | 2000 | 2 | stockfish 2000 | alexandrite 2000 | 1-0 | 0 | 119 | checkmate | [2000-vs-sf2000-game02.pgn](2000-vs-sf2000-game02.pgn) |
| 2000 | 2000 | 3 | alexandrite 2000 | stockfish 2000 | 0-1 | 0 | 64 | checkmate | [2000-vs-sf2000-game03.pgn](2000-vs-sf2000-game03.pgn) |
| 2000 | 2000 | 4 | stockfish 2000 | alexandrite 2000 | 1-0 | 0 | 31 | checkmate | [2000-vs-sf2000-game04.pgn](2000-vs-sf2000-game04.pgn) |
| 2000 | 2000 | 5 | alexandrite 2000 | stockfish 2000 | 1/2-1/2 | 0.5 | 63 | threefold repetition | [2000-vs-sf2000-game05.pgn](2000-vs-sf2000-game05.pgn) |
| 2000 | 2000 | 6 | stockfish 2000 | alexandrite 2000 | 1-0 | 0 | 53 | checkmate | [2000-vs-sf2000-game06.pgn](2000-vs-sf2000-game06.pgn) |
| 2000 | 2000 | 7 | alexandrite 2000 | stockfish 2000 | 0-1 | 0 | 44 | checkmate | [2000-vs-sf2000-game07.pgn](2000-vs-sf2000-game07.pgn) |
| 2000 | 2000 | 8 | stockfish 2000 | alexandrite 2000 | 1-0 | 0 | 141 | checkmate | [2000-vs-sf2000-game08.pgn](2000-vs-sf2000-game08.pgn) |
| 2000 | 2000 | 9 | alexandrite 2000 | stockfish 2000 | 0-1 | 0 | 74 | checkmate | [2000-vs-sf2000-game09.pgn](2000-vs-sf2000-game09.pgn) |
| 2000 | 2000 | 10 | stockfish 2000 | alexandrite 2000 | 1-0 | 0 | 45 | checkmate | [2000-vs-sf2000-game10.pgn](2000-vs-sf2000-game10.pgn) |
| 2400 | 2400 | 1 | alexandrite 2400 | stockfish 2400 | 0-1 | 0 | 98 | checkmate | [2400-vs-sf2400-game01.pgn](2400-vs-sf2400-game01.pgn) |
| 2400 | 2400 | 2 | stockfish 2400 | alexandrite 2400 | 1/2-1/2 | 0.5 | 52 | threefold repetition | [2400-vs-sf2400-game02.pgn](2400-vs-sf2400-game02.pgn) |
| 2400 | 2400 | 3 | alexandrite 2400 | stockfish 2400 | 0-1 | 0 | 120 | checkmate | [2400-vs-sf2400-game03.pgn](2400-vs-sf2400-game03.pgn) |
| 2400 | 2400 | 4 | stockfish 2400 | alexandrite 2400 | 1/2-1/2 | 0.5 | 72 | threefold repetition | [2400-vs-sf2400-game04.pgn](2400-vs-sf2400-game04.pgn) |
| 2400 | 2400 | 5 | alexandrite 2400 | stockfish 2400 | 0-1 | 0 | 76 | checkmate | [2400-vs-sf2400-game05.pgn](2400-vs-sf2400-game05.pgn) |
| 2400 | 2400 | 6 | stockfish 2400 | alexandrite 2400 | 1/2-1/2 | 0.5 | 162 | threefold repetition | [2400-vs-sf2400-game06.pgn](2400-vs-sf2400-game06.pgn) |
| 2400 | 2400 | 7 | alexandrite 2400 | stockfish 2400 | 1/2-1/2 | 0.5 | 55 | threefold repetition | [2400-vs-sf2400-game07.pgn](2400-vs-sf2400-game07.pgn) |
| 2400 | 2400 | 8 | stockfish 2400 | alexandrite 2400 | 1-0 | 0 | 63 | checkmate | [2400-vs-sf2400-game08.pgn](2400-vs-sf2400-game08.pgn) |
| 2400 | 2400 | 9 | alexandrite 2400 | stockfish 2400 | 0-1 | 0 | 46 | checkmate | [2400-vs-sf2400-game09.pgn](2400-vs-sf2400-game09.pgn) |
| 2400 | 2400 | 10 | stockfish 2400 | alexandrite 2400 | 1-0 | 0 | 49 | checkmate | [2400-vs-sf2400-game10.pgn](2400-vs-sf2400-game10.pgn) |
| 3000 | 3000 | 1 | alexandrite 3000 | stockfish 3000 | 0-1 | 0 | 22 | checkmate | [3000-vs-sf3000-game01.pgn](3000-vs-sf3000-game01.pgn) |
| 3000 | 3000 | 2 | stockfish 3000 | alexandrite 3000 | 1-0 | 0 | 57 | checkmate | [3000-vs-sf3000-game02.pgn](3000-vs-sf3000-game02.pgn) |
| 3000 | 3000 | 3 | alexandrite 3000 | stockfish 3000 | 0-1 | 0 | 98 | checkmate | [3000-vs-sf3000-game03.pgn](3000-vs-sf3000-game03.pgn) |
| 3000 | 3000 | 4 | stockfish 3000 | alexandrite 3000 | 1-0 | 0 | 47 | checkmate | [3000-vs-sf3000-game04.pgn](3000-vs-sf3000-game04.pgn) |
| 3000 | 3000 | 5 | alexandrite 3000 | stockfish 3000 | 0-1 | 0 | 52 | checkmate | [3000-vs-sf3000-game05.pgn](3000-vs-sf3000-game05.pgn) |
| 3000 | 3000 | 6 | stockfish 3000 | alexandrite 3000 | 1-0 | 0 | 25 | checkmate | [3000-vs-sf3000-game06.pgn](3000-vs-sf3000-game06.pgn) |
| 3000 | 3000 | 7 | alexandrite 3000 | stockfish 3000 | 0-1 | 0 | 118 | checkmate | [3000-vs-sf3000-game07.pgn](3000-vs-sf3000-game07.pgn) |
| 3000 | 3000 | 8 | stockfish 3000 | alexandrite 3000 | 1-0 | 0 | 23 | checkmate | [3000-vs-sf3000-game08.pgn](3000-vs-sf3000-game08.pgn) |
| 3000 | 3000 | 9 | alexandrite 3000 | stockfish 3000 | 0-1 | 0 | 68 | checkmate | [3000-vs-sf3000-game09.pgn](3000-vs-sf3000-game09.pgn) |
| 3000 | 3000 | 10 | stockfish 3000 | alexandrite 3000 | 1-0 | 0 | 29 | checkmate | [3000-vs-sf3000-game10.pgn](3000-vs-sf3000-game10.pgn) |
