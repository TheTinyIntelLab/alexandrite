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


def play_from(fen, uci, white=True):
    g = Game(400, white, fen)
    g.play(uci)
    return g


def test_promotion_choice_is_honoured_and_defaults_to_queen():
    fen = "8/4P2k/8/8/8/8/8/K7 w - - 0 1"
    g = Game(400, True, fen)
    assert "e7e8q" in g.view("e7")["legal"] and "e7e8n" in g.view("e7")["legal"]
    assert play_from(fen, "e7e8n").board.piece_at(chess.E8).piece_type == chess.KNIGHT
    assert play_from(fen, "e7e8").board.piece_at(chess.E8).piece_type == chess.QUEEN


def test_castling_and_en_passant_are_legal():
    assert play_from("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1").board.piece_at(chess.F1).piece_type == chess.ROOK
    g = play_from("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6")
    assert g.board.piece_at(chess.D5) is None  # the d5 pawn was taken en passant


def test_game_over_stops_the_human_and_reports_it():
    g = Game(400, True, "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    g.play("a1a8")
    v = g.view()
    assert v["legal"] == [] and v["status"] == "Game over: 1-0"
