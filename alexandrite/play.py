"""UCI engine on stdin/stdout, plus a self-play harness.

    python -m alexandrite.play                  # UCI, set strength with: setoption name UCI_Elo value 1200
    python -m alexandrite.play --match 1600 800 10
"""
import random
import sys

import chess

from .bot import Bot


def uci_loop(inp=sys.stdin, out=sys.stdout):
    board, elo, opp, bot = chess.Board(), 1200, None, None
    for line in inp:
        t = line.split()
        if not t:
            continue
        if t[0] == "uci":
            print("id name alexandrite", "id author TheTinyIntelLab",
                  "option name UCI_Elo type spin default 1200 min 100 max 3000",
                  "option name UCI_Opponent type string default none", "uciok", sep="\n", file=out)
        elif t[0] == "isready":
            print("readyok", file=out)
        elif t[0] == "setoption" and "UCI_Elo" in t:
            elo, bot = int(t[-1]), None
        elif t[0] == "setoption" and "UCI_Opponent" in t:
            # standard form: value <title> <elo or none> <computer|human> <name>
            v = t[t.index("value") + 1 :] if "value" in t else []
            opp, bot = (int(v[1]) if len(v) > 1 and v[1].isdigit() else None), None
        elif t[0] == "ucinewgame":
            board, bot = chess.Board(), None
        elif t[0] == "position":
            i = t.index("moves") if "moves" in t else len(t)
            board = chess.Board() if t[1] == "startpos" else chess.Board(" ".join(t[2:i]))
            for m in t[i + 1 :]:
                board.push_uci(m)
        elif t[0] == "go":
            bot = bot or Bot(elo, opponent_elo=opp)  # kept across moves so its state carries through the game
            m = bot.choose(board)
            print("bestmove", m.uci() if m else "0000", file=out)
        elif t[0] == "quit":
            break
        out.flush()


def play(white, black, max_plies=300):
    """white/black are Bot or None (None plays random legal moves). Returns the result string."""
    board = chess.Board()
    while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
        bot = white if board.turn else black
        board.push(bot.choose(board) if bot else random.choice(list(board.legal_moves)))
    return board.result(claim_draw=True) if board.is_game_over(claim_draw=True) else "1/2-1/2"


def match(elo_a, elo_b, games):
    """Score of A (elo_a, or random if 0) against B, colours alternating."""
    mk = lambda e, s: Bot(e, seed=s) if e else None
    score = 0.0
    for g in range(games):
        a, b = mk(elo_a, 2 * g), mk(elo_b, 2 * g + 1)
        r = play(a, b) if g % 2 == 0 else play(b, a)
        s = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[r]
        score += s if g % 2 == 0 else 1 - s
    return score / games


if __name__ == "__main__":
    if "--match" in sys.argv:
        a, b, n = (int(x) for x in sys.argv[sys.argv.index("--match") + 1 :][:3])
        print(f"{a} vs {b}: {match(a, b, n):.2f}")
    else:
        uci_loop()
