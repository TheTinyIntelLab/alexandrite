# Elo Band Tuning

The low bands are tuned to real games: `python -m alexandrite.tune ../data/animeshkingyt.jsonl --source chesscom --positions 300 --apply` on 450 chess.com games rated about 100 to 1000, with Stockfish at depth 10 as the referee. "Loss" is the mean win chance given away per move, and a blunder gives away 30% or more.

| Band | Positions | Human Loss | Human Blunder | Bot Before Loss | Bot Before Blunder | Bot After Loss | Bot After Blunder | Chosen Profile (h, br, rec, sc, cand, temp) |
| ---: | --------: | ---------: | ------------: | --------------: | -----------------: | -------------: | ----------------: | :------------------------------------------- |
|  100 |       300 |       8.7% |          9.0% |           13.7% |              18.7% |           8.2% |              9.0% | (2, 3, 0.00, 0.80, 8, 1.27) |
|  400 |       300 |       6.8% |          6.0% |           20.7% |              30.7% |           7.8% |              8.0% | (2, 4, 0.10, 1.00, 10, 0.29) |
|  800 |       300 |       4.8% |          3.0% |           10.1% |              14.0% |           4.8% |              3.0% | (3, 4, 0.20, 1.00, 14, 0.24) |

Bands above 800 have no human data at their rating in that file, so the tuner raised 1200, 1600 and 2000 only as far as needed to stay at least as strong as 800 (they now always check the opponent's reply, with a temperature of at most 0.24). Self-play after tuning, 10 games per pairing: 400 beat 100 0.85, 800 beat 400 1.00, 1200 beat 800 0.70, 1600 beat 1200 0.95.

The top bands are not tuned. On classical GM games fetched through Citrine, the bot gives away 6 to 7% per move at 2000, 2400 and 3000 whatever its settings, against 1 to 2.5% for the humans, so the engine itself is the limit there, not these settings.
