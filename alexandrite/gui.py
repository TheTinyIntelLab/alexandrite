"""Play the bot in your browser: python -m alexandrite.gui, then open http://localhost:8765

Click a piece, click a square. The panel shows the bot's state vector as the game goes.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import chess
import chess.svg

from .bot import Bot

PAGE = """<!doctype html><meta charset=utf-8><title>alexandrite</title>
<style>
body{font:16px system-ui;background:#1e1e24;color:#eee;margin:0;display:flex;gap:24px;padding:24px;flex-wrap:wrap}
#board{width:min(80vmin,520px);cursor:pointer}#board svg{width:100%;height:auto;display:block}
.panel{width:280px}input,select,button{font:inherit;padding:6px 10px;margin:2px 0}
.bar{background:#333;height:10px;border-radius:5px;margin:2px 0 10px;position:relative}
.bar i{position:absolute;top:0;height:10px;border-radius:5px;background:#7bd}
#moves{color:#aaa;font-size:14px;line-height:1.5;max-height:200px;overflow:auto}
</style>
<div id=board></div>
<div class=panel>
<h2 style="margin-top:0">alexandrite</h2>
<div>Bot Elo <input id=elo type=number value=1200 min=100 max=3000 step=100 style="width:80px">
<select id=side><option value=1>I play white</option><option value=0>I play black</option></select>
<button onclick=newGame()>New game</button></div>
<p id=status></p>
<div id=promo style="display:none">Promote to: <button onclick="move(pending+'q')">Queen</button>
<button onclick="move(pending+'r')">Rook</button><button onclick="move(pending+'b')">Bishop</button>
<button onclick="move(pending+'n')">Knight</button></div><h3>Bot state</h3><div id=state></div><div id=moves></div></div>
<script>
let sel=null,white=true,legal=[],pending=null;
const $=id=>document.getElementById(id);
async function call(path,body){const r=await fetch(path,body?{method:'POST',body:JSON.stringify(body)}:{});return r.json()}
function show(v){
  $('board').innerHTML=v.svg;white=v.white;legal=v.legal;$('status').textContent=v.status;$('moves').textContent=v.moves;
  $('state').innerHTML=Object.entries(v.state).map(([k,x])=>{const lo=k=='confidence'?-1:0,p=(x-lo)/(1-lo)*100;
    return `${k}: ${x.toFixed(2)}<div class=bar><i style="left:0;width:${p}%"></i></div>`}).join('')}
async function newGame(){sel=null;show(await call('/api/new',{elo:+$('elo').value,white:$('side').value=='1'}))}
$('board').onclick=async e=>{
  const r=$('board').firstElementChild.getBoundingClientRect();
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
    def __init__(self, elo=1200, white=True, fen=None):
        self.board, self.bot, self.white = chess.Board(fen) if fen else chess.Board(), Bot(elo), white
        self.root = self.board.copy()  # where the game started, so the move list also works from a FEN
        if self.board.turn != white:
            self.reply()

    def over(self):
        return self.board.is_game_over(claim_draw=True)

    def reply(self):
        if not self.over():
            self.board.push(self.bot.choose(self.board))

    def play(self, uci):
        m = chess.Move.from_uci(uci)
        piece = self.board.piece_at(m.from_square)
        if piece and piece.piece_type == chess.PAWN and chess.square_rank(m.to_square) in (0, 7):
            m.promotion = m.promotion or chess.QUEEN
        if self.board.turn != self.white or m not in self.board.legal_moves:
            raise ValueError(f"illegal move {uci}")
        self.board.push(m)
        self.reply()

    def view(self, sel=None):
        b = self.board
        mine = b.turn == self.white and not self.over()
        legal = [m.uci() for m in b.legal_moves] if mine else []
        targets = chess.SquareSet(
            chess.parse_square(m[2:4]) for m in legal if sel and m[:2] == sel
        )
        if self.over():
            status = f"Game over: {b.result(claim_draw=True)}"
        else:
            status = ("Check! " if b.is_check() else "") + ("Your move" if mine else "Bot to move")
        return {
            "svg": chess.svg.board(
                b, orientation=self.white, coordinates=False, size=520,
                lastmove=b.peek() if b.move_stack else None, squares=targets,
            ),
            "white": self.white,
            "legal": legal,
            "status": status,
            "moves": self.root.variation_san(b.move_stack),
            "state": vars(self.bot.state),
        }


GAME = Game()
LOCK = threading.Lock()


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
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        with LOCK:
            try:
                if self.path == "/api/new":
                    GAME = Game(int(body["elo"]), bool(body["white"]), body.get("fen"))
                elif self.path == "/api/move":
                    GAME.play(body["uci"])
                else:
                    return self.send("not found", "text/plain", 404)
            except ValueError as e:
                return self.send(json.dumps({"error": str(e)}), code=400)
            self.send(json.dumps(GAME.view()))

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
