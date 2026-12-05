"""UCI engine on stdin/stdout, plus a self-play harness.

    python -m alexandrite.play                  # UCI, set strength with: setoption name UCI_Elo value 1200
    python -m alexandrite.play --match 1600 800 10
"""
import random
import sys

import chess

from .bot import Bot


ELO_MIN, ELO_MAX = 100, 3000


def _option(t):
    """setoption name <name, maybe several words> [value <value, maybe several words>] -> (name, value)."""
    i = t.index("value") if "value" in t else len(t)
    return " ".join(t[2:i]), t[i + 1:]


def uci_loop(inp=sys.stdin, out=sys.stdout):
    """Speak UCI to a chess program. Set strength with UCI_Elo (UCI_LimitStrength is accepted, and the bot
    always plays at its rating). The bot keeps its mood across a game, and starts fresh when a position
    doesn't continue the last one."""
    board, elo, opp, bot, held = chess.Board(), 1200, None, None, None

    def say(*lines):
        print(*lines, sep="\n", file=out)
        out.flush()

    for line in inp:
        t = line.split()
        if not t:
            continue
        try:
            if t[0] == "uci":
                say("id name Alexandrite", "id author TheTinyIntelLab",
                    "option name UCI_LimitStrength type check default true",
                    f"option name UCI_Elo type spin default 1200 min {ELO_MIN} max {ELO_MAX}",
                    "option name UCI_Opponent type string default none", "uciok")
            elif t[0] == "isready":
                say("readyok")
            elif t[0] == "setoption" and len(t) > 2:
                name, value = _option(t)
                if name.lower() == "uci_elo" and value:
                    elo, bot = max(ELO_MIN, min(ELO_MAX, int(value[0]))), None
                elif name.lower() == "uci_opponent":
                    # standard form: value <title> <elo or none> <computer|human> <name>
                    opp, bot = (int(value[1]) if len(value) > 1 and value[1].isdigit() else None), None
            elif t[0] == "ucinewgame":
                board, bot = chess.Board(), None
            elif t[0] == "position":
                i = t.index("moves") if "moves" in t else len(t)
                new = chess.Board() if t[1] == "startpos" else chess.Board(" ".join(t[2:i]))
                for m in t[i + 1:]:
                    new.push_uci(m)
                same_game = new.root().fen() == board.root().fen() and new.move_stack[:len(board.move_stack)] == board.move_stack
                board, bot = new, bot if same_game else None
            elif t[0] == "go":
                bot = bot or Bot(elo, opponent_elo=opp)  # kept across moves so its mood carries through the game
                try:
                    m = bot.choose(board)
                except Exception as e:  # never leave a chess program waiting: say what broke and play something legal
                    say(f"info string alexandrite error: {e}")
                    m, bot = next(iter(board.legal_moves), None), None
                best = f"bestmove {m.uci() if m else '0000'}"
                if "infinite" in t or "ponder" in t:
                    held = best  # the protocol says to wait for stop
                else:
                    say(best)
            elif t[0] in ("stop", "ponderhit") and held:
                say(held)
                held = None
            elif t[0] == "quit":
                break
        except (ValueError, IndexError) as e:  # a malformed command: report it and keep going
            say(f"info string alexandrite ignored '{line.strip()}': {e}")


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
