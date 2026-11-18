import chess
import pytest

from alexandrite.gui import Game


def test_human_move_gets_a_bot_reply():
    g = Game(400)
    g.play("e2e4")
    assert len(g.board.move_stack) == 2 and g.board.turn == chess.WHITE


def test_black_side_lets_the_bot_open():
    g = Game(400, white=False)
    assert len(g.board.move_stack) == 1


def test_illegal_move_is_refused_and_selection_shows_targets():
    g = Game(400)
    with pytest.raises(ValueError):
        g.play("e2e5")
    v = g.view("e2")
    assert "e2e4" in v["legal"] and v["status"] == "Your move"
