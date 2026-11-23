# Elo Band Tuning

Measured with `python -m alexandrite.tune` on the user's 450 chess.com games and 40,535 classical GM games fetched through Citrine (`--source pgn chesscom`, 300 positions per band, Stockfish depth 10 as referee).
**Not applied.** At 2000 and up the bot loses about 10% win chance per move whatever the settings, against 1 to 2% for GMs, so the search pushed every band toward the same profile and the band order broke in self-play (1600 scored only 0.25 against 1200). The engine's own strength is the limit, not these settings. The PROFILE in foresight.py keeps its earlier values until the engine gets stronger.

| Band | Positions | Human Loss | Human Blunder | Bot Before Loss | Bot Before Blunder | Bot After Loss | Bot After Blunder | Chosen Profile (h, br, rec, sc, cand, temp) |
| ---: | --------: | ---------: | ------------: | --------------: | -----------------: | -------------: | ----------------: | :------------------------------------------- |
|  100 |       300 |       8.5% |          9.3% |            9.2% |              10.7% |           8.2% |              9.3% | (3, 3, 0.00, 0.80, 8, 2.00) |
|  400 |       300 |       6.8% |          5.3% |            8.2% |               8.7% |           6.8% |              6.7% | (3, 4, 0.10, 1.00, 10, 0.45) |
|  800 |       300 |       5.0% |          3.3% |            7.4% |               9.0% |           6.0% |              5.7% | (3, 4, 0.20, 1.00, 14, 0.15) |
| 2000 |       300 |       2.4% |          1.0% |           11.0% |              14.0% |           9.7% |             10.7% | (3, 6, 0.80, 1.00, 30, 0.14) |
| 2400 |       300 |       1.6% |          0.0% |           10.9% |              13.7% |          10.4% |             12.0% | (3, 7, 0.95, 1.00, 40, 0.09) |
| 3000 |       300 |       1.2% |          0.0% |            9.6% |              14.7% |           9.4% |             13.7% | (7, 8, 1.00, 1.00, 60, 0.05) |
