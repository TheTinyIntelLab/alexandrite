"""Play the bot in your browser: python -m alexandrite.gui, then open http://localhost:8765

Click a piece, click a square. The panel shows the bot's state vector as the game goes.
"""
import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import chess
import chess.svg

from .bot import Bot
from .state import NEUTRAL

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>alexandrite</title>
<style>
:root{--bg:#1e1e24;--panel:#2a2a32;--fg:#eee;--dim:#aaa;--bar:#333;--accent:#7bd}
body.oled{--bg:#000;--panel:#000;--fg:#ddd;--dim:#888;--bar:#1a1a1a;--accent:#5ad}
body{font:16px system-ui;background:var(--bg);color:var(--fg);margin:0;display:flex;gap:24px;padding:16px;flex-wrap:wrap;justify-content:center}
#board{width:min(94vmin,860px);cursor:pointer}#board svg{width:100%;height:auto;display:block}
body.oled #board .square.light:not(.lastmove){fill:#4a4a4a}body.oled #board .square.dark:not(.lastmove){fill:#1c1c1c}
.panel{width:300px;background:var(--panel);padding:12px 16px;border-radius:10px}
input,select,button{font:inherit;padding:6px 10px;margin:2px 0;background:var(--bar);color:var(--fg);border:1px solid #555;border-radius:6px}
button:disabled{opacity:.4}
.bar{background:var(--bar);height:10px;border-radius:5px;margin:2px 0 10px;position:relative}
.bar i{position:absolute;top:0;height:10px;border-radius:5px;background:var(--accent)}
#moves{color:var(--dim);font-size:14px;line-height:1.5;max-height:200px;overflow:auto}
</style>
<div id=board></div>
<div class=panel>
<h2 style="margin-top:0">alexandrite</h2>
<div><label>Bot Elo <input id=elo type=number value=1200 min=100 max=3000 step=100 style="width:90px"></label></div>
<div><label>Your Elo <input id=me type=number min=100 max=3000 step=100 placeholder="unknown" style="width:90px"></label></div>
<div><select id=side><option value=1>I play white</option><option value=0>I play black</option></select>
<button onclick=newGame()>New game</button></div>
<div><button id=back onclick="act('/api/takeback')">Takeback</button>
<button id=fwd onclick="act('/api/redo')">Redo</button>
<button id=resign onclick="confirm('Resign this game?')&&act('/api/resign')">Resign</button></div>
<div><button onclick=theme()>OLED theme</button></div>
<p id=status></p>
<div id=promo style="display:none">Promote to: <button onclick="move(pending+'q')">Queen</button>
<button onclick="move(pending+'r')">Rook</button><button onclick="move(pending+'b')">Bishop</button>
<button onclick="move(pending+'n')">Knight</button></div><h3>Bot state</h3><div id=state></div><div id=moves></div></div>
<script>
let sel=null,white=true,legal=[],pending=null;
const $=id=>document.getElementById(id);
try{if(localStorage.getItem('oled')=='1')document.body.classList.add('oled')}catch(e){}
function theme(){const on=document.body.classList.toggle('oled');try{localStorage.setItem('oled',on?'1':'0')}catch(e){}}
async function call(path,body){const r=await fetch(path,body?{method:'POST',body:JSON.stringify(body)}:{});return r.json()}
function show(v){
  if(v.error){$('status').textContent=v.error;return}
  $('board').innerHTML=v.svg;white=v.white;legal=v.legal;$('status').textContent=v.status;$('moves').textContent=v.moves;
  $('back').disabled=!v.can_takeback;$('fwd').disabled=!v.can_redo;$('resign').disabled=!v.can_resign;
  $('state').innerHTML=Object.entries(v.state).map(([k,x])=>{const lo=k=='confidence'?-1:0,p=(x-lo)/(1-lo)*100;
    return `${k}: ${x.toFixed(2)}<div class=bar><i style="left:0;width:${p}%"></i></div>`}).join('')}
async function newGame(){sel=null;show(await call('/api/new',{elo:+$('elo').value,white:$('side').value=='1',
  opponent_elo:$('me').value?+$('me').value:null}))}
async function act(path){sel=null;show(await call(path,{}))}
$('board').onclick=async e=>{
  const svg=$('board').firstElementChild;if(!svg)return;
  const r=svg.getBoundingClientRect();
  let f=Math.floor((e.clientX-r.left)/r.width*8),k=Math.floor((e.clientY-r.top)/r.height*8);
  if(f<0||f>7||k<0||k>7)return;
  const sq='abcdefgh'[white?f:7-f]+(white?8-k:k+1);
  if(sel&&legal.includes(sel+sq+'q')){pending=sel+sq;$('promo').style.display='block';return}
  if(sel&&legal.includes(sel+sq))return move(sel+sq);
  sel=sq;show(await call('/api/view?sel='+sq))};
async function move(uci){sel=null;pending=null;$('promo').style.display='none';$('status').textContent='Bot is thinking...';
  show(await call('/api/move',{uci}))}
newGame();
</script>"""


class Game:
    def __init__(self, elo=1200, white=True, fen=None, opponent_elo=None):
        self.board, self.white = chess.Board(fen) if fen else chess.Board(), white
        self.bot = Bot(elo, opponent_elo=opponent_elo)
        self.root = self.board.copy()  # where the game started, so the move list also works from a FEN
        self.resigned = False
        if self.board.turn != white:
            self.reply()
        # one snapshot per position where it is your move; the bot's mood rewinds with the board
        self.history, self.at = [self._snap()], 0

    def _snap(self):
        return self.board.copy(), copy.deepcopy(self.bot)

    def _go(self, i):
        board, bot = self.history[i]
        self.board, self.bot, self.at, self.resigned = board.copy(), copy.deepcopy(bot), i, False

    def takeback(self):
        if self.at > 0:
            self._go(self.at - 1)

    def redo(self):
        if self.at < len(self.history) - 1:
            self._go(self.at + 1)

    def resign(self):
        self.resigned = not self.board.is_game_over(claim_draw=True)

    def over(self):
        return self.resigned or self.board.is_game_over(claim_draw=True)

    def result(self):
        if self.resigned:
            return "0-1" if self.white else "1-0"
        return self.board.result(claim_draw=True)

    def reply(self):
        if not self.over():
            self.board.push(self.bot.choose(self.board))

    def play(self, uci):
        m = chess.Move.from_uci(uci)
        piece = self.board.piece_at(m.from_square)
        if piece and piece.piece_type == chess.PAWN and chess.square_rank(m.to_square) in (0, 7):
            m.promotion = m.promotion or chess.QUEEN
        if self.over() or self.board.turn != self.white or m not in self.board.legal_moves:
            raise ValueError(f"illegal move {uci}")
        self.board.push(m)
        self.reply()
        del self.history[self.at + 1 :]  # a new move after a takeback drops the old line
        self.history.append(self._snap())
        self.at += 1

    def view(self, sel=None):
        b = self.board
        mine = b.turn == self.white and not self.over()
        legal = [m.uci() for m in b.legal_moves] if mine else []
        targets = chess.SquareSet(
            chess.parse_square(m[2:4]) for m in legal if sel and m[:2] == sel
        )
        if self.resigned:
            status = f"You resigned: {self.result()}"
        elif self.over():
            status = f"Game over: {self.result()}"
        else:
            status = ("Check! " if b.is_check() else "") + ("Your move" if mine else "Bot to move")
        return {
            "svg": chess.svg.board(
                b, orientation=self.white, coordinates=False, size=860,
                lastmove=b.peek() if b.move_stack else None, squares=targets,
            ),
            "white": self.white,
            "legal": legal,
            "status": status,
            "moves": self.root.variation_san(b.move_stack),
            "state": {k: getattr(self.bot.state, k) for k in NEUTRAL},
            "can_takeback": self.at > 0,
            "can_redo": self.at < len(self.history) - 1,
            "can_resign": not self.over(),
        }


def _elo(v):
    v = int(v)
    if not 100 <= v <= 3000:
        raise ValueError("elo must be 100 to 3000")
    return v


GAME = Game()
LOCK = threading.Lock()  # ponytail: one shared game for every tab, per-tab games if two people play at once


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="application/json", code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            return self.send(PAGE, "text/html; charset=utf-8")
        if url.path == "/api/view":
            with LOCK:
                return self.send(json.dumps(GAME.view(parse_qs(url.query).get("sel", [None])[0])))
        self.send("not found", "text/plain", 404)

    def do_POST(self):
        global GAME
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            with LOCK:
                if self.path == "/api/new":
                    elo, opp = _elo(body.get("elo", 1200)), body.get("opponent_elo")
                    fen = body.get("fen")
                    if fen is not None and not isinstance(fen, str):
                        raise ValueError("fen must be text")
                    GAME = Game(elo, body.get("white", True) in (True, 1, "1", "true"), fen,
                                _elo(opp) if opp not in (None, "") else None)
                elif self.path == "/api/move":
                    GAME.play(str(body["uci"]))
                elif self.path == "/api/takeback":
                    GAME.takeback()
                elif self.path == "/api/redo":
                    GAME.redo()
                elif self.path == "/api/resign":
                    GAME.resign()
                else:
                    return self.send("not found", "text/plain", 404)
                view = json.dumps(GAME.view())
        except (ValueError, KeyError, TypeError) as e:  # bad input: say so, keep the game as it was
            return self.send(json.dumps({"error": f"bad request: {e}"}), code=400)
        self.send(view)

    def log_message(self, *a):
        pass


def main():
    import webbrowser

    print("alexandrite is running at http://localhost:8765 (Ctrl+C to stop)")
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    threading.Timer(0.5, webbrowser.open, ["http://localhost:8765"]).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
