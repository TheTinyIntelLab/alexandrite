"""Play the bot: the browser game and the desktop app.

    python -m alexandrite.gui        serves http://localhost:8765 and opens your browser
    alexandrite --app                the desktop app: its own window, quits when you close it

The page lives in web/. Stockfish, when it's on this machine or bundled with the app, rates every
move and shows an evaluation. The bot never sees any of it.
"""
import copy
import io
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import date
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import chess
import chess.engine
import chess.pgn
import chess.svg

from .bot import Bot
from .review import ORDER, find_stockfish, judge, win_pct

WEB = Path(__file__).with_name("web")
SF_MIN, SF_MAX = 1320, 3190  # Stockfish's UCI_Elo range
GAMES = OrderedDict()  # one game per visitor, found by a cookie; the oldest is dropped past MAX_GAMES
MAX_GAMES = 200
MAX_BODY = 10_000  # bytes; every real request is far smaller, except a PGN to load:
MAX_PGN, MAX_PLIES = 100_000, 600  # bytes (annotated games are long), and moves, because each one gets rated
START = {"elo": 1200, "me": None}  # what a new visitor's game starts with; main() sets it
LOCK = threading.Lock()  # one move at a time: the bot's search and the shared Stockfish aren't built for two
ENGINES, CACHE = {}, {}  # Stockfish processes by job ("rate", "play"), and its analyses by FEN
PINGS, BYES = [], []  # when the page last said it's open, and when it last said it was closing, for the desktop app
REASONS = {"CHECKMATE": "checkmate", "STALEMATE": "stalemate", "INSUFFICIENT_MATERIAL": "insufficient material",
           "THREEFOLD_REPETITION": "threefold repetition", "FIVEFOLD_REPETITION": "threefold repetition",
           "FIFTY_MOVES": "fifty moves", "SEVENTYFIVE_MOVES": "fifty moves"}


def close_engines():
    for sf in ENGINES.values():
        if sf:
            sf.quit()
    ENGINES.clear()


# python-chess runs each engine on a non-daemon thread, so an open one would keep Python from exiting.
# ponytail: a private hook, but the one concurrent.futures uses to run before those threads are joined
threading._register_atexit(close_engines)


def engine(job):
    """A Stockfish for `job`, opened on first use, or None without a working Stockfish."""
    if job not in ENGINES:
        path = find_stockfish()
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}  # no console flash
        try:
            ENGINES[job] = chess.engine.SimpleEngine.popen_uci(path, **quiet) if path else None
        except (OSError, chess.engine.EngineError):  # one that dies on start counts as missing, so play goes on
            ENGINES[job] = None
    return ENGINES[job]


def analyse(board):
    """Stockfish's two best lines for a position, cached, or None without Stockfish. For rating and showing only."""
    fen = board.fen()
    if fen not in CACHE:
        sf = engine("rate")
        if sf is None:
            return None
        if len(CACHE) > 50_000:  # a public server sees endless positions
            CACHE.clear()
        try:
            CACHE[fen] = sf.analyse(board, chess.engine.Limit(depth=12), multipv=2)
        except chess.engine.EngineError:  # it died mid-game: carry on without ratings
            sf.close()
            ENGINES["rate"] = None
            return None
    return CACHE[fen]


def rate(board, move):
    """How good `move` is in `board`, by Stockfish, or None without it."""
    here = analyse(board)
    if here is None:
        return None
    nxt = board.copy(stack=False)
    nxt.push(move)
    return judge(board, move, here, None if nxt.is_game_over() else analyse(nxt))


def evaluation(board):
    """White's winning chance and the score as text, or None without Stockfish."""
    over = board.outcome(claim_draw=True)
    if over:
        return {"win": 50.0 if over.winner is None else 100.0 * over.winner, "text": over.result()}
    lines = analyse(board)
    if lines is None:
        return None
    score = lines[0]["score"].white()
    mate = score.mate()
    text = (f"#{mate}" if mate > 0 else f"-#{-mate}") if mate is not None else f"{score.score() / 100:+.2f}"
    return {"win": round(win_pct(score.score(mate_score=10_000)), 1), "text": text}


class Game:
    def __init__(self, elo=1200, me=None, color="white", opponent="you", sf_elo=None, fen=None, started=True):
        self.board = chess.Board(fen) if fen else chess.Board()
        self.root = self.board.copy()  # where the game started, so the move list also works from a FEN
        self.you = {"white": chess.WHITE, "black": chess.BLACK}.get(color, random.choice((chess.WHITE, chess.BLACK)))
        self.elo, self.me, self.opponent, self.sf_elo, self.started = elo, me, opponent, sf_elo, started
        # the bot sizes up Stockfish as it would a person of that rating
        self.bot = Bot(elo, opponent_elo=(sf_elo or SF_MAX) if opponent == "stockfish" else me)
        self.ratings, self.resigned = [], False
        self.date = date.today()
        self.saved = []  # (board, bot, ratings) at each position where it was your move; the mood rewinds too
        if self.board.turn == self.you:
            self.saved.append(self._snap())

    def _snap(self):
        return self.board.copy(), copy.deepcopy(self.bot), list(self.ratings)

    def over(self):
        return self.resigned or self.board.is_game_over(claim_draw=True)

    def playing(self):
        return self.started and not self.over()

    def _push(self, move):
        self.ratings.append(rate(self.board, move))
        self.board.push(move)
        if self.board.turn == self.you and not self.over():
            self.saved.append(self._snap())

    def move(self, uci):
        """Your move. The bot replies separately (bot()), so the page can show your move first."""
        m = chess.Move.from_uci(uci)
        piece = self.board.piece_at(m.from_square)
        if piece and piece.piece_type == chess.PAWN and chess.square_rank(m.to_square) in (0, 7):
            m.promotion = m.promotion or chess.QUEEN
        if not self.playing() or self.board.turn != self.you or self.opponent != "you" or m not in self.board.legal_moves:
            raise ValueError(f"illegal move {uci}")
        self._push(m)

    def bot_move(self):
        if self.playing() and self.board.turn != self.you:
            self._push(self.bot.choose(self.board))

    def step(self):
        """Stockfish plays your side."""
        if self.opponent == "stockfish" and self.playing() and self.board.turn == self.you:
            sf = engine("play")
            if sf is None:
                raise ValueError("Stockfish isn't installed")
            sf.configure({"UCI_LimitStrength": self.sf_elo is not None, **({"UCI_Elo": self.sf_elo} if self.sf_elo else {})})
            self._push(sf.play(self.board, chess.engine.Limit(time=0.1)).move)

    def takeback(self):
        """Back to before your last move, with the bot's reply and mood undone."""
        n = len(self.board.move_stack)
        keep = [s for s in self.saved if len(s[0].move_stack) < n]
        if not keep or not self.started:
            raise ValueError("nothing to take back")
        board, bot, ratings = keep[-1]
        self.board, self.bot, self.ratings, self.resigned = board.copy(), copy.deepcopy(bot), list(ratings), False
        self.saved = keep

    def resign(self):
        if self.playing():
            self.resigned = True

    def mood(self):
        """The bot's mood after every move so far, labelled with the move that moved it."""
        b, labels = self.root.copy(), ["Start"]
        for m in self.board.move_stack:
            dots = "." if b.turn == chess.WHITE else "..."
            labels.append(f"{b.fullmove_number}{dots} {b.san(m)}")
            b.push(m)
        return [{"label": labels[ply], **mood} for ply, mood in self.bot.trace if ply < len(labels)]

    def result(self):
        """The score and why the game ended, or (None, None) while it's on."""
        if self.resigned:
            return ("0-1" if self.you == chess.WHITE else "1-0"), "resignation"
        over = self.board.outcome(claim_draw=True)
        return (over.result(), REASONS.get(over.termination.name)) if over else (None, None)

    def pgn(self):
        record = chess.pgn.Game.from_board(self.board)
        names = ["Stockfish" if self.opponent == "stockfish" else "You", f"Alexandrite {self.elo}"]
        white, black = names if self.you == chess.WHITE else names[::-1]
        record.headers.update(Event="Alexandrite game", Site="Alexandrite", Date=self.date.strftime("%Y.%m.%d"),
                              Round="-", White=white, Black=black, Result=self.result()[0] or "*")
        return f"{record}\n"

    def state(self):
        b, side = self.board, lambda c: "white" if c else "black"
        result, reason = self.result()
        moves, walk = [], self.root.copy()
        for m, r in zip(b.move_stack, self.ratings):
            by = "you" if walk.turn == self.you else "bot"
            san = walk.san(m)
            walk.push(m)
            moves.append({"san": san, "uci": m.uci(), "by": by, "fen": walk.fen(), "rating": r and {
                "label": r["label"], "loss": r["loss"], "best_san": r["best"], "best_uci": r["best_uci"],
                "accuracy": r["accuracy"], "win": r["win"]}})
        summary = {}
        for color in (chess.WHITE, chess.BLACK):
            mine = [m["rating"] for m, c in zip(moves, self._colors()) if c == color and m["rating"]]
            summary[side(color)] = {
                "accuracy": round(sum(r["accuracy"] for r in mine) / len(mine), 1) if mine else None,
                "counts": {k: sum(r["label"] == k for r in mine) for k in ORDER}}
        playing, yours = self.playing(), b.turn == self.you
        return {
            "status": "setup" if not self.started else "over" if self.over() else "playing",
            "result": result if self.started else None, "reason": reason if self.started else None,
            "fen": b.fen(), "start_fen": self.root.fen(), "turn": side(b.turn), "you": side(self.you), "opponent": self.opponent,
            "elo": self.elo, "me": self.me, "sf_elo": self.sf_elo,
            "your_turn": playing and yours, "bot_turn": playing and not yours,
            "legal": [m.uci() for m in b.legal_moves] if playing and yours and self.opponent == "you" else [],
            "check": chess.square_name(b.king(b.turn)) if b.is_check() else None,
            "moves": moves,
            "eval": evaluation(b) if self.started else None,
            "mood": self.mood(), "base": dict(self.bot.state.base),
            "summary": summary,
            "can_takeback": self.started and any(len(s[0].move_stack) < len(b.move_stack) for s in self.saved),
            "stockfish": engine("rate") is not None,
        }

    def _colors(self):
        b, out = self.root.copy(), []
        for m in self.board.move_stack:
            out.append(b.turn)
            b.push(m)
        return out


def _elo(v, lo=100, hi=3000):
    v = int(v)
    if not lo <= v <= hi:
        raise ValueError(f"rating must be {lo} to {hi}")
    return v


def new_game(body, fen=None):
    opponent = body.get("opponent", "you")
    if opponent not in ("you", "stockfish"):
        raise ValueError("opponent must be you or stockfish")
    me, sf_elo = body.get("me"), body.get("sf_elo")
    return Game(_elo(body.get("elo", 1200)), _elo(me) if me not in (None, "") else None, str(body.get("color", "white")),
                opponent, _elo(sf_elo, SF_MIN, SF_MAX) if sf_elo not in (None, "") else None, fen)


def import_game(body):
    """A new game that picks up where a PGN's main line ends, with the setup screen's side and ratings."""
    text = body.get("pgn")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("paste or choose a PGN first")
    record = chess.pgn.read_game(io.StringIO(text.lstrip("\ufeff \r\n")))
    if record is None or record.errors:
        why = str(record.errors[0]).split(" in ")[0] if record else "no game in it"
        raise ValueError(f"can't read that PGN: {why}")
    board, moves = record.board(), list(record.mainline_moves())
    if type(board) is not chess.Board or board.chess960:
        raise ValueError("only standard chess games can be loaded")
    if not board.is_valid():  # Stockfish can crash on these
        raise ValueError("that PGN starts from an impossible position")
    if not moves and "FEN" not in record.headers:
        raise ValueError("no moves found in that PGN")
    if len(moves) > MAX_PLIES:
        raise ValueError(f"that game is too long, the limit is {MAX_PLIES // 2} moves")
    game = new_game(body, board.fen())
    for move in moves:
        if move not in game.board.legal_moves:  # a null move ("--") parses but isn't one
            raise ValueError("that PGN has a move that isn't legal")
        game._push(move)
    return game


class Handler(BaseHTTPRequestHandler):
    new_sid = None

    def game(self):
        """This visitor's game id, from the cookie. A new visitor, or one whose game was dropped, starts fresh."""
        try:
            sid = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
        except CookieError:
            sid = None
        sid = sid.value if sid is not None and sid.value in GAMES else None
        if sid is None:
            sid = self.new_sid = secrets.token_urlsafe(16)
            GAMES[sid] = Game(START["elo"], START["me"], started=False)
            if len(GAMES) > MAX_GAMES:
                GAMES.popitem(last=False)
        GAMES.move_to_end(sid)
        return sid

    def send(self, body, kind="application/json", code=200):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        if self.new_sid:
            self.send_header("Set-Cookie", f"sid={self.new_sid}; Path=/; HttpOnly; SameSite=Lax")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            path = "/static/index.html"
        if path.startswith("/static/"):
            name = path[len("/static/"):]
            kind = {"html": "text/html", "css": "text/css", "js": "text/javascript", "svg": "image/svg+xml"}
            ext = name.rpartition(".")[2]
            if re.fullmatch(r"[a-z0-9_-]+\.[a-z]+", name) and ext in kind and (WEB / name).is_file():
                return self.send((WEB / name).read_bytes(), kind[ext] + "; charset=utf-8")
        elif path == "/api/pieces":
            return self.send(json.dumps({s: chess.svg.piece(chess.Piece.from_symbol(s)) for s in "KQRBNPkqrbnp"}))
        elif path == "/api/state":
            with LOCK:
                return self.send(json.dumps(GAMES[self.game()].state()))
        elif path == "/api/pgn":
            with LOCK:
                game = GAMES[self.game()]
                if not game.started:
                    return self.send(json.dumps({"error": "there's no game to save yet"}), code=400)
                return self.send(game.pgn(), "application/x-chess-pgn; charset=utf-8")
        self.send("not found", "text/plain", 404)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= (MAX_PGN if self.path == "/api/import" else MAX_BODY):
                return self.send(json.dumps({"error": "request too large"}), code=413)
            body = json.loads(self.rfile.read(size) or "{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            if self.path in ("/api/ping", "/api/bye"):
                (PINGS if self.path == "/api/ping" else BYES)[:] = [time.monotonic()]
                return self.send('{"ok": true}')
            with LOCK:
                sid = self.game()
                game = GAMES[sid]
                if self.path == "/api/new":
                    game = GAMES[sid] = new_game(body)
                elif self.path == "/api/import":
                    game = GAMES[sid] = import_game(body)
                elif self.path == "/api/move":
                    game.move(str(body["uci"]))
                elif self.path == "/api/bot":
                    game.bot_move()
                elif self.path == "/api/step":
                    game.step()
                elif self.path == "/api/takeback":
                    game.takeback()
                elif self.path == "/api/resign":
                    game.resign()
                else:
                    return self.send("not found", "text/plain", 404)
                state = json.dumps(game.state())
        except (ValueError, KeyError, TypeError) as e:  # bad input: say so, keep the game as it was
            return self.send(json.dumps({"error": str(e)}), code=400)
        self.send(state)

    def log_message(self, *a):
        pass


def serve(server):
    try:
        server.serve_forever()
    finally:
        close_engines()


def main(elo=1200, me=None):
    """Serves on localhost:8765 and opens a browser, with new games against the bot at `elo` (`me` is
    the player's rating, if known). ALEXANDRITE_HOST and PORT change where it listens
    (a hosted copy uses 0.0.0.0 and its own port), and then no browser opens."""
    import webbrowser

    START.update(elo=elo, me=me)
    host, port = os.environ.get("ALEXANDRITE_HOST", "127.0.0.1"), int(os.environ.get("PORT", 8765))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"alexandrite is running at http://{host}:{port} (Ctrl+C to stop)")
    if host == "127.0.0.1":
        threading.Timer(0.5, webbrowser.open, [f"http://localhost:{port}"]).start()
    serve(server)


BROWSERS = {  # Chromium-family browsers can open a page as an app window, without tabs or an address bar
    "win32": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
              r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%LocalAppData%\Google\Chrome\Application\chrome.exe"],
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
               "/Applications/Chromium.app/Contents/MacOS/Chromium", "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"],
}
NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser", "msedge", "chrome"]


def window(url):
    """Open the app's window: a Chromium-family browser in app mode if there is one, else the default browser.
    Returns the app-mode process and its throwaway profile folder, or (None, None) for the default browser."""
    import webbrowser

    paths = [os.path.expandvars(p) for p in BROWSERS.get(sys.platform, [])] + [shutil.which(n) for n in NAMES]
    path = next((p for p in paths if p and os.path.isfile(p)), None)
    if path is None:
        webbrowser.open_new(url)
        return None, None
    profile = tempfile.mkdtemp(prefix="alexandrite-")  # its own profile, so it runs as its own window and process
    return subprocess.Popen([path, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1280,860",
                             "--no-first-run", "--no-default-browser-check"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), profile


def discard(proc, profile):
    """Delete the window's profile once its browser has exited, ending a browser that outlives its window (macOS)."""
    for stop in (proc.terminate, proc.kill):
        try:
            proc.wait(5)
            break
        except subprocess.TimeoutExpired:
            stop()
    proc.wait()
    shutil.rmtree(profile, ignore_errors=True)


def app():
    """The desktop app: a private server on a free port and a window on it. Quits when the window closes:
    the app-mode browser exits, or the page says bye and doesn't come back within 5 s (a reload pings again),
    or the pings stop for 150 s (long, because browsers slow timers in background tabs to once a minute).
    PORT picks the port and ALEXANDRITE_NO_WINDOW=1 opens no window; CI uses both to test the built app."""
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT") or 0)), Handler)
    opened = time.monotonic()

    def watch():
        proc = profile = None
        if os.environ.get("ALEXANDRITE_NO_WINDOW") != "1":
            proc, profile = window(f"http://127.0.0.1:{server.server_port}/")  # here, so a browser command that waits can't hold up the server
        while True:
            time.sleep(1)
            now, last = time.monotonic(), PINGS[0] if PINGS else opened
            closed = BYES and BYES[0] > last and now - BYES[0] > 5
            if (proc and proc.poll() is not None) or closed or now - last > 150:
                if proc:
                    discard(proc, profile)  # before shutdown: this thread dies with the server
                return server.shutdown()

    threading.Thread(target=watch, daemon=True).start()
    serve(server)


if __name__ == "__main__":
    main()
