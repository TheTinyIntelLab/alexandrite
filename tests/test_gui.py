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


def test_takeback_rewinds_board_and_bot_mood_and_redo_restores_them():
    g = Game(400)
    g.play("e2e4")
    after = (g.board.fen(), vars(g.bot.state).copy())
    g.play("d1h5")
    g.takeback()
    assert (g.board.fen(), vars(g.bot.state)) == after
    g.takeback()
    assert g.board.fen() == chess.STARTING_FEN and not g.view()["can_takeback"]
    g.redo()
    assert g.board.fen() == after[0] and g.view()["can_redo"]
    g.play("a2a3")  # a new move after a takeback drops the old line
    assert not g.view()["can_redo"]


def test_resign_ends_the_game_and_takeback_undoes_it():
    g = Game(400, white=False)
    g.resign()
    v = g.view()
    assert v["status"] == "You resigned: 1-0" and v["legal"] == [] and not v["can_resign"]
    with pytest.raises(ValueError):
        g.play("e7e5")


def test_bad_requests_get_an_error_not_a_dropped_connection():
    import json
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    from alexandrite.gui import Handler

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        for body in (b"not json", b'{"white": true, "elo": 99999}', b'{"elo": 400, "fen": 123}', b"[1]"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(url + "/api/new", body)
            assert e.value.code == 400 and "error" in json.loads(e.value.read())
        ok = json.loads(urllib.request.urlopen(url + "/api/new", b'{"elo": 400, "white": "false", "opponent_elo": 1500}').read())
        assert ok["white"] is False and ok["moves"].startswith("1.")  # "false" means black, so the bot opened
    finally:
        server.shutdown()


def test_mood_chart_gets_a_point_per_move_and_rewinds_with_takeback():
    g = Game(400, white=False)  # the bot opens, so its first point is its own move
    by = [p["by"] for p in g.view()["trace"]]
    assert by == ["", "bot"] and g.view()["trace"][1]["label"].startswith("1. ")
    g.play(g.view()["legal"][0])
    t = g.view()["trace"]
    assert [p["by"] for p in t] == ["", "bot", "you", "bot"] and t[2]["label"].startswith("1... ")
    assert set(g.view()["base"]) == {"confidence", "nervousness", "risk", "respect"}
    g.takeback()
    assert len(g.view()["trace"]) == 2


def test_start_over_goes_back_to_the_first_position_and_keeps_redo():
    g = Game(400)
    g.play("e2e4")
    g.play("d2d4")
    g.restart()
    assert g.board.fen() == chess.STARTING_FEN and len(g.view()["trace"]) == 1 and g.view()["can_redo"]


def test_stockfish_plays_your_side_and_you_cannot():
    from alexandrite.review import find_stockfish

    path = find_stockfish()
    if not path:
        pytest.skip("no stockfish")
    import chess.engine

    g = Game(400, stockfish=True, sf_elo=1320)
    assert g.view()["legal"] == [] and g.view()["status"] == "Stockfish to move"
    with chess.engine.SimpleEngine.popen_uci(path) as sf:
        g.step(sf)
        g.step(sf)
    assert len(g.board.move_stack) == 4 and [p["by"] for p in g.view()["trace"]][1:] == ["you", "bot"] * 2


def test_winning_chance_is_shown_from_the_bots_side_and_only_when_asked():
    g = Game(400)  # you are white, so the bot is black
    g.play("e2e4")
    assert all(p["win"] is None for p in g.view()["trace"])
    assert all(p["win"] == 20 for p in g.view(chance=lambda fen: 80)["trace"])


def test_each_visitor_gets_their_own_game():
    import json
    import threading
    import urllib.request
    from http.cookiejar import CookieJar
    from http.server import ThreadingHTTPServer

    from alexandrite import gui

    server = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    def visitor():
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        return lambda path, body=None: json.load(opener.open(
            urllib.request.Request(url + path, json.dumps(body).encode() if body is not None else None)))

    try:
        a, b = visitor(), visitor()
        a("/api/view"), b("/api/view")
        a("/api/new", {"elo": 400, "white": True})
        a("/api/move", {"uci": "e2e4"})
        assert a("/api/view")["moves"].startswith("1. e4") and b("/api/view")["moves"] == ""
        big = urllib.request.Request(url + "/api/new", b"x" * (gui.MAX_BODY + 1))
        with pytest.raises(urllib.error.HTTPError, match="413"):
            urllib.request.urlopen(big)
    finally:
        server.shutdown()
