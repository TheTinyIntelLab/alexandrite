"""Review saved games on an analysis board in your browser.

    python -m alexandrite.review [more PGN files or folders...]

Every folder of PGNs under matches/ is its own collection (the band matches, the games against
Stockfish), and so is each extra path you pass. Step through a game, click pieces to try your own
line from any move, flip the board, and copy the FEN or PGN. Band-match games carry the bot's mood
after every move, shown as bars. If Stockfish is on this machine (STOCKFISH, `stockfish` on the PATH,
or a stockfish file next to the binary), the board can show its evaluation and best move, and rate
every move of a game (Brilliant, Great, Best, Excellent, Good, Inaccuracy, Mistake, Blunder).
The bot never uses Stockfish.

This file imports nothing from the engine on purpose, so the review tool builds on its own.
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import chess
import chess.engine
import chess.pgn
import chess.svg

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))  # the bundle, or the repo

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>alexandrite review</title>
<style>
:root{color-scheme:dark;--bg:#1e1e24;--panel:#2a2a32;--fg:#eee;--dim:#aaa;--bar:#3a3a44;--accent:#7bd;--hi:#556}
body.oled{--bg:#000;--panel:#0b0b0b;--fg:#ddd;--dim:#888;--bar:#1a1a1a;--hi:#333}
*{box-sizing:border-box}
body{font:15px system-ui;background:var(--bg);color:var(--fg);margin:0;padding:16px;display:flex;gap:16px;flex-wrap:wrap;justify-content:center}
.panel{background:var(--panel);padding:12px 14px;border-radius:10px}
#list{width:300px;max-height:calc(100vh - 32px);display:flex;flex-direction:column}
#games{overflow:auto;flex:1;margin-top:8px}
.g{padding:6px 8px;border-radius:6px;cursor:pointer;line-height:1.3}.g:hover{background:var(--bar)}.g.on{background:var(--hi)}
.g small{color:var(--dim)}.g .c{color:var(--dim);font-size:12px;float:right}.win{color:#8d6;font-weight:600}.g .win{font-size:13px}
#mid{width:min(84vmin,760px)}
#board{cursor:pointer}#board svg{width:100%;height:auto;display:block}
#side{width:330px}
input,select,button{font:inherit;padding:5px 9px;background:var(--bar);color:var(--fg);border:1px solid #555;border-radius:6px}
select,input{width:100%;margin:3px 0}
.nav{display:flex;gap:6px;margin:8px 0;flex-wrap:wrap}.nav button{flex:1}
#moves{max-height:300px;overflow:auto;line-height:1.8;font-size:14px}
#moves span{padding:1px 4px;border-radius:4px;cursor:pointer}#moves span.on{background:var(--accent);color:#000}
#moves b{color:var(--dim);font-weight:normal;margin-left:4px}
#line{color:var(--accent);font-size:14px;margin:6px 0}
.bar{background:var(--bar);height:8px;border-radius:4px;margin:2px 0 8px}.bar i{display:block;height:8px;border-radius:4px;background:var(--accent)}
.dim{color:var(--dim);font-size:13px}#eval{font-size:18px;margin:4px 0}
.r{font-style:normal;font-weight:700;font-size:12px;margin-left:2px}#grade{margin:8px 0;font-size:15px}#summary table{border-collapse:collapse;font-size:13px;width:100%;margin-top:6px}#summary td{padding:2px 4px}#summary td+td{text-align:right}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;border:1px solid #bbb;margin-right:6px;vertical-align:-1px}.sw.w{background:#fff}.sw.b{background:#000}
.player{display:flex;align-items:center;gap:8px;padding:6px 10px;margin:6px 0;border-radius:8px;background:var(--panel);font-size:16px}.player.move{outline:2px solid var(--accent)}.player .tag{color:var(--dim);font-size:13px;margin-left:auto}
</style>
<div id=list class=panel>
<b>Games</b>
<select id=coll onchange=fill()></select>
<input id=q placeholder="Filter, e.g. 2000 or stockfish" oninput=fill()>
<div id=games></div>
</div>
<div id=mid><div id=top class=player></div><div id=board></div><div id=bottom class=player></div>
<div class=nav><button onclick=go(0) title=Home>|&lt;</button><button onclick=go(at-1) title="Left arrow">&lt;</button>
<button onclick=go(at+1) title="Right arrow">&gt;</button><button onclick=go(path.length) title=End>&gt;|</button>
<button onclick=flip() title=F>Flip</button></div></div>
<div id=side class=panel>
<div id=head class=dim>Pick a game.</div>
<p id=status></p>
<div id=promo style="display:none">Promote to: <button onclick="play(pending+'q')">Q</button><button onclick="play(pending+'r')">R</button>
<button onclick="play(pending+'b')">B</button><button onclick="play(pending+'n')">N</button></div>
<div id=line></div>
<div id=moves></div>
<div id=mood></div>
<div id=engine style="display:none"><label><input type=checkbox id=eng style="width:auto" onchange=draw()> Stockfish evaluation</label>
<div id=eval></div>
<button id=ratebtn onclick=rateGame() style="width:100%;margin-top:6px">Rate every move with Stockfish</button></div>
<div id=grade></div><div id=summary></div>
<div class=nav><button onclick=copy(fen)>Copy FEN</button><button onclick=copy(game.pgn)>Copy PGN</button><button onclick=theme()>OLED</button></div>
<p class=dim>Click a piece and a square to try your own move. Arrow keys step, F flips.</p>
</div>
<script>
const $=id=>document.getElementById(id);
let games=[],game=null,main=[],path=[],at=0,white=true,sel=null,legal=[],pending=null,fen='',cur=-1;
try{if(localStorage.getItem('oled')=='1')document.body.classList.add('oled')}catch(e){}
function theme(){const on=document.body.classList.toggle('oled');try{localStorage.setItem('oled',on?'1':'0')}catch(e){}}
const get=async u=>(await fetch(u)).json();
function copy(t){navigator.clipboard&&navigator.clipboard.writeText(t)}
async function init(){
  const r=await get('/api/games');games=r.games;$('engine').style.display=r.engine?'block':'none';
  $('coll').innerHTML=[...new Set(games.map(g=>g.collection))].map(c=>`<option>${esc(c)}</option>`).join('');fill();
  const first=games.find(g=>g.collection==$('coll').value);first&&open_(first.id)}
function won(r,w,b){return r=='1-0'?`White wins: ${esc(w)}`:r=='0-1'?`Black wins: ${esc(b)}`:r=='1/2-1/2'?'Draw':'Unfinished'}
const GR={Brilliant:['!!','#1baca6'],Great:['!','#5c8bb0'],Best:['\u2605','#81b64c'],Excellent:['\u2713','#96bc4b'],
  Good:['\u00b7','#95af8a'],Inaccuracy:['?!','#f7c631'],Mistake:['?','#e58f2a'],Blunder:['??','#ca3431'],Forced:['\u25a1','#999']};
async function rateGame(){if(!game)return;const id=cur;$('ratebtn').disabled=true;$('ratebtn').textContent='Stockfish is rating every move...';
  const r=await get('/api/rate?id='+id);$('ratebtn').disabled=false;$('ratebtn').textContent='Rate every move with Stockfish';
  if(r.error){$('status').textContent=r.error;return}if(cur==id){game.rating=r;draw()}}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function fill(){const c=$('coll').value,q=$('q').value.toLowerCase();
  $('games').innerHTML=games.filter(g=>g.collection==c&&(g.white+' '+g.black+' '+g.file).toLowerCase().includes(q)).map(g=>
   `<div class="g${g.id==cur?' on':''}" onclick=open_(${g.id})><span class="sw w"></span>${g.result=='1-0'?'<b>'+esc(g.white)+'</b>':esc(g.white)}<span class=c>White</span><br><span class="sw b"></span>${g.result=='0-1'?'<b>'+esc(g.black)+'</b>':esc(g.black)}<span class=c>Black</span><br><span class=win>${won(g.result,g.white,g.black)}</span><br><small>${esc(g.result)} · ${g.plies} plies · ${esc(g.ending)}</small></div>`).join('')}
async function open_(id){cur=id;fill();game=await get('/api/game?id='+id);main=game.moves;path=main.slice();at=0;sel=null;
  const h=game.headers;$('head').innerHTML=`<span class="sw w"></span>White: <b>${esc(h.White)}</b><br><span class="sw b"></span>Black: <b>${esc(h.Black)}</b><br><span class=win>${won(h.Result,h.White,h.Black)}</span><br>${esc(h.Result)} · ${esc(h.Termination||'')}<br><span class=dim>${esc(game.file)}</span>`;
  draw()}
function diverge(){let i=0;while(i<path.length&&i<main.length&&path[i]==main[i])i++;return i}
function go(i){if(!game)return;at=Math.max(0,Math.min(path.length,i));sel=null;draw()}
function flip(){white=!white;draw()}
function backToGame(){const d=diverge();path=main.slice();at=d;draw()}
async function draw(){
  if(!game)return;
  const v=await get(`/api/pos?id=${cur}&moves=${path.join(',')}&at=${at}&flip=${white?0:1}&sel=${sel||''}&engine=${$('eng').checked?1:0}`);
  if(v.error){$('status').textContent=v.error;return}
  $('board').innerHTML=v.svg;legal=v.legal;fen=v.fen;$('status').textContent=v.status;
  const h=game.headers,toMove=fen.split(' ')[1],bar=c=>`<span class="sw ${c}"></span><b>${esc(c=='w'?h.White:h.Black)}</b><span class=tag>${(h.Result=='1-0'&&c=='w')||(h.Result=='0-1'&&c=='b')?'<span class=win>won</span> · ':''}${c=='w'?'White':'Black'}${toMove==c?' · to move':''}</span>`;
  $('top').innerHTML=bar(white?'b':'w');$('bottom').innerHTML=bar(white?'w':'b');
  $('top').classList.toggle('move',toMove==(white?'b':'w'));$('bottom').classList.toggle('move',toMove==(white?'w':'b'));
  const d=diverge();
  const R=game.rating&&game.rating.moves;
  $('moves').innerHTML=game.sans.map((s,i)=>(i%2==0?`<b>${i/2+1}.</b>`:'')+`<span class="${d>=i+1&&at==i+1?'on':''}" onclick="path=main.slice();go(${i+1})" title="${R?R[i].label:''}">${esc(s)}${R?`<i class=r style="color:${GR[R[i].label][1]}">${GR[R[i].label][0]}</i>`:''}</span>`).join(' ');
  $('ratebtn').style.display=R?'none':'';
  const g=R&&d>=at&&at>0?R[at-1]:null,ok=g&&['Brilliant','Great','Best','Forced'].includes(g.label);
  $('grade').innerHTML=g?`${Math.ceil(at/2)}${at%2?'.':'...'} ${esc(game.sans[at-1])} is <b style="color:${GR[g.label][1]}">${GR[g.label][0]} ${g.label}</b>`+
    (ok?'':`<br><span class=dim>Gave away ${g.loss} points of winning chance. Stockfish's best was ${esc(g.best)}.</span>`):'';
  const S=game.rating&&game.rating.summary;
  $('summary').innerHTML=S?`<table><tr><td></td><td>White</td><td>Black</td></tr>`+
    Object.keys(GR).map(k=>`<tr><td style="color:${GR[k][1]}">${GR[k][0]} ${k}</td><td>${S.white.counts[k]}</td><td>${S.black.counts[k]}</td></tr>`).join('')+
    `<tr><td>Average loss per move</td><td>${S.white.loss}</td><td>${S.black.loss}</td></tr></table>`:'';
  $('line').innerHTML=d<path.length?`Your line from move ${Math.floor(d/2)+1}: ${v.sans.slice(d).map((s,j)=>`<u style=cursor:pointer onclick=go(${d+j+1})>${at==d+j+1?'<b>'+esc(s)+'</b>':esc(s)}</u>`).join(' ')} <button onclick=backToGame()>Back to the game</button>`:'';
  const c=d>=at&&at>0?game.comments[at-1]:'';const m=c&&c.match(/conf ([+-]?[\\d.]+) nerv ([\\d.]+) risk ([\\d.]+) resp ([\\d.]+)/);
  $('mood').innerHTML=m?`<p class=dim>Mood of the side that just moved</p>`+[['confidence',m[1],-1],['nervousness',m[2],0],['risk',m[3],0],['respect',m[4],0]].map(([k,x,lo])=>
    `${k}: ${(+x).toFixed(2)}<div class=bar><i style="width:${((+x-lo)/(1-lo)*100).toFixed(0)}%"></i></div>`).join(''):(c?`<p class=dim>${esc(c)}</p>`:'');
  $('eval').innerHTML=v.eval?`${esc(v.eval.score)} <span class=dim>(White's view, depth ${v.eval.depth}) best ${esc(v.eval.best)}</span>`:'';
  const on=$('moves').querySelector('.on');on&&on.scrollIntoView({block:'nearest'})}
async function play(uci){sel=null;pending=null;$('promo').style.display='none';
  if(at<path.length&&path[at]==uci){at++;return draw()}
  path=path.slice(0,at).concat([uci]);at++;draw()}
$('board').onclick=e=>{
  const svg=$('board').firstElementChild;if(!svg||!game)return;
  const r=svg.getBoundingClientRect(),W=svg.viewBox.baseVal.width,m=(W-360)/2/W;
  const f=Math.floor(((e.clientX-r.left)/r.width-m)/(1-2*m)*8),k=Math.floor(((e.clientY-r.top)/r.height-m)/(1-2*m)*8);
  if(f<0||f>7||k<0||k>7)return;
  const sq='abcdefgh'[white?f:7-f]+(white?8-k:k+1);
  if(sel&&legal.includes(sel+sq+'q')){pending=sel+sq;$('promo').style.display='block';return}
  if(sel&&legal.includes(sel+sq))return play(sel+sq);
  sel=legal.some(u=>u.startsWith(sq))?sq:null;draw()};
document.onkeydown=e=>{if(e.target.tagName=='INPUT')return;
  if(e.key=='ArrowLeft')go(at-1);else if(e.key=='ArrowRight')go(at+1);else if(e.key=='Home')go(0);
  else if(e.key=='End')go(path.length);else if(e.key=='f')flip();else return;e.preventDefault()};
init();
</script>"""


def collections(extra=()):
    """[(name, [pgn files])]: the folders under matches/ (the games against Stockfish), then the band
    matches in matches/ itself, then each extra path."""
    out, base = [], ROOT / "matches"
    for folder in [*sorted(p for p in base.rglob("*") if p.is_dir()), base] if base.is_dir() else []:  # newest sets first
        files = sorted(folder.glob("*.pgn"))
        if files:
            out.append((_title(folder), files))
    for p in map(Path, extra):
        files = sorted(p.rglob("*.pgn")) if p.is_dir() else [p]
        if files:
            out.append((p.name, files))
    return out


def _title(folder):
    """A folder's name from the heading of its results.md, else the folder name."""
    md = folder / "results.md"
    if md.is_file():
        for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    return folder.name


def load(extra=()):
    games = []
    for name, files in collections(extra):
        for path in files:
            with path.open(encoding="utf-8", errors="replace") as f:
                while (g := chess.pgn.read_game(f)) is not None:
                    board = g.board()
                    moves, sans, comments = [], [], []
                    for node in g.mainline():
                        sans.append(board.san(node.move))
                        moves.append(node.move.uci())
                        comments.append(node.comment.strip())
                        board.push(node.move)
                    games.append({"id": len(games), "collection": name, "file": path.name, "pgn": str(g),
                                  "headers": dict(g.headers), "start": g.board().fen(),
                                  "moves": moves, "sans": sans, "comments": comments})
    return games


def find_stockfish():
    beside = sorted(Path(sys.executable).parent.glob("stockfish*")) if getattr(sys, "frozen", False) else []
    bundled = ROOT / "stockfish" / ("stockfish.exe" if sys.platform == "win32" else "stockfish")  # the desktop app
    for p in (os.environ.get("STOCKFISH"), bundled, shutil.which("stockfish"), *beside,
              ROOT / ".engines/stockfish/stockfish-linux-x86-64-universal"):
        if p and Path(p).is_file():
            return str(p)
    return None


class Engine:
    """One Stockfish, opened the first time it's asked for and shared behind a lock."""

    def __init__(self, path):
        self.path, self.sf, self.lock = path, None, threading.Lock()

    def evaluate(self, board):
        with self.lock:
            if self.sf is None:
                self.sf = chess.engine.SimpleEngine.popen_uci(self.path)
            info = self.sf.analyse(board, chess.engine.Limit(time=0.4))
        score = info["score"].white()
        best = info.get("pv", [None])[0]
        text = f"#{score.mate()}" if score.is_mate() else f"{score.score() / 100:+.2f}"
        return {"score": text, "depth": info.get("depth", 0),
                "best": board.san(best) if best else "-"}, best

    def rate(self, game, depth=14):
        with self.lock:
            if self.sf is None:
                self.sf = chess.engine.SimpleEngine.popen_uci(self.path)
            return rate(game, lambda b: self.sf.analyse(b, chess.engine.Limit(depth=depth), multipv=2))

    def close(self):
        if self.sf:
            self.sf.quit()


VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
# Win chance given away, in points out of 100. 10, 20 and 30 are Lichess's lines, the same ones judge.py uses.
GRADES = ((30, "Blunder"), (20, "Mistake"), (10, "Inaccuracy"), (2.5, "Good"), (0, "Excellent"))
ORDER = ["Brilliant", "Great", "Best", "Excellent", "Good", "Inaccuracy", "Mistake", "Blunder", "Forced"]


def win_pct(cp):
    """Lichess's win% curve, as in judge.py (copied so this tool builds without the engine)."""
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def sacrifice(board, move):
    """Does `move` leave the piece it moved where the opponent wins material by taking it?"""
    after = board.copy(stack=False)
    after.push(move)
    piece = after.piece_at(move.to_square)
    if piece.piece_type in (chess.PAWN, chess.KING):
        return False
    taken = board.piece_at(move.to_square)
    if VALUE[piece.piece_type] - (VALUE[taken.piece_type] if taken else 0) < 2:
        return False
    attackers = after.attackers(not piece.color, move.to_square)
    if not attackers:
        return False
    cheapest = min(VALUE[after.piece_type_at(sq)] for sq in attackers)
    return cheapest < VALUE[piece.piece_type] or not after.attackers(piece.color, move.to_square)


def grade(loss, best, forced=False, brilliant=False, only=False):
    """One label for a move. `best`: Stockfish's top move or as good. `only`: every other move was far
    worse. `brilliant`: a good move that gives up material on purpose."""
    if forced:
        return "Forced"
    if loss < 2.5 and brilliant:
        return "Brilliant"
    if loss < 2.5 and only:
        return "Great"
    if best:
        return "Best"
    return next(name for floor, name in GRADES if loss >= floor)


def judge(b, move, here, there):
    """Label one move. `here` and `there` are Stockfish's two best lines before and after it
    (`there` is unused when the move ends the game)."""
    win = lambda info, board: win_pct(info["score"].pov(board.turn).score(mate_score=10_000))  # side to move
    nxt = b.copy(stack=False)
    nxt.push(move)
    top = here[0]
    before = win(top, b)
    after = 100.0 if nxt.is_checkmate() else 50.0 if nxt.is_game_over() else 100 - win(there[0], nxt)
    loss = max(0.0, before - after)
    best_move = top["pv"][0] if top.get("pv") else move
    only = len(here) > 1 and before - win(here[1], b) >= 20 and before < 90
    label = grade(loss, move == best_move or loss < 0.5, b.legal_moves.count() == 1,
                  sacrifice(b, move) and before < 90 and after >= 30, only)
    return {"label": label, "loss": round(loss, 1), "best": b.san(best_move), "best_uci": best_move.uci(),
            "win": round(after if b.turn == chess.WHITE else 100 - after, 1),  # White's chance after the move
            "accuracy": round(max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * loss) - 3.1669)), 1)}


def rate(game, analyse):
    """Label every move of a game. `analyse(board)` returns Stockfish's two best lines for a position."""
    boards, board = [], chess.Board(game["start"])
    for uci in game["moves"]:
        boards.append(board.copy(stack=False))
        board.push(chess.Move.from_uci(uci))
    boards.append(board)
    lines = [None if b.is_game_over() else analyse(b) for b in boards]
    out = [judge(boards[i], chess.Move.from_uci(uci), lines[i], lines[i + 1]) for i, uci in enumerate(game["moves"])]
    summary = {}
    for side, idx in (("white", 0), ("black", 1)):
        mine = out[idx::2]
        summary[side] = {"counts": {k: sum(m["label"] == k for m in mine) for k in ORDER},
                         "loss": round(sum(m["loss"] for m in mine) / len(mine), 1) if mine else 0.0}
    return {"moves": out, "summary": summary}


def position(game, moves, at, flip, sel, engine=None):
    board = chess.Board(game["start"])
    sans = []
    for uci in moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"illegal move {uci}")
        sans.append(board.san(move))
        board.push(move)
    while len(board.move_stack) > at:
        board.pop()
    legal = [m.uci() for m in board.legal_moves]
    targets = chess.SquareSet(chess.parse_square(u[2:4]) for u in legal if sel and u[:2] == sel)
    out = {"legal": legal, "fen": board.fen(), "sans": sans, "eval": None}
    arrows = []
    if engine and not board.is_game_over():
        out["eval"], best = engine.evaluate(board)
        arrows = [chess.svg.Arrow(best.from_square, best.to_square, color="#7bd")] if best else []
    over = board.outcome(claim_draw=True)
    side = "White" if board.turn else "Black"
    out["status"] = (f"Game over: {over.result()} ({over.termination.name.lower().replace('_', ' ')})" if over
                     else ("Check. " if board.is_check() else "") + f"{side} to move")
    out["svg"] = chess.svg.board(
        board, orientation=not flip, size=760, squares=targets, arrows=arrows,
        lastmove=board.peek() if board.move_stack else None, check=board.king(board.turn) if board.is_check() else None,
        fill={chess.parse_square(sel): "#cdd16a99"} if sel else {},
    )
    return out


def make_handler(games, engine):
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
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/":
                    return self.send(PAGE, "text/html; charset=utf-8")
                if url.path == "/api/games":
                    keys = ("id", "collection", "file")
                    return self.send(json.dumps({"engine": engine is not None, "games": [
                        {**{k: g[k] for k in keys}, "white": g["headers"].get("White", "?"),
                         "black": g["headers"].get("Black", "?"), "result": g["headers"].get("Result", "*"),
                         "ending": g["headers"].get("Termination", ""), "plies": len(g["moves"])} for g in games]}))
                game = games[int(q.get("id", -1))] if 0 <= int(q.get("id", -1)) < len(games) else None
                if game is None:
                    raise ValueError("no such game")
                if url.path == "/api/game":
                    keys = ("headers", "moves", "sans", "comments", "pgn", "file")
                    return self.send(json.dumps({**{k: game[k] for k in keys}, "rating": game.get("rating")}))
                if url.path == "/api/rate":
                    if engine is None:
                        raise ValueError("Stockfish isn't available")
                    if "rating" not in game:
                        game["rating"] = engine.rate(game)
                    return self.send(json.dumps(game["rating"]))
                if url.path == "/api/pos":
                    moves = [m for m in q.get("moves", "").split(",") if m]
                    sel = q.get("sel") or None
                    if sel and sel not in chess.SQUARE_NAMES:
                        raise ValueError("bad square")
                    use = engine if q.get("engine") == "1" else None
                    return self.send(json.dumps(position(game, moves, int(q.get("at", 0)), q.get("flip") == "1", sel, use)))
            except (ValueError, IndexError) as e:
                return self.send(json.dumps({"error": str(e)}), code=400)
            self.send("not found", "text/plain", 404)

        def log_message(self, *a):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Review saved games on an analysis board in your browser.")
    ap.add_argument("paths", nargs="*", help="extra PGN files or folders, each shown as its own collection")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    games = load(a.paths)
    sf = find_stockfish()
    engine = Engine(sf) if sf else None
    server = None
    for port in range(a.port, a.port + 20):  # the next free port if this one is taken
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(games, engine))
            break
        except OSError:
            continue
    if server is None:
        sys.exit(f"no free port from {a.port} to {a.port + 19}")
    url = f"http://localhost:{server.server_port}"
    names = sorted({g["collection"] for g in games})
    print(f"{len(games)} games in {len(names)} collections ({', '.join(names)})")
    print(f"Stockfish evaluation: {'on, ' + sf if sf else 'off (set STOCKFISH, or put stockfish on the PATH or next to this program)'}")
    print(f"Review board at {url} (Ctrl+C to stop)")
    if not a.no_browser:
        import webbrowser
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if engine:
            engine.close()


if __name__ == "__main__":
    main()
