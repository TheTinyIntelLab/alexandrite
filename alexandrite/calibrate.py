"""Anchor the bot's bands to real strength by playing limited Stockfish.

    python -m alexandrite.calibrate 400 800 1200 1600      # bot bands, vs Stockfish at 1320
    python -m alexandrite.calibrate 1600 --sf 1600 --games 20

Stockfish's UCI_Elo is on the CCRL scale and bottoms out at 1320, so bands below that
read as a rough lower bound only.
"""
import argparse
import math

import chess
import chess.engine

from .bot import Bot
from .judge import DEFAULT


def elo_from_score(score, anchor):
    """Elo difference from a match score, clamped so 0% and 100% stay finite."""
    s = min(0.98, max(0.02, score))
    return anchor + 400 * math.log10(s / (1 - s))


def vs_stockfish(bot_elo, sf_elo, games, move_time=0.02, max_plies=300, path=None):
    """Bot's score against Stockfish limited to `sf_elo`, colours alternating."""
    sf = chess.engine.SimpleEngine.popen_uci(str(path or DEFAULT))
    sf.configure({"UCI_LimitStrength": True, "UCI_Elo": sf_elo})
    score = 0.0
    try:
        for g in range(games):
            bot, board, bot_white = Bot(bot_elo, seed=g), chess.Board(), g % 2 == 0
            while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
                if board.turn == bot_white:
                    board.push(bot.choose(board))
                else:
                    board.push(sf.play(board, chess.engine.Limit(time=move_time)).move)
            r = board.result(claim_draw=True) if board.is_game_over(claim_draw=True) else "1/2-1/2"
            s = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[r]
            score += s if bot_white else 1 - s
    finally:
        sf.quit()
    return score / games


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("bands", type=int, nargs="+")
    ap.add_argument("--sf", type=int, default=1320)
    ap.add_argument("--games", type=int, default=10)
    a = ap.parse_args()
    for band in a.bands:
        s = vs_stockfish(band, a.sf, a.games)
        print(f"band {band}: score {s:.2f} vs SF {a.sf} -> about {elo_from_score(s, a.sf):.0f}", flush=True)
