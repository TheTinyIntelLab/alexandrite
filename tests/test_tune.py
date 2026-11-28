import json
from pathlib import Path
import pytest

from alexandrite.tune import clamp_monotonic, coordinate_search, interpolate_bands, nearest_band, rewrite_profile, sample_positions


def test_nearest_band():
    bands = [100, 400, 800, 1200, 1600, 2000, 2400, 3000]
    assert nearest_band(100, bands) == 100
    assert nearest_band(240, bands) == 100
    assert nearest_band(260, bands) == 400
    assert nearest_band(524, bands) == 400
    assert nearest_band(750, bands) == 800
    assert nearest_band(1050, bands) == 1200
    assert nearest_band(2800, bands) == 3000


def test_sample_positions(tmp_path):
    p = tmp_path / "games.jsonl"
    moves = [
        "e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8c5",
        "e1g1", "e8g8", "c2c3", "d7d6", "h2h3", "a7a6", "c4b3", "c5a7",
    ]
    # Game 1: 16 moves, ratings 120 and 120 (band 100)
    g1 = {"source": "chesscom", "white": {"elo": 120}, "black": {"elo": 120}, "moves_uci": moves}
    # Game 2: 16 moves, ratings 430 and 430 (band 400)
    g2 = {"source": "pgn", "white": {"elo": 430}, "black": {"elo": 430}, "moves_uci": moves}
    # Game 3: 16 moves, white null, black 800 (band 800)
    g3 = {"source": "lichess", "white": {"elo": None}, "black": {"elo": 800}, "moves_uci": moves}
    # Game 4: 6 moves (opening only) -> 0 positions
    g4 = {"white": {"elo": 800}, "black": {"elo": 800}, "moves_uci": moves[:6]}

    p.write_text("\n".join([json.dumps(g) for g in (g1, g2, g3, g4)]), encoding="utf-8")

    bands = [100, 400, 800]
    sampled = sample_positions([str(p)], bands, positions_limit=10, max_per_game=2, min_ply=8)

    # Opening plies (<8) are skipped, and all bands with games are populated
    assert len(sampled[100]) > 0
    assert len(sampled[400]) > 0
    assert len(sampled[800]) > 0

    # Test position limit slicing
    sampled_limited = sample_positions([str(p)], bands, positions_limit=1, max_per_game=2, min_ply=8)
    assert len(sampled_limited[100]) == 1

    # Test source filtering
    sampled_chesscom = sample_positions([str(p)], bands, sources=["chesscom"])
    assert len(sampled_chesscom[100]) > 0
    assert len(sampled_chesscom[400]) == 0

    sampled_multi = sample_positions([str(p)], bands, sources=["chesscom", "pgn"])
    assert len(sampled_multi[100]) > 0
    assert len(sampled_multi[400]) > 0
    assert len(sampled_multi[800]) == 0


def test_interpolate_bands():
    profiles = {
        100: (1, 3, 0.00, 0.35, 8, 2.00),
        400: (3, 4, 0.10, 0.90, 10, 0.50),
        800: (3, 4, 0.20, 0.88, 14, 0.45),
        1200: (3, 5, 0.40, 0.88, 18, 0.45),
        1600: (4, 5, 0.60, 0.95, 24, 0.30),
        2000: (5, 6, 0.80, 0.98, 30, 0.20),
        2400: (6, 7, 0.95, 1.00, 40, 0.10),
        3000: (8, 8, 1.00, 1.00, 60, 0.05),
    }
    tuned_bands = [100, 400, 800, 2000, 2400, 3000]
    out = interpolate_bands(profiles, tuned_bands)

    # 1200 is 1/3 between 800 and 2000:
    # horizon: round(3 + 1/3*(5-3)) = round(3.67) = 4
    # breadth, recognition, candidates unchanged: 5, 0.40, 18
    # safety_check: round(0.88 + 1/3*(0.98 - 0.88), 2) = 0.91
    # temperature: round(0.45 + 1/3*(0.20 - 0.45), 2) = 0.37
    assert out[1200] == (4, 5, 0.40, 0.91, 18, 0.37)

    # 1600 is 2/3 between 800 and 2000:
    # horizon: round(3 + 2/3*(5-3)) = round(4.33) = 4
    # breadth, recognition, candidates unchanged: 5, 0.60, 24
    # safety_check: round(0.88 + 2/3*(0.98 - 0.88), 2) = 0.95
    # temperature: round(0.45 + 2/3*(0.20 - 0.45), 2) = 0.28
    assert out[1600] == (4, 5, 0.60, 0.95, 24, 0.28)

    # Tuned bands untouched
    assert out[800] == profiles[800]
    assert out[2000] == profiles[2000]

    # Untuned bands outside tuned range stay as they are
    sub = interpolate_bands(profiles, tuned_bands=[400, 800])
    assert sub[100] == profiles[100]
    assert sub[1200] == profiles[1200]


def test_monotonic_clamping():
    profiles = {
        100: (1, 3, 0.00, 0.35, 8, 2.0),
        400: (3, 4, 0.10, 0.90, 10, 0.5),  # violates: h > 800's h, sc > 800's sc, temp < 800's temp
        800: (2, 4, 0.20, 0.75, 14, 0.7),
        1200: (3, 5, 0.40, 0.88, 18, 0.45),
    }
    clamped, notes = clamp_monotonic(profiles, tuned_bands=[400])
    # 400 came from data, so it stays; the untuned 800 moves up to stay at least as strong
    assert clamped[400] == profiles[400]
    assert clamped[800][0] == 3 and clamped[800][3] == 0.90 and clamped[800][5] == 0.5
    assert clamped[1200][3] == 0.90  # and 1200 above it, so strength still rises with Elo
    assert len(notes) > 0
    # Two tuned bands that disagree: the higher one is raised to the lower one
    clamped, _ = clamp_monotonic(profiles, tuned_bands=[400, 800])
    assert clamped[800][3] == 0.90


def test_rewrite_profile(tmp_path):
    mock_foresight = tmp_path / "foresight.py"
    initial_text = (
        "# elo: (horizon plies, breadth, recognition, safety check, candidates examined, temperature)\n"
        "PROFILE = {\n"
        "    100: (1, 3, 0.00, 0.35, 8, 2.0),\n"
        "    400: (1, 4, 0.10, 0.55, 10, 1.2),\n"
        "    800: (2, 4, 0.20, 0.75, 14, 0.7),\n"
        "    1200: (3, 5, 0.40, 0.88, 18, 0.45),\n"
        "}\n"
    )
    mock_foresight.write_text(initial_text, encoding="utf-8")

    rewrite_profile(mock_foresight, {100: (1, 3, 0.00, 0.45, 8, 1.60)})
    content = mock_foresight.read_text(encoding="utf-8")

    assert "    100: (1, 3, 0.00, 0.45, 8, 1.60)," in content
    assert "    400: (1, 4, 0.10, 0.55, 10, 1.2)," in content
    assert "    800: (2, 4, 0.20, 0.75, 14, 0.7)," in content
    assert "    1200: (3, 5, 0.40, 0.88, 18, 0.45)," in content


def test_coordinate_search(monkeypatch):
    def mock_bot_moves(positions, band, prof, pool=None):
        return [f"{prof[0]}_{prof[3]:.2f}_{prof[5]:.2f}"]

    def mock_score_moves(judge, positions, moves_uci, cache, pool=None):
        parts = moves_uci[0].split("_")
        h, sc, temp = float(parts[0]), float(parts[1]), float(parts[2])
        dist = ((h - 3) ** 2 + ((sc - 0.85) * 10) ** 2 + ((temp - 0.59) * 5) ** 2)
        return dist, dist / 100.0

    monkeypatch.setattr("alexandrite.tune.get_bot_moves", mock_bot_moves)
    monkeypatch.setattr("alexandrite.tune.score_moves", mock_score_moves)

    start_prof = (1, 4, 0.10, 0.55, 10, 1.2)
    best_prof, best_stats, before_stats = coordinate_search(
        [("fen", "m", 400)], 400, start_prof, 0.0, 0.0, None, None, {}, max_rounds=6
    )
    assert best_prof[0] == 2  # the best is 3 plies, but horizon may only move one ply from its start
    assert abs(best_prof[3] - 0.85) < 0.01
    assert abs(best_prof[5] - 0.59) < 0.01


def test_classical_reads_both_clock_formats():
    from alexandrite.tune import classical
    for tc in ("90+30", "5400+30", "G90' + 30", "40/7200:3600", "45+30", "100 minutes/40 moves + 40 minutes"):
        assert classical(tc), tc
    for tc in ("3+2", "15+10", "180+2", "600+5", "1800+0", "", "-", None):
        assert not classical(tc), tc


def test_pgn_games_split_into_tuning_and_held_out(tmp_path):
    from alexandrite.tune import held_out, read_games
    game = ('[Event "x"]\n[WhiteElo "1650"]\n[BlackElo "?"]\n[TimeControl "{tc}"]\n\n'
            "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. {last} 1-0\n\n")
    lasts = ["c3", "h3", "a4", "d4", "d3", "a3", "Nc3", "Kh1", "Qe2", "g3", "Bd5", "Re2", "Rf1", "h4", "b3", "Na3", "Ng5"]
    p = tmp_path / "games.pgn"
    p.write_text("".join(game.format(tc="90+30", last=m) for m in lasts) + game.format(tc="3+2", last="c3"),
                 encoding="utf-8")
    games = list(read_games(p))
    assert games[0]["white"]["elo"] == 1650 and games[0]["black"]["elo"] is None
    assert games[0]["source"] == "fide" and games[0]["moves_uci"][:2] == ["e2e4", "e7e5"]
    held = sum(held_out(g["moves_uci"]) for g in games[:-1])
    assert 0 < held < len(lasts)
    # 3 positions per game; the 3+2 game is blitz and skipped
    assert len(sample_positions([p], [1600], classical_only=True)[1600]) == 3 * (len(lasts) - held)
    assert len(sample_positions([p], [1600], classical_only=True, held=True)[1600]) == 3 * held
    assert not sample_positions([p], [1600], sources=["chesscom"])[1600]
    assert len(sample_positions([tmp_path], [1600], classical_only=True)[1600]) == 3 * (len(lasts) - held)


def test_every_setting_also_searches_breadth_recognition_and_candidates(monkeypatch):
    monkeypatch.setattr("alexandrite.tune.get_bot_moves", lambda positions, band, prof, pool=None: [prof])

    def score(judge, positions, moves, cache, pool=None):
        h, br, rec, sc, cand, temp = moves[0]
        return abs(br - 7) + abs(rec - 0.9) * 10 + abs(cand - 40) / 5, 0.0

    monkeypatch.setattr("alexandrite.tune.score_moves", score)
    start = (5, 6, 0.80, 1.00, 30, 0.20)
    fixed, _, _ = coordinate_search([("fen", "m", 2000)], 2000, start, 0.0, 0.0, None, None, {})
    assert fixed[1:3] == start[1:3] and fixed[4] == start[4]
    best, _, _ = coordinate_search([("fen", "m", 2000)], 2000, start, 0.0, 0.0, None, None, {}, every=True)
    assert best[1] == 7 and best[2] == 0.9 and best[4] > 30
