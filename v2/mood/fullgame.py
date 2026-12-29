"""One full game, Alexandrite vs limited Stockfish, with every mood change checked.

From the repo: uv run python v2/mood/fullgame.py BAND SF_ELO SEED OUTDIR
Records, for every ply: Stockfish's view (full strength, depth 14), the bot's own view (its own
search, what the mood reacts to), the mood, and for the bot's moves the settings the mood bent.
Flags every mood change the bot's own view doesn't explain, prints a summary, and writes the game
as a PGN (mood in the comments, for alexandrite-review), game.json and chart.html.
"""
import inspect
import json
import math
import os
import statistics as st
import sys
from pathlib import Path
from types import SimpleNamespace

import chess
import chess.engine
import chess.pgn

sys.path.insert(0, ".")
from alexandrite import engine
from alexandrite.bot import WEIGHTS, Bot
from alexandrite.features import NAMES
from alexandrite.judge import DEFAULT
from alexandrite.review import win_pct
from alexandrite.state import bend

KEYS = ("confidence", "nervousness", "risk", "respect", "tilt")
SF = os.environ.get("STOCKFISH") or str(DEFAULT)
DEEPER = "ahead" in inspect.signature(Bot.look).parameters


class Traced(Bot):
    """Bot.trace only holds the four moods, so add tilt here (0 on code that has none)."""

    def _mark(self, ply):
        super()._mark(ply)
        self.trace[-1][1]["tilt"] = getattr(self.state, "tilt", 0.0)


def expected(bot, b):
    """What the bot stored as `after` right after its move: the opponent is to move in b."""
    return -(bot.look(b, 1) if DEEPER else bot.look(b))


def play(band, sf_elo, seed):
    bot, board, bot_white = Traced(band, seed=seed, opponent_elo=sf_elo), chess.Board(), seed % 2 == 0
    with chess.engine.SimpleEngine.popen_uci(SF) as sf:
        sf.configure({"UCI_LimitStrength": True, "UCI_Elo": sf_elo})
        while not board.is_game_over(claim_draw=True) and board.ply() < 200:
            move = bot.choose(board) if board.turn == bot_white else sf.play(board, chess.engine.Limit(time=0.1)).move
            board.push(move)
    return bot, board, bot_white


def grade(bot, board, bot_white, band):
    mood = dict(bot.trace)  # ply -> mood after that ply
    rows, b = [], chess.Board()
    with chess.engine.SimpleEngine.popen_uci(SF) as sf:
        def views(b):
            if b.is_game_over(claim_draw=True):
                o = b.outcome(claim_draw=True)
                v = 0.0 if o.winner is None else (15.0 if o.winner == bot_white else -15.0)
                return (50.0 if o.winner is None else 100.0 * (o.winner == bot_white)), v, v, v
            info = sf.analyse(b, chess.engine.Limit(depth=14))["score"].pov(bot_white)
            cp = info.score(mate_score=10000)
            own = engine.position(b, bot.judge_plies)
            own = own if b.turn == bot_white else -own
            exp = expected(bot, b) if b.turn != bot_white else own
            return win_pct(cp), own, exp, max(-15.0, min(15.0, cp / 100))
        sf_w, own, exp, pawns = views(b)
        rows.append({"ply": 0, "san": "start", "by": "", "sf": sf_w, "sfp": pawns, "own": own, "expect": exp, **mood[0]})
        for i, m in enumerate(board.move_stack):
            by = "bot" if b.turn == bot_white else "sf"
            bent = None
            if by == "bot":  # the settings the mood bent for this move
                s = SimpleNamespace(**{k: mood.get(i, rows[-1])[k] for k in KEYS})
                prof, w = bend(bot.base, [WEIGHTS[n] for n in NAMES], s, band, NAMES)
                bent = {"horizon": prof.horizon, "candidates": prof.candidates,
                        "safety": round(prof.safety_check, 2), "temperature": round(prof.temperature, 3)}
            san = b.san(m)
            b.push(m)
            sf_w, own, exp, pawns = views(b)
            after = mood.get(i + 1, {k: rows[-1][k] for k in KEYS})
            rows.append({"ply": i + 1, "san": san, "by": by, "sf": sf_w, "sfp": pawns, "own": own, "expect": exp,
                         "bent": bent, **{k: after[k] for k in KEYS}})
    for prev, r in zip(rows, rows[1:]):
        d = {k: r[k] - prev[k] for k in KEYS}
        flags = []
        if r["by"] == "sf":
            swing = r["own"] - prev["expect"]  # what the mood reacts to, before its noise
            r["swing"] = swing
            if abs(swing) >= 1 and d["confidence"] * swing < 0 and abs(d["confidence"]) > 0.05:
                flags.append("BUG? confidence moved against the bot's own view")
            if abs(swing) < 0.3 and abs(d["confidence"]) > 0.15:
                flags.append("jumpy: big confidence change on a move the bot saw as quiet")
        else:
            loss = prev["sfp"] - r["sfp"]  # pawns, so a lost position doesn't hide a blunder
            regret = d["nervousness"] > 0.005
            if loss >= 2 and not regret and abs(prev["sfp"]) < 14:
                flags.append(f"unnoticed blunder ({loss:.1f} pawns)")
            if loss < 0.3 and regret:
                flags.append("false alarm: regret on a fine move")
        if r["confidence"] < -0.3 and r["sf"] > 40:
            flags.append("gloomy in a fine position")
        if r["confidence"] > 0.3 and r["sf"] < 30:
            flags.append("cocky in a bad position")
        r["flags"] = flags
    return rows


def summary(rows):
    sfm = [r for r in rows[1:] if r["by"] == "sf" and abs(r["own"]) < 14 and abs(r.get("swing", 0)) < 14]
    sw = [r["swing"] for r in sfm]
    resp = [r["respect"] for r in rows]
    conf_lost = [r["confidence"] for r in rows if r["sf"] < 15]
    print(f"  swing the mood reacts to on Stockfish's moves: median {st.median(sw):+.2f} pawns, "
          f"{sum(s > 0.1 for s in sw)} up / {sum(s < -0.1 for s in sw)} down / {sum(abs(s) <= 0.1 for s in sw)} flat")
    print(f"  respect: start {resp[0]:.2f}, lowest {min(resp):.2f}, after move 6 {resp[min(12, len(resp) - 1)]:.2f}, end {resp[-1]:.2f}")
    if conf_lost:
        print(f"  confidence when Stockfish says lost (<15%): mean {st.mean(conf_lost):+.2f} over {len(conf_lost)} plies")
    big = [abs(b["confidence"] - a["confidence"]) for a, b in zip(rows, rows[1:])]
    print(f"  biggest one-ply confidence jump {max(big):.2f}; jumps over 0.5: {sum(x > 0.5 for x in big)}")
    flags = [f for r in rows for f in r.get("flags", [])]
    for kind in sorted({f.split(" (")[0].split(":")[0] for f in flags}):
        print(f"  flag '{kind}': {sum(f.startswith(kind) for f in flags)}")


def chart(rows, title, path):
    K = 0.00368208
    W, L, R, H, GAP = 1000, 60, 20, 150, 54
    n = max(1, len(rows) - 1)
    x = lambda p: L + p * (W - L - R) / n
    panels = [
        ("How good the position is for the bot, in pawns (clipped at ±6)", -6, 6,
         [("Stockfish", "#5fa8e8", "", lambda r: max(-6, min(6, r["sfp"]))),
          ("bot's own view (what the mood reacts to)", "#e8a33d", "6 4", lambda r: max(-6, min(6, r["own"])))]),
        ("Confidence", -1, 1, [("confidence", "#5fa8e8", "", lambda r: r["confidence"])]),
        ("Respect for the opponent", 0, 1, [("respect", "#5fa8e8", "", lambda r: r["respect"])]),
        ("Nervousness", 0, 1, [("nervousness", "#5fa8e8", "", lambda r: r["nervousness"])]),
        ("Risk", 0, 1, [("risk", "#5fa8e8", "", lambda r: r["risk"])]),
    ]
    svg, top = [], 30
    for name, lo, hi, series in panels:
        y = lambda v: top + (hi - v) / (hi - lo) * H
        svg.append(f'<text x="{L}" y="{top - 10}" class="t">{name}</text><rect x="{L}" y="{top}" width="{W - L - R}" height="{H}" class="frame"/>')
        for v in (lo, (lo + hi) / 2, hi):
            svg.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                       f'<text x="{L - 8}" y="{y(v) + 4:.1f}" class="ax" text-anchor="end">{v:g}</text>')
        for p in range(0, n + 1, 10):
            svg.append(f'<text x="{x(p):.1f}" y="{top + H + 16}" class="ax" text-anchor="middle">move {(p + 1) // 2 if p else 1}</text>')
        for i, (label, col, dash, f) in enumerate(series):
            d = "".join(("M" if j == 0 else "L") + f"{x(r['ply']):.1f},{y(f(r)):.1f}" for j, r in enumerate(rows))
            svg.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2" stroke-dasharray="{dash}" stroke-linejoin="round"/>')
            if len(series) > 1:
                svg.append(f'<line x1="{L + 10 + i * 330}" x2="{L + 40 + i * 330}" y1="{top + 14}" y2="{top + 14}" stroke="{col}" '
                           f'stroke-width="2" stroke-dasharray="{dash}"/><text x="{L + 46 + i * 330}" y="{top + 18}" class="lg">{label}</text>')
        top += H + GAP
    Path(path).write_text(
        '<!doctype html><meta charset=utf-8><style>body{margin:0;background:#1e1e24;font:14px system-ui;color:#eee}'
        '.t{fill:#eee;font-size:15px;font-weight:600}.ax{fill:#aaa;font-size:12px}.lg{fill:#ddd;font-size:13px}'
        '.frame{fill:#2a2a32}.grid{stroke:#444;stroke-width:1}</style>'
        f'<div style="padding:16px 16px 0"><b style="font-size:18px">{title}</b></div>'
        f'<svg width="{W}" height="{top}" viewBox="0 0 {W} {top}">{"".join(svg)}</svg>')


def main():
    band, sf_elo, seed, out = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
    out.mkdir(parents=True, exist_ok=True)
    bot, board, bot_white = play(band, sf_elo, seed)
    rows = grade(bot, board, bot_white, band)
    over = board.outcome(claim_draw=True)
    me, them = f"alexandrite {band}", f"stockfish {sf_elo}"
    game = chess.pgn.Game()
    game.headers.update(Event="vector test", White=me if bot_white else them, Black=them if bot_white else me,
                        Result=over.result() if over else "*")
    node = game
    for r, m in zip(rows[1:], board.move_stack):
        c = (f"conf {r['confidence']:+.2f} nerv {r['nervousness']:.2f} risk {r['risk']:.2f} resp {r['respect']:.2f}"
             if r["by"] == "bot" else "")
        node = node.add_variation(m, comment=c)
    stem = f"{band}-vs-sf{sf_elo}-seed{seed}"
    (out / f"{stem}.pgn").write_text(str(game) + "\n")
    json.dump({"band": band, "sf_elo": sf_elo, "bot_white": bot_white, "result": game.headers["Result"],
               "base": bot.state.base, "rows": rows}, open(out / f"{stem}.json", "w"))
    end = over.termination.name.lower().replace("_", " ") if over else "move cap"
    title = f"Alexandrite {band} ({'White' if bot_white else 'Black'}) vs Stockfish {sf_elo}: {game.headers['Result']}, {end} after {len(board.move_stack)} plies"
    chart(rows, title, out / f"{stem}.html")
    print(title)
    summary(rows)


if __name__ == "__main__":
    main()
