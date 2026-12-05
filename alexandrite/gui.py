"""Play the bot in your browser: python -m alexandrite.gui, then open http://localhost:8765

Click a piece, click a square. The panel charts the bot's mood after every move.
Stockfish can also play your side, so you can watch the bot's mood against it.
"""
import copy
import json
import os
import secrets
import threading
from collections import OrderedDict
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import chess
import chess.engine
import chess.svg

from .bot import Bot
from .review import find_stockfish, win_pct

SF_MIN, SF_MAX = 1320, 3190  # Stockfish's UCI_Elo range

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>alexandrite</title>
<style>
:root{--bg:#1e1e24;--panel:#2a2a32;--fg:#eee;--dim:#aaa;--bar:#333;--accent:#7bd}
body.oled{--bg:#000;--panel:#000;--fg:#ddd;--dim:#888;--bar:#1a1a1a;--accent:#5ad}
body{font:16px system-ui;background:var(--bg);color:var(--fg);margin:0;display:flex;gap:24px;padding:16px;flex-wrap:wrap;justify-content:center}
#board{width:min(94vmin,860px);cursor:pointer}#board svg{width:100%;height:auto;display:block}
body.oled #board .square.light:not(.lastmove){fill:#4a4a4a}body.oled #board .square.dark:not(.lastmove){fill:#1c1c1c}
.panel{width:320px;background:var(--panel);padding:12px 16px;border-radius:10px}
input,select,button{font:inherit;padding:6px 10px;margin:2px 0;background:var(--bar);color:var(--fg);border:1px solid #555;border-radius:6px}
button:disabled{opacity:.4}
#state{cursor:crosshair}#state svg{width:100%;height:56px;display:block;margin:2px 0 10px;overflow:visible}
.row{display:flex;justify-content:space-between;font-size:14px}.row span{color:var(--dim)}
.tip{font-size:14px;margin-bottom:6px}.note{color:var(--dim);font-size:12px;margin:0 0 10px}
.line{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round}.dot{fill:var(--accent);stroke:var(--panel);stroke-width:2}
.base{stroke:var(--dim);stroke-dasharray:4 4;stroke-width:1}.cross{stroke:var(--dim);stroke-width:1;opacity:.6}.frame{fill:var(--bar);opacity:.5}
#moves{color:var(--dim);font-size:14px;line-height:1.5;max-height:200px;overflow:auto}
</style>
<div id=board></div>
<div class=panel>
<h2 style="margin-top:0">alexandrite</h2>
<div><label>Bot Elo <input id=elo type=number value=1200 min=100 max=3000 step=100 style="width:90px"></label></div>
<div><label>Your Elo <input id=me type=number min=100 max=3000 step=100 placeholder="unknown" style="width:90px"></label></div>
<div><select id=who onchange="$('sfrow').style.display=this.value?'block':'none'">
<option value="">I play</option><option value=sf>Stockfish plays for me</option></select></div>
<div id=sfrow style="display:none"><label>Stockfish Elo <input id=sfelo type=number min=1320 max=3190 step=100 placeholder="full" style="width:90px"></label>
<button id=go onclick=toggle()>Pause</button></div>
<div><select id=side><option value=1>My side: white</option><option value=0>My side: black</option></select>
<button onclick=newGame()>New game</button></div>
<div><button id=back onclick="act('/api/takeback')">Takeback</button>
<button id=fwd onclick="act('/api/redo')">Redo</button>
<button id=restart onclick="act('/api/restart')">Start over</button>
<button id=resign onclick="confirm('Resign this game?')&&act('/api/resign')">Resign</button></div>
<div><button onclick=theme()>OLED theme</button></div>
<p id=status></p>
<div id=promo style="display:none">Promote to: <button onclick="move(pending+'q')">Queen</button>
<button onclick="move(pending+'r')">Rook</button><button onclick="move(pending+'b')">Bishop</button>
<button onclick="move(pending+'n')">Knight</button></div><h3>Bot mood</h3><div id=state></div>
<p class=note>One point after each move. Dashed line: where the mood starts and settles. Hover to see earlier moves.
<span id=winnote>The top chart is Stockfish's view, shown so you can check the mood against the real game. The bot never sees it.</span></p><div id=moves></div></div>
<script>
let sel=null,white=true,legal=[],pending=null,T=[],B={},hover=null,auto=false,run=0,running=false;
const MOOD={confidence:[-1,1],nervousness:[0,1],risk:[0,1],respect:[0,1]},W=300,H=56,P=5;let RANGE=MOOD;
const NAME={win:"bot's winning chance, Stockfish"};
const $=id=>document.getElementById(id);
try{if(localStorage.getItem('oled')=='1')document.body.classList.add('oled')}catch(e){}
function theme(){const on=document.body.classList.toggle('oled');try{localStorage.setItem('oled',on?'1':'0')}catch(e){}}
async function call(path,body){const r=await fetch(path,body?{method:'POST',body:JSON.stringify(body)}:{});return r.json()}
function show(v){
  if(v.error){$('status').textContent=v.error;return}
  $('board').innerHTML=v.svg;white=v.white;legal=v.legal;$('status').textContent=v.status;$('moves').textContent=v.moves;
  $('back').disabled=$('restart').disabled=!v.can_takeback;$('fwd').disabled=!v.can_redo;$('resign').disabled=!v.can_resign;
  T=v.trace;B={...v.base,win:50};hover=null;const sf=T.length&&T[0].win!=null;
  RANGE=sf?{win:[0,100],...MOOD}:MOOD;$('winnote').style.display=sf?'inline':'none';charts();
  auto=v.auto;$('go').disabled=!auto||!v.can_resign;$('go').textContent=running?'Pause':'Resume';
  if(auto&&running&&v.can_resign){const g=run;setTimeout(()=>step(g),400)}}
async function step(g){if(g!==run)return;$('status').textContent='Stockfish and the bot are thinking...';
  const v=await call('/api/step',{});if(g===run)show(v)}
function toggle(){running=!running;run++;$('go').textContent=running?'Pause':'Resume';if(running)step(run)}
const px=i=>T.length<2?W/2:P+i*(W-2*P)/(T.length-1);
function charts(){
  const i=hover??T.length-1,pt=T[i];
  $('state').innerHTML=`<div class=tip>${pt.label}${pt.by?' ('+pt.by+')':''}</div>`+Object.entries(RANGE).map(([k,[lo,hi]])=>{
    const y=v=>(P+(hi-v)/(hi-lo)*(H-2*P)).toFixed(1),d=T.map((p,j)=>(j?'L':'M')+px(j).toFixed(1)+','+y(p[k])).join('');
    return `<div class=row><span>${NAME[k]||k} (${lo} to ${hi})</span><b>${k=='win'?Math.round(pt[k])+'%':pt[k].toFixed(2)}</b></div>
<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio=none role=img aria-label="${k} over the game"><rect class=frame width=${W} height=${H} rx=4 />
<line class=base x1=0 x2=${W} y1=${y(B[k])} y2=${y(B[k])} />${hover==null?'':`<line class=cross x1=${px(i)} x2=${px(i)} y1=0 y2=${H} />`}
<path class=line d="${d}" vector-effect=non-scaling-stroke /><circle class=dot cx=${px(i)} cy=${y(pt[k])} r=4 /></svg>`}).join('')}
$('state').onmousemove=e=>{const s=$('state').querySelector('svg');if(!s||!T.length)return;const r=s.getBoundingClientRect();
  const j=Math.max(0,Math.min(T.length-1,Math.round(((e.clientX-r.left)/r.width*W-P)/(W-2*P)*(T.length-1))));
  if(j!==hover){hover=j;charts()}};
$('state').onmouseleave=()=>{hover=null;charts()};
async function newGame(){sel=null;running=true;run++;show(await call('/api/new',{elo:+$('elo').value,white:$('side').value=='1',
  opponent_elo:$('me').value?+$('me').value:null,stockfish:!!$('who').value,sf_elo:$('sfelo').value?+$('sfelo').value:null}))}
async function act(path){sel=null;running=false;run++;show(await call(path,{}))}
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
    def __init__(self, elo=1200, white=True, fen=None, opponent_elo=None, stockfish=False, sf_elo=None):
        self.board, self.white = chess.Board(fen) if fen else chess.Board(), white
        self.stockfish, self.sf_elo = stockfish, sf_elo  # Stockfish plays your side; None is full strength
        if stockfish:
            opponent_elo = sf_elo or SF_MAX  # the bot sizes up Stockfish as it would you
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

    def restart(self):
        self._go(0)

    def step(self, sf):
        """Stockfish plays your move, then the bot replies."""
        if self.over() or self.board.turn != self.white:
            return
        sf.configure({"UCI_LimitStrength": self.sf_elo is not None, **({"UCI_Elo": self.sf_elo} if self.sf_elo else {})})
        self.play(sf.play(self.board, chess.engine.Limit(time=0.1)).move.uci())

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

    def trace(self, chance=None):
        """The bot's mood after every move so far, labelled with the move that moved it.
        chance(fen) gives White's winning chance for the chart; it is for showing only."""
        b, sans, fens = self.root.copy(), [], [self.root.fen()]
        for m in self.board.move_stack:
            sans.append(b.san(m))
            b.push(m)
            fens.append(b.fen())
        out = []
        for ply, mood in self.bot.trace:
            w = chance(fens[ply]) if chance else None
            mood = {**mood, "win": None if w is None else (100 - w if self.white else w)}
            if ply == 0:
                out.append({"label": "Start", "by": "", **mood})
                continue
            i = ply - 1 + (self.root.turn == chess.BLACK)  # plies since white's first move
            dots = "." if i % 2 == 0 else "..."
            by = "you" if (i % 2 == 0) == self.white else "bot"
            out.append({"label": f"{self.root.fullmove_number + i // 2}{dots} {sans[ply - 1]}", "by": by, **mood})
        return out

    def view(self, sel=None, chance=None):
        b = self.board
        mine = b.turn == self.white and not self.over()
        legal = [m.uci() for m in b.legal_moves] if mine and not self.stockfish else []
        targets = chess.SquareSet(
            chess.parse_square(m[2:4]) for m in legal if sel and m[:2] == sel
        )
        if self.resigned:
            status = f"You resigned: {self.result()}"
        elif self.over():
            status = f"Game over: {self.result()}"
        else:
            you = "Stockfish to move" if self.stockfish else "Your move"
            status = ("Check! " if b.is_check() else "") + (you if mine else "Bot to move")
        return {
            "svg": chess.svg.board(
                b, orientation=self.white, coordinates=False, size=860,
                lastmove=b.peek() if b.move_stack else None, squares=targets,
            ),
            "white": self.white,
            "legal": legal,
            "status": status,
            "moves": self.root.variation_san(b.move_stack),
            "trace": self.trace(chance),
            "base": dict(self.bot.state.base),
            "can_takeback": self.at > 0,
            "can_redo": self.at < len(self.history) - 1,
            "can_resign": not self.over(),
            "auto": self.stockfish,
        }


def _elo(v):
    v = int(v)
    if not 100 <= v <= 3000:
        raise ValueError("elo must be 100 to 3000")
    return v


GAMES = OrderedDict()  # one game per visitor, found by a cookie; the oldest is dropped past MAX_GAMES
MAX_GAMES = 200
START = {"elo": 1200, "me": None}  # what a new visitor's game starts with; main() sets it
MAX_BODY = 10_000  # bytes; every real request is far smaller
LOCK = threading.Lock()  # one move at a time: the bot's search and the shared Stockfish aren't built for two
SF = None  # opened the first time Stockfish is asked to play, kept until the server stops
EVAL, CHANCE = [], {}  # a second Stockfish for the winning-chance chart, and what it has said per FEN


def stockfish():
    global SF
    if SF is None:
        path = find_stockfish()
        if not path:
            raise ValueError("Stockfish not found. Put it next to alexandrite or set STOCKFISH")
        SF = chess.engine.SimpleEngine.popen_uci(path)
    return SF


def winning_chance(fen):
    """White's winning chance in this position, 0 to 100, or None without Stockfish. For the chart only."""
    if fen not in CHANCE:
        if len(CHANCE) > 100_000:  # a public server sees endless positions
            CHANCE.clear()
        if not EVAL:
            path = find_stockfish()
            EVAL.append(chess.engine.SimpleEngine.popen_uci(path) if path else None)
        if EVAL[0] is None:
            return None
        b = chess.Board(fen)
        over = b.outcome(claim_draw=True)
        if over:
            CHANCE[fen] = 50.0 if over.winner is None else 100.0 * over.winner
        else:
            score = EVAL[0].analyse(b, chess.engine.Limit(depth=12))["score"].white()
            CHANCE[fen] = win_pct(score.score(mate_score=10000))
    return CHANCE[fen]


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
            GAMES[sid] = Game(START["elo"], opponent_elo=START["me"])
            if len(GAMES) > MAX_GAMES:
                GAMES.popitem(last=False)
        GAMES.move_to_end(sid)
        return sid

    def send(self, body, kind="application/json", code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if self.new_sid:
            self.send_header("Set-Cookie", f"sid={self.new_sid}; Path=/; HttpOnly; SameSite=Lax")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            page = PAGE.replace("id=elo type=number value=1200", f"id=elo type=number value={START['elo']}")
            if START["me"]:
                page = page.replace("id=me type=number", f"id=me type=number value={START['me']}")
            return self.send(page, "text/html; charset=utf-8")
        if url.path == "/api/view":
            with LOCK:
                game = GAMES[self.game()]
                return self.send(json.dumps(game.view(parse_qs(url.query).get("sel", [None])[0], winning_chance)))
        self.send("not found", "text/plain", 404)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= MAX_BODY:
                return self.send(json.dumps({"error": "request too large"}), code=413)
            body = json.loads(self.rfile.read(size) or "{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            with LOCK:
                sid = self.game()
                if self.path == "/api/new":
                    elo, opp = _elo(body.get("elo", 1200)), body.get("opponent_elo")
                    fen = body.get("fen")
                    if fen is not None and not isinstance(fen, str):
                        raise ValueError("fen must be text")
                    sf, sf_elo = body.get("stockfish") in (True, 1, "1", "true"), body.get("sf_elo")
                    if sf_elo not in (None, ""):
                        sf_elo = int(sf_elo)
                        if not SF_MIN <= sf_elo <= SF_MAX:
                            raise ValueError(f"Stockfish Elo must be {SF_MIN} to {SF_MAX}")
                    if sf:
                        stockfish()  # fail now, not on the first move
                    GAMES[sid] = Game(elo, body.get("white", True) in (True, 1, "1", "true"), fen,
                                _elo(opp) if opp not in (None, "") else None, sf, sf_elo or None)
                elif self.path == "/api/move":
                    GAMES[sid].play(str(body["uci"]))
                elif self.path == "/api/step":
                    if GAMES[sid].stockfish:
                        GAMES[sid].step(stockfish())
                elif self.path == "/api/restart":
                    GAMES[sid].restart()
                elif self.path == "/api/takeback":
                    GAMES[sid].takeback()
                elif self.path == "/api/redo":
                    GAMES[sid].redo()
                elif self.path == "/api/resign":
                    GAMES[sid].resign()
                else:
                    return self.send("not found", "text/plain", 404)
                view = json.dumps(GAMES[sid].view(chance=winning_chance))
        except (ValueError, KeyError, TypeError) as e:  # bad input: say so, keep the game as it was
            return self.send(json.dumps({"error": f"bad request: {e}"}), code=400)
        self.send(view)

    def log_message(self, *a):
        pass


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
    try:
        server.serve_forever()
    finally:
        for e in (SF, *EVAL):
            if e:
                e.quit()


if __name__ == "__main__":
    main()
