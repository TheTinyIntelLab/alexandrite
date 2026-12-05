# Engine design and experiments

This is the companion to the [research preprint](../paper/main.pdf).

## The psychology behind it

Each part of the bot borrows an idea from research on how people play and decide. The [paper](../paper/main.pdf) has the formulas and the references.

- **Candidate moves.** De Groot found that masters don't search much deeper than club players; they look at better moves first. So the bot considers captures, promotions, checks and rescues of loose pieces before quiet moves, and stronger bands consider more of them.
- **Recognition.** Chase and Simon showed that strong players spot familiar patterns without calculating. Spotting a fork, pin or discovered attack is a per-band chance that doesn't depend on how deep the bot looks.
- **Loss aversion.** People feel losses more than equal gains. Bad news moves confidence 0.9 times the room left, while good news moves it only 0.5 times.
- **Anxiety narrows attention.** A nervous bot looks fewer plies ahead, considers fewer moves, checks the opponent's reply less often and picks more loosely.
- **Gambling when behind.** People who are losing take risks they would refuse when ahead. A bot more than three pawns down gets riskier and goes for threats and tactics while keeping pieces on, and a confident bot leans toward even trades.
- **Respect.** It starts from the rating gap (facing someone stronger, the bot starts nervous and respectful), rises slowly with accurate moves and drops fast after a blunder the bot is sure about. A bot that stops respecting its opponent gets careless.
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
8. **Comparing views at different depths made the mood saw back and forth.** A fixed-depth search favours whoever is to move by about half a pawn, so every reply looked like a gift and the mood moved on quiet moves. Ending both looks on the same ply cut the gap from 0.39 pawns to under 0.05.
9. **A shallow judge sees mistakes everywhere.** At 1200 the bot called 41% of sound moves mistakes, so respect drained against perfect play. Respect now drops only on moves the bot judges to lose 1.5 pawns or more.
10. **Pawns are the wrong unit for feelings.** A pawn won back at -9 cheered a lost bot as much as a pawn won at equality. Counting winning chances instead took its confidence in lost positions at 1600 from -0.10 to -0.62.
11. **A mood that's wired in isn't a mood that matters.** Pushed to extremes, nervousness costs 9.5% win chance per move. But replaying real games with and without the mood the bot actually had, it changed 13% of moves, while a new random seed changed 42%, and not in a consistent direction. That's the main open problem.

## Earlier experiments

Bands 100 to 800 are tuned against 450 real chess.com games, with Stockfish only as the referee and the mood switched off. "Loss" is the mean win chance given away per move; a blunder gives away 30% or more.

| Band | Humans: loss / blunders | Bot before tuning | Bot after tuning |
| --- | ---: | ---: | ---: |
| 100 | 8.7% / 9.0% | 13.7% / 18.7% | 8.2% / 9.0% |
| 400 | 6.8% / 6.0% | 20.7% / 30.7% | 7.8% / 8.0% |
| 800 | 4.8% / 3.0% | 10.1% / 14.0% | 4.8% / 3.0% |

`alexandrite/fetch.py` pulls games through the [Citrine](https://github.com/RomanticTinkerer/citrine) API (Lichess GM accounts, plus PGN Mentor collections of Kasparov, Anand, Carlsen, Karpov, Fischer, Tal, Nakamura, Caruana, Ding, Gukesh and Morphy), and `alexandrite/tune.py` compares the bot with those players on the same positions. On classical GM games the bot at 2000 gives away 6.8% per move, against 1 to 2.5% for the humans and 4.9% for its own engine picking alone. That was with the first engine. The 1600 and 2000 bands have since been tuned on classical tournament games.

The search uses a node budget so a faster CPU finishes the same work sooner. The older profiles in the preprint took under 0.5 seconds per move up to 1600 and about 2.5 seconds at the top bands on a Ryzen AI 330.

There's also an experimental learned evaluation, `alexandrite/net.py`: fixed piece values plus a small net (about 400K parameters) that learns everything positional from who went on to win 38,655 classical games. It never sees a Stockfish score. Training also asks that a quiet move barely change the score, so the bot's mood doesn't jump. On held-out grandmaster positions, the bot gives away 6.7 to 7.1% win chance per move with it. The experimental evaluator is off by default. Turn it on with `ALEXANDRITE_EVAL=net`, and retrain it with `uv run python -m alexandrite.train_net ../data/citrine/games.jsonl`.
