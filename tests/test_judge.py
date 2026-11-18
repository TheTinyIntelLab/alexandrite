import pytest

from alexandrite.judge import DEFAULT, Judge, label, win_pct

needs_sf = pytest.mark.skipif(not DEFAULT.exists(), reason="Stockfish not installed in .engines")


def test_win_pct_curve():
    assert win_pct(0) == 50
    assert win_pct(300) > 70 > 30 > win_pct(-300)
    assert win_pct(10_000) > 99


def test_labels():
    assert [label(x) for x in (0, 12, 25, 40)] == ["good", "inaccuracy", "mistake", "blunder"]


@needs_sf
def test_fools_mate_blunder_is_flagged():
    with Judge(depth=8) as j:
        review = j.review(["f2f3", "e7e5", "g2g4", "d8h4"])
    assert review[2]["san"] == "g4" and review[2]["label"] == "blunder"
    assert review[3]["label"] == "good"
