"""Anchor the bot's bands to real strength by playing limited Stockfish.

    python -m alexandrite.calibrate 100 400 800 1200 1600 2000 2400 3000 --games 10 --parallel 10

Each band plays Stockfish limited to the band's own Elo, `--parallel` games at a time, colours
alternating. Stockfish's UCI_Elo is on the CCRL scale and only goes from 1320 to 3190, so bands
below 1320 play it at 1320 and their estimate is a rough bound only. Every game is saved as a PGN
and results.md lists the scores.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import math
import os
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .bot import Bot
from .judge import DEFAULT

SF_MIN, SF_MAX = 1320, 3190


def elo_from_score(score, anchor):
    """Elo difference from a match score, clamped so 0% and 100% stay finite."""
    s = min(0.98, max(0.02, score))
    return anchor + 400 * math.log10(s / (1 - s))


def game(bot_elo, sf_elo, seed, move_time=0.1, max_plies=300, path=None):
    """One game against Stockfish limited to `sf_elo`. The bot is white on even seeds."""
    bot, board, bot_white = Bot(bot_elo, seed=seed, opponent_elo=sf_elo), chess.Board(), seed % 2 == 0
    pgn = chess.pgn.Game()
    node = pgn
    with chess.engine.SimpleEngine.popen_uci(str(path or os.environ.get("STOCKFISH") or DEFAULT)) as sf:
        sf.configure({"UCI_LimitStrength": True, "UCI_Elo": sf_elo})
        while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
            if board.turn == bot_white:
                move = bot.choose(board)
            else:
                move = sf.play(board, chess.engine.Limit(time=move_time)).move
            board.push(move)
            node = node.add_variation(move)
    over = board.outcome(claim_draw=True)
    players = [f"alexandrite {bot_elo}", f"stockfish {sf_elo}"]
    white, black = players if bot_white else players[::-1]
    pgn.headers.update(
        Event="alexandrite vs stockfish", White=white, Black=black, Round=str(seed + 1),
        Result=over.result() if over else "1/2-1/2",
        Termination=over.termination.name.lower().replace("_", " ") if over else f"stopped at {max_plies} plies",
    )
    return pgn


def bot_points(pgn):
    bot_white = pgn.headers["White"].startswith("alexandrite")
    return {"1-0": 1.0, "0-1": 0.0}.get(pgn.headers["Result"], 0.5) if bot_white else \
        {"1-0": 0.0, "0-1": 1.0}.get(pgn.headers["Result"], 0.5)


def main():
    ap = argparse.ArgumentParser(description="Play each band against Stockfish limited to the band's Elo.")
    ap.add_argument("bands", type=int, nargs="+")
    ap.add_argument("--sf", type=int, default=None, help=f"Stockfish Elo for every band (default: the band's, {SF_MIN} to {SF_MAX})")
    ap.add_argument("--games", type=int, default=10, help="games per band")
    ap.add_argument("--parallel", type=int, default=10, help="games played at the same time")
    ap.add_argument("--move-time", type=float, default=0.1, help="Stockfish seconds per move")
    ap.add_argument("--out", type=Path, default=Path("matches/stockfish"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    totals, rows = [], []
    with ProcessPoolExecutor(a.parallel) as pool:
        for band in a.bands:
            sf = a.sf or min(SF_MAX, max(SF_MIN, band))
            n = a.games
            pgns = list(pool.map(game, [band] * n, [sf] * n, range(n), [a.move_time] * n))
            points = [bot_points(p) for p in pgns]
            for g, (pgn, pts) in enumerate(zip(pgns, points)):
                name = f"{band}-vs-sf{sf}-game{g + 1:02d}.pgn"
                (a.out / name).write_text(str(pgn) + "\n")
                rows.append(f"| {band} | {sf} | {g + 1} | {pgn.headers['White']} | {pgn.headers['Black']} | "
                            f"{pgn.headers['Result']} | {pts:g} | {pgn.end().ply()} | {pgn.headers['Termination']} | "
                            f"[{name}]({name}) |")
            score = sum(points) / n
            wins, draws = points.count(1.0), points.count(0.5)
            totals.append(f"| {band} | {sf} | {wins} / {draws} / {n - wins - draws} | {sum(points):g} / {n} | "
                          f"{score:.2f} | {elo_from_score(score, sf):.0f} |")
            print(totals[-1], flush=True)
    (a.out / "results.md").write_text("\n".join([
        "# Bands against Stockfish", "",
        f"Stockfish {SF_MIN} to {SF_MAX} with UCI_LimitStrength, {a.move_time} s per move. Bands below {SF_MIN} "
        f"play it at {SF_MIN}, so their estimate is a rough bound. {a.games} games per band, colours alternating. "
        "The estimate assumes the usual Elo curve and is clamped at 2% and 98%, so a sweep reads as about "
        "676 points from Stockfish's rating; with so few games, treat it as a rough guide.", "",
        "| Band | Stockfish Elo | Bot wins / draws / losses | Bot points | Score | Estimate |",
        "|---:|---:|---|---:|---:|---:|", *totals, "",
        "| Band | Stockfish Elo | Game | White | Black | Result | Bot points | Plies | Ending | PGN |",
        "|---:|---:|---:|---|---|---|---:|---:|---|---|", *rows, "",
    ]))


if __name__ == "__main__":
    main()
