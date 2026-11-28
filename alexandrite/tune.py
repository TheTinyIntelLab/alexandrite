"""Tune Alexandrite's Elo bands against real games, with Stockfish as referee.

    uv run python -m alexandrite.tune <jsonl or pgn files...> [--positions N] [--apply]
    uv run python -m alexandrite.tune <files...> --check   # bot against humans on held-out games

One game in ten is held out of tuning, so a tuned profile can be checked on games it never saw.
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import sys
import time
import zlib

import chess
import chess.pgn

from .bot import Bot
from .foresight import PROFILE, Profile
from .judge import Judge, win_pct

FORESIGHT_FILE = Path(__file__).parent / "foresight.py"
TUNING_MD = Path(__file__).resolve().parents[1] / "tuning.md"
TABLE_HEAD = (
    "| Band | Positions | Human Loss | Human Blunder | Bot Before Loss | Bot Before Blunder | Bot After Loss | Bot After Blunder | Chosen Profile (h, br, rec, sc, cand, temp) |\n"
    "| ---: | --------: | ---------: | ------------: | --------------: | -----------------: | -------------: | ----------------: | :------------------------------------------- |\n"
)
TABLE_ROW = (
    "| {0:4d} | {1:9d} | {2:9.1f}% | {3:12.1f}% | {4:14.1f}% | {5:17.1f}% | {6:13.1f}% | {7:16.1f}% "
    "| ({8[0]}, {8[1]}, {8[2]:.2f}, {8[3]:.2f}, {8[4]}, {8[5]:.2f}) |\n"
)


def nearest_band(elo, bands):
    return min(bands, key=lambda b: abs(b - elo))


def held_out(moves):
    return zlib.crc32(" ".join(moves).encode()) % 10 == 0


def classical(tc):
    """More than 60 minutes each for a 60-move game, FIDE's line for standard play. A base over
    150 is read as seconds (Lichess writes 180+2, broadcasts write 90+30 or 5400+30)."""
    nums = [int(n) for n in re.findall(r"\d+", tc or "")[:2]]
    if not nums:
        return False
    base = nums[0] / 60 if nums[0] > 150 else nums[0]
    return base + (nums[1] if len(nums) > 1 else 0) > 60


def read_games(path):
    """Games from a JSONL export, or straight from a PGN file like the ones fetch --fide writes."""
    with path.open(encoding="utf-8", errors="replace") as f:
        if path.suffix != ".pgn":
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
            return
        while (game := chess.pgn.read_game(f)) is not None:
            h = game.headers
            elo = {s: int(h[f"{s.title()}Elo"]) if h.get(f"{s.title()}Elo", "").isdigit() else None
                   for s in ("white", "black")}
            yield {"source": "fide", "time_control": h.get("TimeControl", ""),
                   "white": {"elo": elo["white"]}, "black": {"elo": elo["black"]},
                   "moves_uci": [m.uci() for m in game.mainline_moves()]}


def _win_worker(item):
    """Win% for the side to move in a batch of positions, so grading runs on every core. Stockfish
    is closed after each batch: one left open keeps a thread alive and the worker can never exit."""
    fens, depth = item
    with Judge(depth=depth) as judge:
        return [win_pct(judge.cp(chess.Board(fen))) for fen in fens]


def game_files(paths):
    """Files as given, and every .pgn and .jsonl inside any folder given (PowerShell passes *.pgn
    through unexpanded, so a folder is the portable way to name many files)."""
    out = []
    for p in map(Path, paths):
        out += sorted([*p.glob("*.pgn"), *p.glob("*.jsonl")]) if p.is_dir() else [p]
    return out


def _bot_pick_worker(item):
    fen, band, seed, prof = item
    bot = Bot(band, seed=seed, emotions=False)
    bot.base = Profile(*prof)
    move = bot.choose(chess.Board(fen))
    return move.uci() if move else None


def sample_positions(paths, bands, positions_limit=None, max_per_game=3, min_ply=8, sources=None,
                     held=False, classical_only=False):
    """Sample positions from games, skipping opening moves and games without ratings. held=True
    reads only the held-out games, held=False only the rest."""
    out = {b: [] for b in bands}
    sources = set(sources or ())
    for path in game_files(paths):
        if not path.is_file():
            continue
        for game in read_games(path):
            if sources and game.get("source") not in sources:
                continue
            if classical_only and not classical(game.get("time_control")):
                continue
            if held_out(game.get("moves_uci", [])) != held:
                continue
            ratings = [(game.get(side) or {}).get("elo") for side in ("white", "black")]
            board, valid = chess.Board(), []
            for ply, uci in enumerate(game.get("moves_uci", [])):
                elo = ratings[ply % 2]
                if ply >= min_ply and elo is not None:
                    valid.append((board.fen(), uci, elo))
                try:
                    board.push_uci(uci)
                except Exception:
                    break
            n = min(max_per_game, len(valid))
            step = len(valid) // n if n else 0
            for k in range(n):
                fen, uci, elo = valid[k * step + step // 2]
                out[nearest_band(elo, bands)].append((fen, uci, elo))
    if positions_limit:
        out = {b: v[:positions_limit] for b, v in out.items()}
    return out


def score_moves(judge, positions, moves_uci, cache, pool=None):
    """Mean win% loss and blunder rate (loss >= 30%) for moves on given positions. With a pool,
    the positions not graded yet are graded in parallel first."""
    def win(fen):
        if fen not in cache:
            cache[fen] = win_pct(judge.cp(chess.Board(fen)))
        return cache[fen]

    pairs = []
    for (fen, _, _), uci in zip(positions, moves_uci):
        board = chess.Board(fen)
        try:
            board.push_uci(uci)
        except Exception:  # empty or illegal move in the data counts as no loss
            board = None
        pairs.append((fen, board))
    if pool:
        need = {f for fen, b in pairs for f in (fen, b and not b.is_game_over() and b.fen()) if f and f not in cache}
        need = sorted(need)
        batches = [(need[i:i + 64], judge.depth) for i in range(0, len(need), 64)]
        cache.update(zip(need, (w for batch in pool.map(_win_worker, batches) for w in batch)))

    losses = []
    for fen, board in pairs:
        if board is None:
            losses.append(0.0)
            continue
        after = 100.0 if board.is_checkmate() else 50.0 if board.is_game_over() else 100 - win(board.fen())
        losses.append(max(0.0, win(fen) - after))
    n = len(losses)
    return (sum(losses) / n, sum(l >= 30.0 for l in losses) / n) if n else (0.0, 0.0)


def get_bot_moves(positions, band, prof, pool=None):
    items = [(fen, band, seed, prof) for seed, (fen, _, _) in enumerate(positions)]
    return list(pool.map(_bot_pick_worker, items, chunksize=16)) if pool else [_bot_pick_worker(i) for i in items]


def coordinate_search(pos_list, band, orig_prof, h_loss, h_blund, pool, judge, cache, max_rounds=6, timeout=1800,
                      every=False):
    """Search along coordinates (horizon, safety_check, temperature, and with `every` also breadth,
    recognition and candidates), re-centring while improving."""

    def target(loss, blund):
        return ((loss - h_loss) ** 2 + ((blund - h_blund) * 100) ** 2) ** 0.5

    stats = {}

    def evaluate(prof):
        if prof not in stats:
            moves = get_bot_moves(pos_list, band, prof, pool)
            stats[prof] = score_moves(judge, pos_list, moves, cache, pool=pool)
        return stats[prof]

    # Horizon is the band's character (what it can see coming), so it may move one ply from its
    # starting value but not drift. Left free, band 100 drifted to 5 plies and the monotonic clamp
    # then dragged every band up to 5, making them all look the same.
    h0 = orig_prof[0]
    steps = (
        (0, lambda h: [max(1, h0 - 1, min(h0 + 1, h + d)) for d in (-1, 0, 1)]),
        (3, lambda sc: [round(max(0.10, min(1.00, sc + d)), 2) for d in (-0.15, 0.0, 0.15)]),
        (5, lambda temp: [round(max(0.05, min(2.50, temp * f)), 2) for f in (0.7, 1.0, 1.3)]),
    )
    if every:
        steps += (
            (1, lambda br: [max(2, min(12, br + d)) for d in (-1, 0, 1)]),
            (2, lambda rec: [round(max(0.0, min(1.0, rec + d)), 2) for d in (-0.1, 0.0, 0.1)]),
            (4, lambda cand: [max(6, min(80, round(cand * f))) for f in (0.75, 1.0, 1.25)]),
        )

    curr = list(orig_prof)
    before_stats = evaluate(orig_prof)
    best_dist, best_stats = target(*before_stats), before_stats
    t0 = time.time()

    for _ in range(max_rounds):
        improved = False
        for idx, step in steps:
            if time.time() - t0 > timeout:
                print(f"Band {band} search stopped early after {time.time() - t0:.1f}s")
                break
            best_val = curr[idx]
            for val in set(step(curr[idx])):
                trial = list(curr)
                trial[idx] = val
                loss, blund = evaluate(tuple(trial))
                if target(loss, blund) < best_dist - 0.01:
                    best_dist, best_stats, best_val = target(loss, blund), (loss, blund), val
            if best_val != curr[idx]:
                curr[idx] = best_val
                improved = True
        if not improved:
            break
    return tuple(curr), best_stats, before_stats


def interpolate_bands(profiles, tuned_bands):
    """Interpolate untuned bands sitting between tuned bands by Elo."""
    tuned = sorted(tuned_bands)
    out = dict(profiles)
    for band in sorted(out):
        if len(tuned) < 2 or band in tuned or not tuned[0] < band < tuned[-1]:
            continue
        lo = max(b for b in tuned if b < band)
        hi = min(b for b in tuned if b > band)
        t = (band - lo) / (hi - lo)
        lo_p, hi_p, old = out[lo], out[hi], out[band]
        h = int(round(lo_p[0] + t * (hi_p[0] - lo_p[0])))
        sc = round(lo_p[3] + t * (hi_p[3] - lo_p[3]), 2)
        temp = round(lo_p[5] + t * (hi_p[5] - lo_p[5]), 2)
        out[band] = (h, old[1], old[2], sc, old[4], temp)
    return out


def clamp_monotonic(profiles, tuned_bands):
    """Clamp tuned bands so strength rises with Elo: every setting non-decreasing except
    temperature, which is non-increasing."""
    keys = sorted(profiles)
    out = {k: list(v) for k, v in profiles.items()}
    notes = []
    rules = ((0, "horizon", 1), (1, "breadth", 1), (2, "recognition", 1), (3, "safety_check", 1),
             (4, "candidates", 1), (5, "temperature", -1))
    # Data beats guesses: an untuned band above a tuned one moves up to stay at least as strong,
    # instead of capping the tuned band below what the human games asked for.
    passes = ((1, True), (1, False), (-1, True))
    for direction, from_data in passes:
        indices = range(1, len(keys)) if direction == 1 else range(len(keys) - 2, -1, -1)
        for i in indices:
            band, ref = keys[i], keys[i - direction]
            if (band in tuned_bands) != from_data:
                continue
            for idx, name, order in rules:
                cur, ref_val = out[band][idx], out[ref][idx]
                if (cur - ref_val) * order * direction < 0:
                    rel = ">=" if order * direction > 0 else "<="
                    shown = f"{cur:.2f}" if isinstance(cur, float) else f"{cur}"
                    target = f"{ref_val:.2f}" if isinstance(ref_val, float) else f"{ref_val}"
                    notes.append(f"Clamped {band} {name}: {shown} -> {target} ({rel} band {ref})")
                    out[band][idx] = ref_val
    return {k: tuple(v) for k, v in out.items()}, notes


def rewrite_profile(foresight_path, tuned_dict):
    """Rewrite only the tuned bands in foresight.PROFILE file."""
    path = Path(foresight_path)
    text = path.read_text(encoding="utf-8")
    for band, (h, br, rec, sc, cand, temp) in tuned_dict.items():
        row = f"    {band}: ({h}, {br}, {rec:.2f}, {sc:.2f}, {cand}, {temp:.2f}),"
        text, n = re.subn(rf"^(\s*{band}:\s*)\([^)]+\),", row, text, flags=re.M)
        if n == 0:
            raise ValueError(f"Could not find band {band} in {foresight_path}")
    path.write_text(text, encoding="utf-8")


def format_table(rows):
    return (TABLE_HEAD + "".join(
        TABLE_ROW.format(b, n, hl, hb * 100, bl, bb * 100, al, ab * 100, p)
        for b, n, hl, hb, bl, bb, al, ab, p in rows
    )).rstrip("\n")


def run_tuning(jsonl_files, positions_limit=None, apply=False, depth=10, min_positions=150, max_rounds=6, sources=None,
               timeout=1800, only=None, classical_only=False, every=False, workers=None):
    t0 = time.time()
    bands = sorted(PROFILE)
    sampled = sample_positions(jsonl_files, bands, positions_limit=positions_limit, sources=sources,
                               classical_only=classical_only)
    tune_bands = [b for b in bands if len(sampled[b]) >= min_positions and (not only or b in only)]
    if not tune_bands:
        print(f"No bands reached {min_positions} positions. Counts: { {b: len(sampled[b]) for b in bands} }")
        return []

    cache, profiles, rows = {}, dict(PROFILE), {}
    with Judge(depth=depth) as judge, concurrent.futures.ProcessPoolExecutor(workers) as pool:
        for band in tune_bands:
            positions = sampled[band]
            h_loss, h_blund = score_moves(judge, positions, [p[1] for p in positions], cache, pool=pool)
            prof, after, before = coordinate_search(
                positions, band, PROFILE[band], h_loss, h_blund, pool, judge, cache,
                max_rounds=max_rounds, timeout=timeout, every=every,
            )
            profiles[band] = prof
            rows[band] = [band, len(positions), h_loss, h_blund, *before, *after, prof]

        # Interpolate untuned bands between tuned ones, then keep strength rising with Elo.
        interp = [b for b in bands if b not in tune_bands and min(tune_bands) < b < max(tune_bands)]
        active = set(tune_bands) | set(interp)
        interpolated = interpolate_bands(profiles, tune_bands)
        profiles, notes = clamp_monotonic(interpolated, active)
        for band in interp:
            print(f"Interpolated band {band}: {interpolated[band]}")
        for note in notes:
            print(note)

        # Re-measure bands whose profile the clamp changed.
        for band in tune_bands:
            if profiles[band] != rows[band][8]:
                moves = get_bot_moves(sampled[band], band, profiles[band], pool)
                rows[band][6], rows[band][7] = score_moves(judge, sampled[band], moves, cache, pool=pool)
                rows[band][8] = profiles[band]

    table = format_table([rows[b] for b in tune_bands])
    print("\n" + table + "\n")
    command = "uv run python -m alexandrite.tune " + " ".join(sys.argv[1:])
    TUNING_MD.write_text(f"# Elo Band Tuning\n\n`{command}`\n\n{table}\n", encoding="utf-8")
    if apply:
        changed = {b: p for b, p in profiles.items() if p != PROFILE[b]}  # tuned, interpolated or clamped
        rewrite_profile(FORESIGHT_FILE, changed)
        print(f"Applied profiles for bands {sorted(changed)} to {FORESIGHT_FILE}")
    print(f"Tuning run finished in {time.time() - t0:.1f}s")
    return [rows[b] for b in tune_bands]


def check(files, bands=None, positions_limit=None, depth=10, sources=None, classical_only=False, workers=None):
    """Humans and the bot, with the profiles foresight.py has now, on held-out games only."""
    sampled = sample_positions(files, sorted(PROFILE), positions_limit=positions_limit, sources=sources,
                               held=True, classical_only=classical_only)
    rows, cache = [], {}
    with Judge(depth=depth) as judge, concurrent.futures.ProcessPoolExecutor(workers) as pool:
        for band in bands or sorted(PROFILE):
            pos = sampled[band]
            if pos:
                human = score_moves(judge, pos, [p[1] for p in pos], cache, pool=pool)
                bot = score_moves(judge, pos, get_bot_moves(pos, band, PROFILE[band], pool), cache, pool=pool)
                rows.append((band, len(pos), *human, *bot))
    print("| Band | Held-out positions | Human loss / blunders | Bot loss / blunders |\n| ---: | ---: | ---: | ---: |")
    for band, n, hl, hb, bl, bb in rows:
        print(f"| {band} | {n} | {hl:.1f}% / {hb * 100:.1f}% | {bl:.1f}% / {bb * 100:.1f}% |")
    return rows


def main():
    ap = argparse.ArgumentParser(description="Tune Alexandrite's Elo bands against human game statistics.")
    ap.add_argument("files", nargs="+", help="JSONL or PGN game files, or folders of them")
    ap.add_argument("--source", nargs="+", default=None, help="Filter games by source")
    ap.add_argument("--positions", type=int, default=None, help="Max positions per band")
    ap.add_argument("--depth", type=int, default=10, help="Stockfish evaluation depth")
    ap.add_argument("--min-positions", type=int, default=150, help="Minimum human positions to tune band")
    ap.add_argument("--rounds", type=int, default=6, help="Max coordinate search rounds per band")
    ap.add_argument("--apply", action="store_true", help="Rewrite tuned bands in foresight.PROFILE")
    ap.add_argument("--bands", type=int, nargs="+", default=None, help="Tune only these bands")
    ap.add_argument("--classical", action="store_true", help="Only classical games (over 60 minutes each)")
    ap.add_argument("--timeout", type=int, default=1800, help="Seconds of search per band")
    ap.add_argument("--check", action="store_true", help="Measure the current profiles on held-out games, no tuning")
    ap.add_argument("--every-setting", action="store_true",
                    help="Also search breadth, recognition and candidates (about twice the work)")
    ap.add_argument("--workers", type=int, default=None, help="Worker processes (default: every core)")
    args = ap.parse_args()
    if args.check:
        check(args.files, args.bands, args.positions, args.depth, args.source, args.classical, args.workers)
    else:
        run_tuning(args.files, args.positions, args.apply, args.depth, args.min_positions, args.rounds, args.source,
                   args.timeout, args.bands, args.classical, args.every_setting, args.workers)


if __name__ == "__main__":
    main()
