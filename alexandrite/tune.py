"""Tune Alexandrite's Elo bands to match human play statistics from real games.

Usage:
    uv run python -m alexandrite.tune <jsonl files...> [--positions N] [--apply]
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import sys
import time

import chess

from .bot import Bot
from .foresight import PROFILE, Profile
from .judge import Judge, win_pct

FORESIGHT_FILE = Path(__file__).parent / "foresight.py"
TUNING_MD = Path(__file__).resolve().parents[1] / "tuning.md"


def _bot_pick_worker(item):
    fen, band, seed, prof_tuple = item
    bot = Bot(band, seed=seed, emotions=False)
    bot.base = Profile(*prof_tuple)
    m = bot.choose(chess.Board(fen))
    return m.uci() if m else None


def nearest_band(elo, bands):
    return min(bands, key=lambda b: abs(b - elo))


def sample_positions(jsonl_paths, bands, positions_limit=None, max_per_game=3, min_ply=8, sources=None):
    """Sample positions from JSONL games skipping opening moves and null ratings."""
    band_positions = {b: [] for b in bands}
    src_set = set(sources) if sources else None
    for path in jsonl_paths:
        p = Path(path)
        if not p.exists():
            continue
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    game = json.loads(line)
                except Exception:
                    continue
                if src_set and game.get("source") not in src_set:
                    continue
                w_elo = game.get("white", {}).get("elo") if game.get("white") else None
                b_elo = game.get("black", {}).get("elo") if game.get("black") else None
                b = chess.Board()
                valid = []
                for ply, m_str in enumerate(game.get("moves_uci", [])):
                    elo = w_elo if ply % 2 == 0 else b_elo
                    if ply >= min_ply and elo is not None:
                        valid.append((b.fen(), m_str, elo, nearest_band(elo, bands)))
                    try:
                        b.push_uci(m_str)
                    except Exception:
                        break
                if not valid:
                    continue
                n = min(max_per_game, len(valid))
                step = len(valid) // n
                for k in range(n):
                    fen, m_str, elo, band = valid[k * step + step // 2]
                    band_positions[band].append((fen, m_str, elo))

    if positions_limit:
        for b in bands:
            band_positions[b] = band_positions[b][:positions_limit]
    return band_positions


def eval_fen(judge, fen, cache):
    if fen not in cache:
        cache[fen] = win_pct(judge.cp(chess.Board(fen)))
    return cache[fen]


def score_moves(judge, positions, moves_uci, cache):
    """Mean win% loss and blunder rate (loss >= 30%) for moves on given positions."""
    losses = []
    for (fen, _, _), m_uci in zip(positions, moves_uci):
        if not m_uci:
            losses.append(0.0)
            continue
        before = eval_fen(judge, fen, cache)
        b = chess.Board(fen)
        try:
            b.push_uci(m_uci)
        except Exception:
            losses.append(0.0)
            continue
        after = (100.0 if b.is_checkmate() else 50.0) if b.is_game_over() else (100.0 - eval_fen(judge, b.fen(), cache))
        losses.append(max(0.0, before - after))
    n = len(losses)
    return (sum(losses) / n, sum(1 for l in losses if l >= 30.0) / n) if n else (0.0, 0.0)


def get_bot_moves(positions, band, prof_tuple, pool=None):
    items = [(fen, band, seed, prof_tuple) for seed, (fen, _, _) in enumerate(positions)]
    return list(pool.map(_bot_pick_worker, items, chunksize=16)) if pool else [_bot_pick_worker(it) for it in items]


def coordinate_search(pos_list, band, orig_prof, h_loss, h_blund, pool, judge, cache, max_rounds=6, timeout=1800):
    """Search along coordinates (horizon, safety_check, temperature), re-centring while improving."""
    curr = list(orig_prof)
    b_moves = get_bot_moves(pos_list, band, orig_prof, pool)
    b_loss, b_blund = score_moves(judge, pos_list, b_moves, cache)
    best_dist = ((b_loss - h_loss) ** 2 + ((b_blund - h_blund) * 100) ** 2) ** 0.5
    best_stats = (b_loss, b_blund)
    eval_cache = {orig_prof: (b_loss, b_blund, best_dist)}
    t0 = time.time()

    def eval_prof(p):
        t = tuple(p)
        if t not in eval_cache:
            mvs = get_bot_moves(pos_list, band, t, pool)
            loss, blund = score_moves(judge, pos_list, mvs, cache)
            dist = ((loss - h_loss) ** 2 + ((blund - h_blund) * 100) ** 2) ** 0.5
            eval_cache[t] = (loss, blund, dist)
        return eval_cache[t]

    coord_steps = [
        (0, lambda h: [max(1, min(8, h + d)) for d in (-1, 0, 1)]),
        (3, lambda sc: [round(max(0.10, min(1.00, sc + d)), 2) for d in (-0.15, 0.0, 0.15)]),
        (5, lambda temp: [round(max(0.05, min(2.50, temp * f)), 2) for f in (0.7, 1.0, 1.3)]),
    ]

    for _ in range(max_rounds):
        if time.time() - t0 > timeout:
            print(f"Band {band} search stopped early after {time.time() - t0:.1f}s")
            break
        improved = False
        for idx, step_fn in coord_steps:
            if time.time() - t0 > timeout:
                print(f"Band {band} search stopped early after {time.time() - t0:.1f}s")
                break
            best_val = curr[idx]
            for val in set(step_fn(curr[idx])):
                p = list(curr)
                p[idx] = val
                loss, blund, dist = eval_prof(p)
                if dist < best_dist - 0.01:
                    best_dist = dist
                    best_stats = (loss, blund)
                    best_val = val
            if best_val != curr[idx]:
                curr[idx] = best_val
                improved = True
        if not improved:
            break

    return tuple(curr), best_stats, (b_loss, b_blund)


def interpolate_bands(profiles, tuned_bands):
    """Interpolate untuned bands sitting between tuned bands by Elo."""
    tuned = sorted(tuned_bands)
    if len(tuned) < 2:
        return dict(profiles)
    out = dict(profiles)
    min_t, max_t = tuned[0], tuned[-1]
    for b in sorted(profiles.keys()):
        if b in tuned or b < min_t or b > max_t:
            continue
        lo, hi = max(k for k in tuned if k < b), min(k for k in tuned if k > b)
        t = (b - lo) / (hi - lo)
        lo_p, hi_p, curr = out[lo], out[hi], out[b]
        h = int(round(lo_p[0] + t * (hi_p[0] - lo_p[0])))
        sc = round(lo_p[3] + t * (hi_p[3] - lo_p[3]), 2)
        temp = round(lo_p[5] + t * (hi_p[5] - lo_p[5]), 2)
        out[b] = (h, curr[1], curr[2], sc, curr[4], temp)
    return out


def clamp_monotonic(profiles, tuned_bands):
    """Ensure bands get stronger as Elo rises: horizon and safety_check non-decreasing, temperature non-increasing."""
    keys = sorted(profiles.keys())
    clamped = {k: list(v) for k, v in profiles.items()}
    notes = []
    rules = [(0, "horizon", True), (3, "safety_check", True), (5, "temperature", False)]
    for idx_range, offset in ((range(1, len(keys)), -1), (range(len(keys) - 2, -1, -1), 1)):
        for i in idx_range:
            k, ref_k = keys[i], keys[i + offset]
            if k not in tuned_bands:
                continue
            for idx, name, non_dec in rules:
                val, ref_val = clamped[k][idx], clamped[ref_k][idx]
                fwd = offset < 0
                if (val < ref_val) if (non_dec == fwd) else (val > ref_val):
                    rel = (">=" if non_dec else "<=") if fwd else ("<=" if non_dec else ">=")
                    vs = f"{val:.2f}" if isinstance(val, float) else f"{val}"
                    rs = f"{ref_val:.2f}" if isinstance(ref_val, float) else f"{ref_val}"
                    notes.append(f"Clamped {k} {name}: {vs} -> {rs} ({rel} band {ref_k})")
                    clamped[k][idx] = ref_val
    return {k: tuple(v) for k, v in clamped.items()}, notes


def rewrite_profile(foresight_path, tuned_dict):
    """Rewrite only the tuned bands in foresight.PROFILE file."""
    path = Path(foresight_path)
    text = path.read_text(encoding="utf-8")
    for band, (h, br, rec, sc, cand, temp) in tuned_dict.items():
        row_str = f"    {band}: ({h}, {br}, {rec:.2f}, {sc:.2f}, {cand}, {temp:.2f}),"
        text, n = re.subn(rf"^(\s*{band}:\s*)\([^)]+\),", row_str, text, flags=re.M)
        if n == 0:
            raise ValueError(f"Could not find band {band} in {foresight_path}")
    path.write_text(text, encoding="utf-8")


def format_table(rows):
    lines = [
        "| Band | Positions | Human Loss | Human Blunder | Bot Before Loss | Bot Before Blunder | Bot After Loss | Bot After Blunder | Chosen Profile (h, br, rec, sc, cand, temp) |",
        "| ---: | --------: | ---------: | ------------: | --------------: | -----------------: | -------------: | ----------------: | :------------------------------------------- |",
    ]
    for r in rows:
        p = r["prof"]
        prof_str = f"({p[0]}, {p[1]}, {p[2]:.2f}, {p[3]:.2f}, {p[4]}, {p[5]:.2f})"
        lines.append(
            f"| {r['band']:4d} | {r['positions']:9d} | {r['h_loss']:9.1f}% | {r['h_blund']*100:12.1f}% | "
            f"{r['b_before_loss']:14.1f}% | {r['b_before_blund']*100:17.1f}% | "
            f"{r['b_after_loss']:13.1f}% | {r['b_after_blund']*100:16.1f}% | {prof_str} |"
        )
    return "\n".join(lines)


def run_tuning(jsonl_files, positions_limit=None, apply=False, depth=10, min_positions=150, max_rounds=6, sources=None, timeout=1800):
    t0 = time.time()
    all_bands = sorted(PROFILE.keys())
    sampled = sample_positions(jsonl_files, all_bands, positions_limit=positions_limit, sources=sources)

    tune_bands = [b for b in all_bands if len(sampled[b]) >= min_positions]
    if not tune_bands:
        print(f"No bands reached {min_positions} positions. Counts: { {b: len(sampled[b]) for b in all_bands} }")
        return []

    cache = {}
    tuned_profiles = dict(PROFILE)
    results = {}

    with Judge(depth=depth) as judge, concurrent.futures.ProcessPoolExecutor() as pool:
        for band in tune_bands:
            pos_list = sampled[band]
            orig_prof = PROFILE[band]

            # 1. Human stats
            h_moves = [pos[1] for pos in pos_list]
            h_loss, h_blund = score_moves(judge, pos_list, h_moves, cache)

            # 2. Coordinate search around orig_prof
            best_prof, best_stats, before_stats = coordinate_search(
                pos_list, band, orig_prof, h_loss, h_blund, pool, judge, cache, max_rounds=max_rounds, timeout=timeout
            )

            tuned_profiles[band] = best_prof
            results[band] = {
                "band": band,
                "positions": len(pos_list),
                "h_loss": h_loss,
                "h_blund": h_blund,
                "b_before_loss": before_stats[0],
                "b_before_blund": before_stats[1],
                "b_after_loss": best_stats[0],
                "b_after_blund": best_stats[1],
                "prof": best_prof,
                "orig_prof": orig_prof,
            }

        # 3. Linear interpolation for untuned bands between tuned bands
        interp_profiles = interpolate_bands(tuned_profiles, tune_bands)
        interp_bands = [b for b in all_bands if b not in tune_bands and min(tune_bands) < b < max(tune_bands)]
        for b in interp_bands:
            print(f"Interpolated band {b}: {interp_profiles[b]}")

        # 4. Monotonicity check and clamping
        active_bands = set(tune_bands) | set(interp_bands)
        monotone_profiles, clamp_notes = clamp_monotonic(interp_profiles, active_bands)
        for note in clamp_notes:
            print(note)

        # Re-evaluate stats if profile was clamped
        for band in tune_bands:
            final_prof = monotone_profiles[band]
            if final_prof != results[band]["prof"]:
                mvs = get_bot_moves(sampled[band], band, final_prof, pool)
                loss, blund = score_moves(judge, sampled[band], mvs, cache)
                results[band]["prof"] = final_prof
                results[band]["b_after_loss"] = loss
                results[band]["b_after_blund"] = blund

    table_rows = [results[b] for b in tune_bands]
    table_md = format_table(table_rows)

    print("\n" + table_md + "\n")
    TUNING_MD.write_text("# Elo Band Tuning\n\n" + table_md + "\n", encoding="utf-8")

    if apply:
        rewrite_dict = {b: monotone_profiles[b] for b in active_bands}
        rewrite_profile(FORESIGHT_FILE, rewrite_dict)
        print(f"Applied tuned profiles for bands {sorted(active_bands)} to {FORESIGHT_FILE}")

    runtime = time.time() - t0
    print(f"Tuning run finished in {runtime:.1f}s")
    return table_rows


def main():
    ap = argparse.ArgumentParser(description="Tune Alexandrite's Elo bands against human game statistics.")
    ap.add_argument("files", nargs="+", help="JSONL game files")
    ap.add_argument("--source", nargs="+", default=None, help="Filter games by source")
    ap.add_argument("--positions", type=int, default=None, help="Max positions per band")
    ap.add_argument("--depth", type=int, default=10, help="Stockfish evaluation depth")
    ap.add_argument("--min-positions", type=int, default=150, help="Minimum human positions to tune band")
    ap.add_argument("--rounds", type=int, default=6, help="Max coordinate search rounds per band")
    ap.add_argument("--apply", action="store_true", help="Rewrite tuned bands in foresight.PROFILE")
    args = ap.parse_args()

    run_tuning(
        args.files,
        positions_limit=args.positions,
        apply=args.apply,
        depth=args.depth,
        min_positions=args.min_positions,
        max_rounds=args.rounds,
        sources=args.source,
    )


if __name__ == "__main__":
    main()
