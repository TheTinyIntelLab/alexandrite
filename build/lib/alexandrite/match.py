"""Play the bands against each other and keep every game.

    python -m alexandrite.match 400 800 1200 1600 2000 --games 10 --out matches

Each neighbouring pair of bands plays `--games` games with colours alternating. Every game is
saved as a PGN (the bot's mood after each move goes in the move comments), and results.md
lists who won every game plus each pairing's score.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import chess.pgn

from .bot import Bot


def mood(bot):
    s = bot.state
    return f"conf {s.confidence:+.2f} nerv {s.nervousness:.2f} risk {s.risk:.2f} resp {s.respect:.2f}"


def game(white_elo, black_elo, seed, max_plies=300):
    """One game between two bots that know each other's rating. Returns a chess.pgn.Game."""
    bots = {
        chess.WHITE: Bot(white_elo, seed=seed, opponent_elo=black_elo),
        chess.BLACK: Bot(black_elo, seed=seed + 1000, opponent_elo=white_elo),
    }
    board, pgn = chess.Board(), chess.pgn.Game()
    node = pgn
    while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
        bot = bots[board.turn]
        move = bot.choose(board)
        board.push(move)
        node = node.add_variation(move, comment=mood(bot))
    over = board.outcome(claim_draw=True)
    pgn.headers.update(
        Event="alexandrite band match", White=f"alexandrite {white_elo}", Black=f"alexandrite {black_elo}",
        WhiteElo=str(white_elo), BlackElo=str(black_elo), Round=str(seed + 1),
        Result=over.result() if over else "1/2-1/2",
        Termination=over.termination.name.lower().replace("_", " ") if over else f"stopped at {max_plies} plies",
    )
    return pgn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bands", type=int, nargs="+")
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--out", type=Path, default=Path("matches"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    pairs = list(zip(a.bands, a.bands[1:]))
    jobs = [((high, low) if g % 2 == 0 else (low, high)) + (g,) for low, high in pairs for g in range(a.games)]
    with ProcessPoolExecutor() as pool:  # one game per core
        played = iter(pool.map(game, *zip(*jobs)))
    rows, totals = [], []
    for low, high in pairs:
        score = 0.0
        for g in range(a.games):
            w, b = (high, low) if g % 2 == 0 else (low, high)
            pgn = next(played)
            name = f"{high}-vs-{low}-game{g + 1:02d}.pgn"
            (a.out / name).write_text(str(pgn) + "\n")
            r = pgn.headers["Result"]
            winner = {"1-0": f"{w} (white)", "0-1": f"{b} (black)"}.get(r, "draw")
            score += {"1-0": 1.0, "0-1": 0.0}.get(r, 0.5) if w == high else {"1-0": 0.0, "0-1": 1.0}.get(r, 0.5)
            rows.append(f"| {high} vs {low} | {g + 1} | {w} | {b} | {r} | {winner} | "
                        f"{pgn.end().ply()} | {pgn.headers['Termination']} | [{name}]({name}) |")
            print(rows[-1], flush=True)
        totals.append(f"| {high} vs {low} | {a.games} | {score:g} | {score / a.games:.2f} |")
    (a.out / "results.md").write_text("\n".join([
        "# Band matches", "",
        "| Pairing | Games | Higher band's points | Score |", "|---|---|---|---|", *totals, "",
        "| Pairing | Game | White | Black | Result | Winner | Plies | Ending | PGN |",
        "|---|---|---|---|---|---|---|---|---|", *rows, "",
    ]))


if __name__ == "__main__":
    main()
