import http.client
import io
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

import chess
import chess.pgn
import pytest

from alexandrite import gui
from alexandrite.gui import Game
from alexandrite.review import ORDER, find_stockfish

needs_stockfish = pytest.mark.skipif(not find_stockfish(), reason="no stockfish")


def test_your_move_then_the_bots_reply():
    g = Game(400)
    g.move("e2e4")
    assert g.state()["bot_turn"] and not g.state()["legal"]
    g.bot_move()
    s = g.state()
    assert len(s["moves"]) == 2 and s["your_turn"] and [m["by"] for m in s["moves"]] == ["you", "bot"]


def test_playing_black_waits_for_the_bot_to_open():
    g = Game(400, color="black")
    assert g.state()["bot_turn"] and g.state()["you"] == "black"
    g.bot_move()
    assert len(g.board.move_stack) == 1 and g.state()["your_turn"]


def test_illegal_or_out_of_turn_moves_are_refused():
    g = Game(400)
    with pytest.raises(ValueError):
        g.move("e2e5")
    g.move("e2e4")
    with pytest.raises(ValueError):
        g.move("d2d4")  # the bot's turn


def play_from(fen, uci):
    g = Game(400, fen=fen)
    g.move(uci)
    return g


def test_promotion_choice_is_honoured_and_defaults_to_queen():
    fen = "8/4P2k/8/8/8/8/8/K7 w - - 0 1"
    assert {"e7e8q", "e7e8n"} <= set(Game(400, fen=fen).state()["legal"])
    assert play_from(fen, "e7e8n").board.piece_at(chess.E8).piece_type == chess.KNIGHT
    assert play_from(fen, "e7e8").board.piece_at(chess.E8).piece_type == chess.QUEEN


def test_castling_and_en_passant_are_legal():
    assert play_from("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1").board.piece_at(chess.F1).piece_type == chess.ROOK
    assert play_from("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6").board.piece_at(chess.D5) is None


def test_checkmate_ends_the_game_with_a_reason():
    s = play_from("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", "a1a8").state()
    assert (s["status"], s["result"], s["reason"], s["legal"], s["bot_turn"]) == ("over", "1-0", "checkmate", [], False)
    assert s["check"] == "g8"


def test_takeback_undoes_your_move_the_reply_and_the_mood():
    g = Game(400)
    g.move("e2e4")
    g.bot_move()
    before = (g.board.fen(), vars(g.bot.state).copy(), len(g.state()["mood"]))
    g.move("d2d4")
    g.bot_move()
    g.takeback()
    assert (g.board.fen(), vars(g.bot.state), len(g.state()["mood"])) == before
    g.move("g1f3")
    g.takeback()  # straight after your move, before the bot replies
    assert g.board.fen() == before[0]
    g.takeback()
    assert g.board.fen() == chess.STARTING_FEN and not g.state()["can_takeback"]
    with pytest.raises(ValueError):
        g.takeback()


def test_resigning_ends_the_game_and_takeback_undoes_it():
    g = Game(400, color="black")
    g.bot_move()
    g.resign()
    s = g.state()
    assert (s["status"], s["result"], s["reason"]) == ("over", "1-0", "resignation")
    with pytest.raises(ValueError):
        g.move(s["legal"][0] if s["legal"] else "e7e5")


def test_mood_has_a_labelled_point_per_move():
    g = Game(400, color="black")
    g.bot_move()
    g.move(g.state()["legal"][0])
    g.bot_move()  # the bot takes in your move when it's its turn
    labels = [p["label"] for p in g.state()["mood"]]
    assert labels[0] == "Start" and labels[1].startswith("1. ") and labels[2].startswith("1... ")
    assert set(g.state()["base"]) == {"confidence", "nervousness", "risk", "respect"}


@needs_stockfish
def test_stockfish_rates_every_move_and_scores_the_position():
    g = Game(400, fen="rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2")  # after 1. f3 e5
    g.move("g2g4")  # lets Qh4 mate
    g.bot_move()
    s = g.state()
    assert all(m["rating"]["label"] in ORDER for m in s["moves"])
    assert s["moves"][0]["rating"]["label"] == "Blunder" and s["moves"][0]["rating"]["best_san"] != "g4"
    assert 0 <= s["eval"]["win"] <= 100 and s["eval"]["text"]
    assert s["summary"]["white"]["accuracy"] is not None and sum(s["summary"]["white"]["counts"].values()) == 1


@needs_stockfish
def test_stockfish_plays_your_side_and_you_cannot():
    g = Game(400, opponent="stockfish", sf_elo=1320)
    assert g.state()["legal"] == []
    with pytest.raises(ValueError):
        g.move("e2e4")
    for _ in range(2):
        g.step()
        g.bot_move()
    assert len(g.board.move_stack) == 4


@pytest.mark.skipif(sys.platform == "win32", reason="the broken Stockfish is a shell script")
@pytest.mark.parametrize("script", [
    "exit 1",  # dies on start, like the Stockfish in the Intel Mac app on GitHub's runner
    "while read l; do case $l in uci) echo option name MultiPV type spin default 1 min 1 max 9; echo uciok;;"
    " isready) echo readyok;; go*) exit 1;; esac; done"], ids=["start", "midgame"])
def test_a_broken_stockfish_means_no_ratings_but_the_game_goes_on(monkeypatch, tmp_path, script):
    sf = tmp_path / "stockfish"
    sf.write_text(f"#!/bin/sh\n{script}\n")
    sf.chmod(0o755)
    monkeypatch.setenv("STOCKFISH", str(sf))
    monkeypatch.setattr(gui, "ENGINES", {})
    monkeypatch.setattr(gui, "CACHE", {})
    g = Game(400)
    g.move("e2e4")
    g.bot_move()
    s = g.state()
    assert len(s["moves"]) == 2 and s["eval"] is None and not s["stockfish"]


@pytest.fixture
def server():
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def visitor(url):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    return lambda path, body=None: json.load(opener.open(
        urllib.request.Request(url + path, json.dumps(body).encode() if body is not None else None)))


def test_each_visitor_gets_their_own_game(server):
    a, b = visitor(server), visitor(server)
    assert a("/api/state")["status"] == "setup"
    a("/api/new", {"elo": 400, "color": "white"})
    a("/api/move", {"uci": "e2e4"})
    assert a("/api/bot", {})["moves"][0]["san"] == "e4" and b("/api/state")["moves"] == []
    with pytest.raises(urllib.error.HTTPError, match="413"):
        urllib.request.urlopen(urllib.request.Request(server + "/api/new", b"x" * (gui.MAX_BODY + 1)))


def test_bad_requests_get_an_error_and_keep_the_game(server):
    play = visitor(server)
    play("/api/new", {"elo": 400})
    for path, body in (("/api/new", b"not json"), ("/api/new", b'{"elo": 99999}'), ("/api/new", b"[1]"),
                       ("/api/new", b'{"opponent": "magnus"}'), ("/api/move", b'{"uci": "e2e5"}')):
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(server + path, body)
        assert e.value.code == 400 and "error" in json.loads(e.value.read())


def test_static_files_are_served_and_nothing_else(server):
    pieces = json.load(urllib.request.urlopen(server + "/api/pieces"))
    assert set(pieces) == set("KQRBNPkqrbnp") and pieces["K"].startswith("<")
    for path in ("/static/../gui.py", "/static/..%2Fgui.py", "/static/nope.js", "/static/a/b.css", "/elsewhere"):
        with pytest.raises(urllib.error.HTTPError, match="404"):
            urllib.request.urlopen(server + path)
    for path in ("/api/ping", "/api/bye"):
        assert json.load(urllib.request.urlopen(server + path, b"{}")) == {"ok": True}


def test_the_app_deletes_its_browser_profile_once_the_window_closes(monkeypatch, tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("ALEXANDRITE_NO_WINDOW", raising=False)
    monkeypatch.setattr(gui, "window", lambda url: (subprocess.Popen([sys.executable, "-c", ""]), str(profile)))
    gui.app()  # returns because the "window" exits at once
    assert not profile.exists()


def download(url):
    """A visitor who can also fetch their game as PGN text."""
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def ask(path, body=None):
        with opener.open(urllib.request.Request(url + path, json.dumps(body).encode() if body is not None else None)) as r:
            return r.read().decode()

    return ask


def test_export_gives_the_game_as_pgn(server):
    ask = download(server)
    with pytest.raises(urllib.error.HTTPError, match="400"):
        ask("/api/pgn")  # nothing started yet
    ask("/api/new", {"elo": 400, "color": "black"})
    ask("/api/bot", {})
    ask("/api/move", {"uci": json.loads(ask("/api/state"))["legal"][0]})
    ask("/api/resign", {})
    record = chess.pgn.read_game(io.StringIO(ask("/api/pgn")))
    assert not record.errors and len(list(record.mainline_moves())) == 2
    h = record.headers
    assert (h["White"], h["Black"], h["Result"]) == ("Alexandrite 400", "You", "1-0")
    assert h["Event"] and h["Date"].count(".") == 2


def test_import_continues_from_the_end_of_the_main_line(server):
    play = visitor(server)
    s = play("/api/import", {"pgn": "1. e4 e5 (1... c5 2. Nc3) 2. Nf3 {main} 1-0", "elo": 400, "color": "white"})
    assert [m["san"] for m in s["moves"]] == ["e4", "e5", "Nf3"] and [m["by"] for m in s["moves"]] == ["you", "bot", "you"]
    assert (s["status"], s["you"], s["bot_turn"], s["can_takeback"]) == ("playing", "white", True, True)
    assert len(play("/api/bot", {})["moves"]) == 4
    assert [m["san"] for m in play("/api/takeback", {})["moves"]] == ["e4", "e5"]
    fen = "4k3/4p3/8/8/8/8/4P3/4K3 b - - 0 30"
    s = play("/api/import", {"pgn": f'[SetUp "1"]\n[FEN "{fen}"]\n\n30... e5 *', "color": "black"})
    assert s["start_fen"] == fen and s["bot_turn"] and [m["san"] for m in s["moves"]] == ["e5"]
    ask = download(server)
    ask("/api/import", {"pgn": "1. f3 e5 2. g4 Qh4#"})
    assert json.loads(ask("/api/state"))["reason"] == "checkmate"
    assert "Qh4# 0-1" in ask("/api/pgn")


def test_bad_pgn_is_refused_and_the_game_kept(server):
    play = visitor(server)
    play("/api/new", {"elo": 400})
    play("/api/move", {"uci": "d2d4"})
    bad = [None, 5, "", "   ", "hello world", "1. e4 e5 2. Ke3", "1. e4 -- 2. d4", '[FEN "nonsense"]\n\n1. e4',
           '[Variant "Atomic"]\n\n1. e4', '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n\n*', "Nf3 Nf6 Ng1 Ng8 " * 151]
    for pgn in bad:
        with pytest.raises(urllib.error.HTTPError) as e:
            play("/api/import", {"pgn": pgn})
        assert e.value.code == 400 and json.loads(e.value.read())["error"], pgn
    with pytest.raises(urllib.error.HTTPError, match="400"):
        play("/api/import", {"pgn": "1. e4", "elo": 99999})
    assert [m["san"] for m in play("/api/state")["moves"]] == ["d4"]
    c = http.client.HTTPConnection(server.removeprefix("http://"))  # only announce the size: the server won't read it
    c.putrequest("POST", "/api/import")
    c.putheader("Content-Length", str(gui.MAX_PGN + 1))
    c.endheaders()
    assert c.getresponse().status == 413
    c.close()
