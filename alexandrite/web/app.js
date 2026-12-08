"use strict";
const $ = id => document.getElementById(id);
const FILES = "abcdefgh";
const SYMBOL = {Brilliant: "!!", Great: "!", Best: "★", Excellent: "✓", Good: "✓", Inaccuracy: "?!", Mistake: "?", Blunder: "??", Forced: "□"};
const PRESETS = [["Beginner", 400], ["Casual", 800], ["Club", 1200], ["Strong", 1600], ["Expert", 2000], ["Master", 2400]];
const MOOD = {confidence: [-1, 1], nervousness: [0, 1], risk: [0, 1], respect: [0, 1]};
const VAL = {p: 1, n: 3, b: 3, r: 5, q: 9}, FULL = {p: 8, n: 2, b: 2, r: 2, q: 1};

let S = null;          // the last state from the server
let PIECES = {};       // piece symbol -> image URL
let view = null;       // the ply shown while looking back, null for the live position
let sel = null, drag = null, busy = false, watching = false, run = 0, flipped = false, hover = null;
let pen = null;             // a right-drag arrow being drawn: {from, to}
const drawn = new Map();    // your arrows, per position, so stepping back to a move shows the ones you drew there
let prefs = {};
try { prefs = JSON.parse(localStorage.getItem("alexandrite") || "{}"); } catch {}
const save = () => { try { localStorage.setItem("alexandrite", JSON.stringify(prefs)); } catch {} };
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function api(path, body) {
  const r = await fetch(path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.hidden = true, 3500);
}

// ---- what to show -------------------------------------------------------------

const rated = () => S.stockfish && (prefs.live !== false || S.status === "over");
const white = () => (S.you === "white") !== flipped;   // White at the bottom
const ply = () => view === null ? S.moves.length : view;
const fenAt = k => k === 0 ? S.start_fen : S.moves[k - 1].fen;
const badge = label => `<span class="badge" style="background:var(--${label})" title="${label}">${SYMBOL[label]}</span>`;

function parse(fen) {
  const out = {};
  fen.split(" ")[0].split("/").forEach((row, i) => {
    let f = 0;
    for (const c of row) {
      if (/\d/.test(c)) f += +c;
      else out[FILES[f++] + (8 - i)] = c;
    }
  });
  return out;
}

function feeling() {
  const m = S.mood[S.mood.length - 1], b = S.base;
  if (!m) return "calm";
  if (m.confidence < -0.35) return "shaken";
  if (m.nervousness - b.nervousness > 0.2) return "nervous";
  if (m.risk - b.risk > 0.2) return "taking risks";
  if (m.confidence > 0.35) return "confident";
  if (b.respect - m.respect > 0.2) return "careless";
  return "calm";
}

// ---- drawing ------------------------------------------------------------------

function render() {
  if (!S) return;
  drawBoard();
  players();
  evalBar();
  moveList();
  coach();
  moodCharts();
  const playing = S.status === "playing";
  $("status").textContent = statusText();
  $("takeback").disabled = !S.can_takeback || busy || watching;
  $("resign").disabled = !playing || S.opponent !== "you" || busy;
  $("pause").hidden = S.opponent !== "stockfish" || !playing;
  $("pause").textContent = watching ? "Pause" : "Resume";
  $("reviewbtn").hidden = S.status !== "over";
  $("savepgn").disabled = !S.moves.length;
  $("evaltoggle").textContent = prefs.eval === false ? "Show eval bar" : "Hide eval bar";
  $("nosf").hidden = S.stockfish;
  $("prev").disabled = $("first").disabled = ply() === 0;
  $("next").disabled = $("last").disabled = view === null;
}

function statusText() {
  if (S.status === "setup") return "";
  if (S.status === "over") return S.result === "1/2-1/2" ? "Draw" : "Game over";
  if (view !== null) return "Looking back";
  if (S.bot_turn) return "Alexandrite is thinking";
  if (S.opponent === "stockfish") return "Stockfish is thinking";
  return S.check ? "Check! Your move" : "Your move";
}

function drawBoard() {
  const pos = parse(fenAt(ply())), last = S.moves[ply() - 1], w = white(), live = view === null;
  const targets = sel ? S.legal.filter(m => m.startsWith(sel)).map(m => m.slice(2, 4)) : [];
  const board = $("board");
  board.innerHTML = "";
  for (let r = 0; r < 8; r++) for (let f = 0; f < 8; f++) {
    const file = w ? f : 7 - f, rank = w ? 8 - r : r + 1, sq = FILES[file] + rank;
    const d = document.createElement("div");
    d.className = "sq " + ((file + rank) % 2 ? "d" : "l");
    d.dataset.sq = sq;
    if (last && (last.uci.slice(0, 2) === sq || last.uci.slice(2, 4) === sq)) d.classList.add("last");
    if (sq === sel) d.classList.add("sel");
    if (live && S.check === sq) d.classList.add("check");
    if (targets.includes(sq)) d.classList.add(pos[sq] ? "ring" : "dot");
    if (pos[sq]) {
      const img = new Image();
      img.src = PIECES[pos[sq]];
      img.alt = pos[sq];
      img.draggable = false;
      d.append(img);
    }
    if (r === 7) d.insertAdjacentHTML("beforeend", `<span class="co f">${FILES[file]}</span>`);
    if (f === 0) d.insertAdjacentHTML("beforeend", `<span class="co r">${rank}</span>`);
    if (last && last.rating && rated() && last.uci.slice(2, 4) === sq) d.insertAdjacentHTML("beforeend", badge(last.rating.label));
    board.append(d);
  }
  arrows();
}

function xy(sq) {
  const f = FILES.indexOf(sq[0]), r = +sq[1], w = white();
  return [(w ? f : 7 - f) + 0.5, (w ? 8 - r : r - 1) + 0.5];
}

const spot = () => fenAt(ply()).split(" ").slice(0, 2).join(" ");  // the position, ignoring move counters

function arrows() {
  const list = [], m = S.moves[ply() - 1];
  // Stockfish's best move, after a move of yours that wasn't it
  if (m && m.rating && rated() && m.rating.best_uci !== m.uci && !(view === null && m.by !== "you") &&
      !["Best", "Brilliant", "Great", "Forced"].includes(m.rating.label)) list.push([m.rating.best_uci, "rgba(76,175,80,.85)"]);
  for (const a of drawn.get(spot()) || []) list.push([a, "rgba(255,170,0,.85)"]);
  if (pen && pen.to !== pen.from) list.push([pen.from + pen.to, "rgba(255,170,0,.55)"]);
  $("arrows").innerHTML = list.map(([uci, c]) => {
    const [x1, y1] = xy(uci.slice(0, 2)), [x2, y2] = xy(uci.slice(2, 4));
    const len = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / len, uy = (y2 - y1) / len;
    const ex = x2 - ux * 0.38, ey = y2 - uy * 0.38;
    return `<line x1="${x1}" y1="${y1}" x2="${ex}" y2="${ey}" stroke="${c}" stroke-width=".17" stroke-linecap="round"/>
      <polygon points="${x2},${y2} ${ex - uy * 0.3},${ey + ux * 0.3} ${ex + uy * 0.3},${ey - ux * 0.3}" fill="${c}"/>`;
  }).join("");
}

function players() {
  const pos = parse(fenAt(ply())), count = {w: {}, b: {}};
  for (const s of Object.values(pos)) {
    const side = s === s.toUpperCase() ? "w" : "b", t = s.toLowerCase();
    count[side][t] = (count[side][t] || 0) + 1;
  }
  const score = side => Object.keys(VAL).reduce((a, t) => a + VAL[t] * (count[side][t] || 0), 0);
  const botSide = S.you === "white" ? "b" : "w";
  const turn = S.status === "playing" && view === null ? S.turn[0] : null;
  const bar = side => {
    const isBot = side === botSide, other = side === "w" ? "b" : "w";
    const name = isBot ? "Alexandrite" : S.opponent === "stockfish" ? "Stockfish" : "You";
    const rating = isBot ? S.elo : S.opponent === "stockfish" ? (S.sf_elo || "full strength") : S.me;
    const took = Object.keys(FULL).flatMap(t => Array(Math.max(0, FULL[t] - (count[other][t] || 0)))
      .fill(PIECES[other === "w" ? t.toUpperCase() : t]));
    const lead = score(side) - score(other);
    const thinking = busy && turn === side ? `<span class="thinking">thinking...</span>` : "";
    return `<div class="avatar ${isBot ? "bot" : "you"}">${name[0]}</div>
      <span class="name">${name}</span>${rating ? `<span class="rating">${rating}</span>` : ""}
      ${isBot && S.status !== "setup" ? `<span class="feel" title="From the bot's mood">${feeling()}</span>` : ""}${thinking}
      <span class="captured">${took.map(src => `<img src="${src}" alt="">`).join("")}${lead > 0 ? `<b>+${lead}</b>` : ""}</span>`;
  };
  const top = white() ? "b" : "w", bottom = top === "w" ? "b" : "w";
  $("top").innerHTML = bar(top);
  $("bottom").innerHTML = bar(bottom);
  $("top").classList.toggle("turn", turn === top);
  $("bottom").classList.toggle("turn", turn === bottom);
}

function evalBar() {
  const bar = $("evalbar"), m = S.moves[ply() - 1];
  const win = view === null ? S.eval && S.eval.win : m && m.rating ? m.rating.win : 50;
  bar.hidden = prefs.eval === false || !rated() || win == null || S.status === "setup";
  bar.style.height = $("board").offsetHeight + "px";
  const fill = $("evalfill"), text = $("evaltext"), w = white();
  fill.style.height = win + "%";
  fill.style.bottom = w ? "0" : "auto";
  fill.style.top = w ? "auto" : "0";
  text.textContent = view === null && S.eval ? S.eval.text.replace(/^\+/, "") : "";
  const whiteAhead = win >= 50;
  text.style.bottom = whiteAhead === w ? "4px" : "auto";
  text.style.top = whiteAhead === w ? "auto" : "4px";
  text.style.color = whiteAhead ? "#555" : "#ddd";
}

function moveList() {
  const box = $("moves"), k = ply();
  const cell = i => {
    const m = S.moves[i];
    return `<span class="mv${i + 1 === k && view !== null ? " on" : ""}" data-ply="${i + 1}">${m.rating && rated() ? badge(m.rating.label) : ""}${m.san}</span>`;
  };
  // a loaded game can start at any move number, with Black to move
  const [, turn, , , , first] = S.start_fen.split(" "), skip = turn === "b" ? 1 : 0;
  let html = "";
  for (let i = -skip; S.moves.length && i < S.moves.length; i += 2)
    html += `<div class="mrow"><span class="n">${+first + (i + skip) / 2}.</span>${i < 0 ? "<span>...</span>" : cell(i)}${i + 1 < S.moves.length ? cell(i + 1) : "<span></span>"}</div>`;
  box.innerHTML = html || `<p class="note" style="padding:8px">Your moves and the bot's show up here.</p>`;
  (box.querySelector(".mv.on") || box.lastElementChild)?.scrollIntoView({block: "nearest"});
}

function coach() {
  // looking back: the move shown; live: your latest move, which stays up while the bot replies
  const m = view === null ? S.moves.findLast(x => x.by === "you") : S.moves[ply() - 1], el = $("coach");
  if (!m || !m.rating || !rated()) { el.innerHTML = ""; return; }
  const r = m.rating, san = `<b>${m.san}</b>`, best = `Best was <b>${r.best_san}</b>.`;
  const who = m.by === "bot" ? "Alexandrite's " : S.opponent === "stockfish" ? "Stockfish's " : "";
  const text = {
    Brilliant: `${who}${san} is brilliant: a sacrifice that works.`,
    Great: `${who}${san} is a great find, the only good move here.`,
    Best: `${who}${san} is the best move.`,
    Forced: `${who}${san} was the only legal move.`,
    Excellent: `${who}${san} is excellent. ${best}`,
    Good: `${who}${san} is a good move. ${best}`,
    Inaccuracy: `${who}${san} is an inaccuracy. ${best}`,
    Mistake: `${who}${san} is a mistake. ${best}`,
    Blunder: `${who}${san} is a blunder. ${best}`,
  }[r.label];
  el.innerHTML = badge(r.label) + `<span>${text}</span>`;
}

function moodCharts() {
  const T = S.mood, el = $("mood");
  if (!T.length) { el.innerHTML = ""; return; }
  const W = 300, H = 44, P = 4, i = hover ?? T.length - 1, pt = T[i];
  const px = j => T.length < 2 ? W / 2 : P + j * (W - 2 * P) / (T.length - 1);
  el.innerHTML = `<div class="tip">${hover === null ? "Now" : "After " + pt.label}</div>` +
    Object.entries(MOOD).map(([k, [lo, hi]]) => {
      const y = v => (P + (hi - v) / (hi - lo) * (H - 2 * P)).toFixed(1);
      const d = T.map((p, j) => (j ? "L" : "M") + px(j).toFixed(1) + "," + y(p[k])).join("");
      return `<div class="row"><span>${k[0].toUpperCase() + k.slice(1)} (${lo} to ${hi})</span><b>${pt[k].toFixed(2)}</b></div>
        <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${k} over the game">
        <rect class="frame" width="${W}" height="${H}" rx="4"/><line class="base" x1="0" x2="${W}" y1="${y(S.base[k])}" y2="${y(S.base[k])}"/>
        <path class="line" d="${d}" vector-effect="non-scaling-stroke"/><circle class="dotm" cx="${px(i)}" cy="${y(pt[k])}" r="3.5"/></svg>`;
    }).join("");
}

$("mood").addEventListener("mousemove", e => {
  const svg = $("mood").querySelector("svg"), T = S && S.mood;
  if (!svg || !T || !T.length) return;
  const r = svg.getBoundingClientRect(), W = 300, P = 4;
  const j = Math.max(0, Math.min(T.length - 1, Math.round(((e.clientX - r.left) / r.width * W - P) / (W - 2 * P) * (T.length - 1))));
  if (j !== hover) { hover = j; moodCharts(); }
});
$("mood").addEventListener("mouseleave", () => { hover = null; moodCharts(); });

// ---- playing ------------------------------------------------------------------

function show(state) {
  const wasOver = S && S.status === "over", grew = !S || state.moves.length !== S.moves.length;
  S = state;
  if (grew) view = null;
  if (S.status === "over") watching = false;
  render();
  if (S.status === "over" && !wasOver) setTimeout(openReview, 700);
}

const canMove = () => S && view === null && S.your_turn && S.opponent === "you" && !busy;

async function play(uci) {
  sel = null;
  busy = true;
  try {
    show(await api("/api/move", {uci}));
  } catch (e) {
    busy = false;
    toast(e.message);
    return render();
  }
  await botTurn();
}

async function botTurn() {
  if (!S.bot_turn) { busy = false; return render(); }
  busy = true;
  render();
  try { show(await api("/api/bot", {})); } catch (e) { toast(e.message); }
  busy = false;
  render();
}

async function watch(g) {
  while (g === run && watching && S.status === "playing") {
    await sleep(400);
    if (g !== run || !watching) return;
    busy = true;
    render();
    try {
      const s = await api(S.bot_turn ? "/api/bot" : "/api/step", {});
      if (g === run) show(s);
    } catch (e) {
      toast(e.message);
      watching = false;
    }
    busy = false;
    render();
  }
}

function tryMove(from, to) {
  if (S.legal.includes(from + to + "q")) return promote(from, to);
  play(from + to);
}

function promote(from, to) {
  const box = $("promo"), sq = $("board").querySelector(`[data-sq="${to}"]`).getBoundingClientRect();
  const mine = S.you === "white";
  box.innerHTML = "qrbn".split("").map(p =>
    `<button data-p="${p}" title="${{q: "Queen", r: "Rook", b: "Bishop", n: "Knight"}[p]}"><img src="${PIECES[mine ? p.toUpperCase() : p]}" alt="${p}"></button>`).join("");
  box.style.left = sq.left + "px";
  box.style.top = Math.min(sq.top, innerHeight - 260) + "px";
  box.hidden = false;
  box.onclick = e => {
    const p = e.target.closest("button")?.dataset.p;
    box.hidden = true;
    if (p) play(from + to + p);
  };
}

function goTo(k) {
  view = k >= S.moves.length ? null : Math.max(0, k);
  sel = null;
  render();
}

const board = $("board");
board.addEventListener("contextmenu", e => e.preventDefault());
board.addEventListener("pointerdown", e => {
  const el = e.target.closest(".sq");
  if (e.button === 2) {  // right button: start drawing an arrow, on any turn and while looking back
    if (el) { pen = {from: el.dataset.sq, to: el.dataset.sq}; board.setPointerCapture(e.pointerId); }
    return;
  }
  if (drawn.delete(spot())) arrows();  // a left click clears your arrows
  $("promo").hidden = true;
  if (!el || !canMove()) return;
  const sq = el.dataset.sq;
  if (sel && sel !== sq && S.legal.some(m => m.startsWith(sel + sq))) return tryMove(sel, sq);
  if (!S.legal.some(m => m.startsWith(sq))) { sel = null; return drawBoard(); }
  sel = sq;
  drawBoard();
  const img = board.querySelector(`[data-sq="${sq}"] img`), size = el.getBoundingClientRect().width;
  const ghost = img.cloneNode();
  ghost.className = "ghost";
  ghost.style.width = ghost.style.height = size + "px";
  document.body.append(ghost);
  img.style.opacity = 0.3;
  drag = {ghost, size, from: sq};
  moveGhost(e);
  board.setPointerCapture(e.pointerId);
});

function moveGhost(e) {
  if (!drag) return;
  drag.ghost.style.left = e.clientX - drag.size / 2 + "px";
  drag.ghost.style.top = e.clientY - drag.size / 2 + "px";
}
const squareAt = e => document.elementFromPoint(e.clientX, e.clientY)?.closest(".sq")?.dataset.sq;
board.addEventListener("pointermove", e => {
  moveGhost(e);
  const to = pen && squareAt(e);
  if (to && to !== pen.to) { pen.to = to; arrows(); }
});
board.addEventListener("pointerup", e => {
  if (pen && e.button === 2) {  // drawing the same arrow again takes it away
    const a = pen.from + pen.to, list = drawn.get(spot()) || [];
    if (pen.to !== pen.from) drawn.set(spot(), list.includes(a) ? list.filter(x => x !== a) : [...list, a]);
    pen = null;
    return arrows();
  }
  if (!drag) return;
  const {ghost, from} = drag;
  drag = null;
  ghost.remove();
  const to = squareAt(e);
  if (to && to !== from && S.legal.some(m => m.startsWith(from + to))) tryMove(from, to);
  else drawBoard();  // dropped back: the piece stays selected for click-to-move
});

$("moves").addEventListener("click", e => {
  const k = e.target.closest(".mv")?.dataset.ply;
  if (k) goTo(+k);
});
$("first").onclick = () => goTo(0);
$("prev").onclick = () => goTo(ply() - 1);
$("next").onclick = () => goTo(ply() + 1);
$("last").onclick = () => goTo(S.moves.length);
document.addEventListener("keydown", e => {
  if (!S || !$("setup").hidden || e.target.tagName === "INPUT") return;
  if (e.key === "ArrowLeft") goTo(ply() - 1);
  else if (e.key === "ArrowRight") goTo(ply() + 1);
  else if (e.key === "Escape") { sel = null; $("promo").hidden = true; drawBoard(); }
});

$("takeback").onclick = async () => {
  try { show(await api("/api/takeback", {})); } catch (e) { toast(e.message); }
};
$("resign").onclick = async () => {
  if (confirm("Resign this game?")) {
    try { show(await api("/api/resign", {})); } catch (e) { toast(e.message); }
  }
};
$("pause").onclick = () => {
  watching = !watching;
  run++;
  render();
  if (watching) watch(run);
};
$("flip").onclick = () => { flipped = !flipped; render(); };
$("evaltoggle").onclick = () => { prefs.eval = prefs.eval === false; save(); render(); };
$("newgame").onclick = $("again").onclick = () => { $("over").hidden = true; openSetup(); };
$("reviewbtn").onclick = openReview;
$("savepgn").onclick = () => Object.assign(document.createElement("a"), {href: "/api/pgn", download: "alexandrite.pgn"}).click();
$("toboard").onclick = () => { $("over").hidden = true; goTo(0); };
addEventListener("resize", () => S && evalBar());

// ---- start screen -------------------------------------------------------------

function openSetup() {
  const p = {elo: 1200, color: "white", opponent: "you", live: true, ...prefs};
  if (S && S.status === "setup") { p.elo = prefs.elo ?? S.elo; p.me = prefs.me ?? S.me; }
  $("elo").value = p.elo;
  $("me").value = p.me ?? "";
  $("sfelo").value = p.sf_elo ?? "";
  $("live").checked = p.live !== false;
  pick("color", p.color);
  pick("opponent", p.opponent);
  $("importbox").open = false;
  $("pgn").value = $("pgnfile").value = "";
  $("cancel").hidden = !S || S.status === "setup";
  syncElo();
  $("setup").hidden = false;
}

function pick(id, value) {
  for (const b of $(id).children) b.classList.toggle("on", b.dataset.v === value);
  if (id === "opponent") $("sfrow").hidden = value !== "stockfish";
}
const picked = id => [...$(id).children].find(b => b.classList.contains("on")).dataset.v;
for (const id of ["color", "opponent"]) $(id).onclick = e => e.target.dataset.v && pick(id, e.target.dataset.v);

$("presets").innerHTML = PRESETS.map(([name, elo]) => `<button type="button" data-elo="${elo}">${name} ${elo}</button>`).join("");
$("presets").onclick = e => {
  const elo = e.target.dataset.elo;
  if (elo) { $("elo").value = elo; syncElo(); }
};
function syncElo() {
  $("elovalue").textContent = $("elo").value;
  for (const b of $("presets").children) b.classList.toggle("on", b.dataset.elo === $("elo").value);
}
$("elo").oninput = syncElo;
$("cancel").onclick = () => $("setup").hidden = true;

// a new game from the setup screen's choices: /api/new, or /api/import with a PGN
async function start(path, extra) {
  const num = id => $(id).value === "" ? null : +$(id).value;
  Object.assign(prefs, {elo: +$("elo").value, me: num("me"), sf_elo: num("sfelo"), color: picked("color"),
                        opponent: picked("opponent"), live: $("live").checked});
  save();
  try {
    const s = await api(path, {elo: prefs.elo, me: prefs.me, color: prefs.color, opponent: prefs.opponent, sf_elo: prefs.sf_elo, ...extra});
    $("setup").hidden = true;
    run++;
    watching = prefs.opponent === "stockfish";
    busy = false;
    sel = null;
    flipped = false;
    S = null;
    drawn.clear();
    show(s);
    if (watching) watch(run);
    else if (S.bot_turn) botTurn();
  } catch (err) {
    toast(err.message);
  }
}
$("setupform").onsubmit = e => { e.preventDefault(); start("/api/new"); };

$("pgnfile").onchange = async e => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.size > 90_000) return toast("That file is too big. Load one game at a time.");
  $("pgn").value = await file.text();
};
$("import").onclick = async () => {
  const b = $("import"), pgn = $("pgn").value;
  if (new Blob([pgn]).size > 90_000) return toast("That PGN is too big. Load one game at a time.");
  b.disabled = true;
  b.textContent = "Loading...";  // every move gets rated, so a long game takes a few seconds
  await start("/api/import", {pgn});
  b.disabled = false;
  b.textContent = "Load game";
};

// ---- game review --------------------------------------------------------------

function openReview() {
  if (!S || S.status !== "over") return;
  const draw = S.result === "1/2-1/2", youWon = !draw && (S.result === "1-0") === (S.you === "white");
  const you = S.opponent === "stockfish" ? "Stockfish" : "You";
  $("resulttitle").textContent = draw ? "Draw" : youWon ? `${you} won` : "Alexandrite won";
  const how = {checkmate: "by checkmate", stalemate: "by stalemate", "insufficient material": "by insufficient material",
               "threefold repetition": "by repetition", "fifty moves": "by the fifty-move rule"}[S.reason];
  $("resultline").textContent = S.reason === "resignation" ? `${you === "You" ? "You" : you} resigned.` : how ? `${draw ? "A draw" : "Won"} ${how}.` : "";
  $("review").innerHTML = S.stockfish ? review() : `<p class="note warn">Install Stockfish to see accuracy and move ratings.</p>`;
  const g = $("graph");
  if (g) g.onclick = e => {
    const r = g.getBoundingClientRect();
    $("over").hidden = true;
    goTo(Math.round((e.clientX - r.left) / r.width * S.moves.length));
  };
  $("over").hidden = false;
}

function review() {
  const yours = S.summary[S.you], bots = S.summary[S.you === "white" ? "black" : "white"];
  const you = S.opponent === "stockfish" ? "Stockfish" : "You";
  const acc = a => a == null ? "–" : a.toFixed(1);
  const rows = Object.keys(SYMBOL).filter(k => yours.counts[k] || bots.counts[k])
    .map(k => `<tr><td><span class="lab">${badge(k)}${k}</span></td><td>${yours.counts[k]}</td><td>${bots.counts[k]}</td></tr>`).join("");
  return `<div class="acc"><div><span>${you}</span><b>${acc(yours.accuracy)}</b><span>accuracy</span></div>
    <div><span>Alexandrite ${S.elo}</span><b>${acc(bots.accuracy)}</b><span>accuracy</span></div></div>
    ${graph()}
    <table class="counts"><tr><td></td><td>${you}</td><td>Alexandrite</td></tr>${rows}</table>
    <p class="note">Accuracy and ratings come from Stockfish. Click the graph to see that moment on the board.</p>`;
}

function graph() {
  const W = 600, H = 120;
  let last = 50;
  const vals = [50, ...S.moves.map(m => m.rating ? (last = m.rating.win) : last)];
  const x = i => i * W / Math.max(1, vals.length - 1), y = v => H - v / 100 * H;
  const area = `M0,${H} ` + vals.map((v, i) => `L${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ") + ` L${W},${H} Z`;
  const marks = S.moves.map((m, i) => m.rating && ["Brilliant", "Great", "Mistake", "Blunder"].includes(m.rating.label)
    ? `<circle cx="${x(i + 1)}" cy="${y(vals[i + 1])}" r="4" fill="var(--${m.rating.label})"/>` : "").join("");
  return `<svg class="graph" id="graph" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Stockfish's evaluation over the game">
    <rect width="${W}" height="${H}" fill="#3a3946"/><path d="${area}" fill="#f2f1f6"/>
    <line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" stroke="#888" stroke-dasharray="4 4"/>${marks}</svg>`;
}

// ---- start --------------------------------------------------------------------

(async () => {
  const ping = () => api("/api/ping", {}).catch(() => {});
  ping();
  setInterval(ping, 3000);
  addEventListener("pagehide", () => navigator.sendBeacon("/api/bye", "{}"));  // the desktop app quits when its window closes
  try {
    for (const [k, svg] of Object.entries(await api("/api/pieces"))) PIECES[k] = "data:image/svg+xml;utf8," + encodeURIComponent(svg);
    show(await api("/api/state"));
  } catch (e) {
    return toast("Can't reach the game: " + e.message);
  }
  if (S.status === "setup") openSetup();
  else if (S.bot_turn) botTurn();
})();
