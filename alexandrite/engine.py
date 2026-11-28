"""alexandrite's own judgement engine: a position evaluation and a small alpha-beta search.

Scores are in pawns from the side to move's view. The bot uses it two ways: to weigh its own
candidate moves, and to judge the player's moves. How deep it looks and how much noise its
judgement carries come from the Elo band (see foresight.PROFILE). Stockfish is never used here.
The evaluation is the hand-written rules below. ALEXANDRITE_EVAL=net swaps in the learned net in
net.py, trained on game results; it doesn't play better than the rules yet, so it's opt-in.
"""
import os

import chess
import chess.polyglot

VALUE = {chess.PAWN: 1.0, chess.KNIGHT: 3.2, chess.BISHOP: 3.3, chess.ROOK: 5.0, chess.QUEEN: 9.0, chess.KING: 0.0}
MATE = 1000.0
INF = 10_000.0


def _centre(sq):
    """0 on the edge, 3 on the four centre squares."""
    f, r = chess.square_file(sq), chess.square_rank(sq)
    return 3.5 - max(abs(f - 3.5), abs(r - 3.5))


PASSED_MASKS = {
    color: [
        (chess.BB_FILES[f] | (chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0))
        & sum(chess.BB_RANKS[r + 1 :] if color else chess.BB_RANKS[:r], 0)
        for sq in range(64)
        for f, r in [(chess.square_file(sq), chess.square_rank(sq))]
    ]
    for color in (chess.WHITE, chess.BLACK)
}
ADJACENT_FILES = [(chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0) for f in range(8)]
KING_RINGS = [list(chess.SquareSet(chess.BB_KING_ATTACKS[sq])) for sq in range(64)]
PASSED_MG = [0.0, 0.0, 0.10, 0.15, 0.25, 0.45, 0.70, 0.0]
PASSED_EG = [0.0, 0.0, 0.15, 0.25, 0.40, 0.75, 1.20, 0.0]


def _place(board, sq, p, mg, eg):
    """Small bonus for where a piece stands, its mobility, and passed pawns.
    mg and eg (summing to 1) say how much of a middlegame or an endgame this is."""
    t, f = p.piece_type, chess.square_file(sq)
    rank = chess.square_rank(sq) if p.color else 7 - chess.square_rank(sq)  # 0 = own back rank
    c = _centre(sq)
    if t == chess.PAWN:
        score = 0.04 * rank + 0.06 * rank * eg + (0.15 if f in (3, 4) and rank in (3, 4) else 0)
        opp_pawns = board.pieces_mask(chess.PAWN, not p.color)
        if not (opp_pawns & PASSED_MASKS[p.color][sq]):
            score += mg * PASSED_MG[rank] + eg * PASSED_EG[rank]
        return score
    if t == chess.KNIGHT:
        mob = chess.popcount(board.attacks_mask(sq) & ~board.occupied_co[p.color])
        return 0.1 * (c - 1.5) + 0.04 * mob
    if t == chess.BISHOP:
        mob = chess.popcount(board.attacks_mask(sq) & ~board.occupied_co[p.color])
        return 0.05 * (c - 1.5) + 0.04 * mob
    if t == chess.ROOK:
        pawns = board.pieces_mask(chess.PAWN, chess.WHITE) | board.pieces_mask(chess.PAWN, chess.BLACK)
        own_pawns = board.pieces_mask(chess.PAWN, p.color)
        f_mask = chess.BB_FILES[f]
        open_f = not (pawns & f_mask)
        half_open = not (own_pawns & f_mask)
        mob = chess.popcount(board.attacks_mask(sq) & ~board.occupied_co[p.color])
        return (0.25 if open_f else 0.10 if half_open else 0.0) + 0.2 * (rank == 6) + 0.02 * mob
    if t == chess.QUEEN:
        mob = chess.popcount(board.attacks_mask(sq) & ~board.occupied_co[p.color])
        return 0.03 * (c - 1.5) + 0.01 * mob
    return mg * (0.25 * (rank == 0 and f in (0, 1, 2, 6, 7)) - 0.1 * c) + eg * (0.1 * c)


def _king_safety(board, color, mg):
    if mg <= 0.05:
        return 0.0
    k = board.king(color)
    if k is None:
        return 0.0
    f = chess.square_file(k)
    rank = chess.square_rank(k) if color else 7 - chess.square_rank(k)
    shield = 0.0
    if f in (0, 1, 2, 5, 6, 7) and rank <= 1:
        s_files = (chess.BB_FILE_A | chess.BB_FILE_B | chess.BB_FILE_C) if f <= 2 else (chess.BB_FILE_F | chess.BB_FILE_G | chess.BB_FILE_H)
        pawns = board.pieces_mask(chess.PAWN, color)
        r2 = chess.BB_RANK_2 if color else chess.BB_RANK_7
        r3 = chess.BB_RANK_3 if color else chess.BB_RANK_6
        shield = 0.10 * chess.popcount(pawns & s_files & r2) + 0.05 * chess.popcount(pawns & s_files & r3)
    attacks = sum(board.is_attacked_by(not color, s) for s in KING_RINGS[k])
    return mg * (shield - 0.05 * attacks)


def _pawn_structure(board, color):
    pawns = board.pieces_mask(chess.PAWN, color)
    penalty = 0.0
    for f in range(8):
        cnt = chess.popcount(pawns & chess.BB_FILES[f])
        if cnt > 1:
            penalty += 0.20 * (cnt - 1)
        if cnt > 0 and not (pawns & ADJACENT_FILES[f]):
            penalty += 0.20 * cnt
    return penalty


def handwritten(board):
    """Static score in pawns for the side to move. Mate and stalemate are left to the search."""
    pieces = board.piece_map()
    # 24 = all minors, rooks and queens still on; 0 = bare kings and pawns
    mg = min(24, chess.popcount(board.knights | board.bishops) + 2 * chess.popcount(board.rooks)
             + 4 * chess.popcount(board.queens)) / 24
    eg = 1.0 - mg

    score = 0.0
    for sq, p in pieces.items():
        v = VALUE[p.piece_type] + _place(board, sq, p, mg, eg)
        score += v if p.color == board.turn else -v

    for color in (chess.WHITE, chess.BLACK):
        sign = 1.0 if color == board.turn else -1.0
        if len(board.pieces(chess.BISHOP, color)) >= 2:
            score += 0.3 * sign
        score += _king_safety(board, color, mg) * sign
        score -= _pawn_structure(board, color) * sign

    return score + 0.05


def _evaluator():
    if os.environ.get("ALEXANDRITE_EVAL") == "net":
        from . import net  # numpy only loads when the net is asked for
        return net.Net.load()
    return handwritten


evaluate = _evaluator()


EXACT, LOWERBOUND, UPPERBOUND = 0, 1, 2


def _history(board):
    h, temp = set(), board.copy()
    for _ in range(min(temp.halfmove_clock, len(temp.move_stack))):
        temp.pop()
        h.add(chess.polyglot.zobrist_hash(temp))
    return h


def _order(board, moves, tt_move=None, killers=()):
    """TT move first, then killer moves (2 per ply), then the existing MVV-LVA order."""
    def key(m):
        if m == tt_move:
            return -10_000
        if killers:
            if m == killers[0]:
                return -1000
            if len(killers) > 1 and m == killers[1]:
                return -900
        if m.promotion:
            return -100 - VALUE[m.promotion]
        if board.is_capture(m):
            victim = board.piece_type_at(m.to_square) or chess.PAWN  # en passant
            return -50 - 10 * VALUE[victim] + VALUE[board.piece_type_at(m.from_square)]
        return -_centre(m.to_square)
    return sorted(moves, key=key)


class _Timeout(Exception):
    pass


class Search:
    """One search with a node budget. `breadth` caps moves per inner node, like a human's short list.
    `settle` resolves captures at the leaves; without it the searcher stops mid-trade."""

    def __init__(self, breadth=None, settle=True, budget=None, history=None, use_tt=True):
        self.breadth, self.settle, self.budget = breadth, settle, budget
        self.nodes = 0
        self.tt = {}
        self.killers = {}
        self.history = set(history) if history else set()
        self.line = []
        self.use_tt = use_tt

    def _tick(self):
        self.nodes += 1
        if self.budget and self.nodes > self.budget:
            raise _Timeout

    def quiesce(self, board, alpha, beta, plies=4):
        self._tick()
        in_check = board.is_check()
        if in_check:  # no standing pat in check: every evasion is looked at
            moves = list(board.legal_moves)
            if not moves:
                return -MATE
            if plies == 0:
                return evaluate(board)
        else:
            stand = evaluate(board)
            if stand >= beta or plies == 0:
                return stand
            alpha = max(alpha, stand)
            moves = list(board.generate_legal_captures())
        best = -INF if in_check else alpha
        for m in _order(board, moves):
            board.push(m)
            v = -self.quiesce(board, -beta, -max(alpha, best), plies - 1)
            board.pop()
            best = max(best, v)
            if best >= beta:
                break
        return best

    def value(self, board, depth, alpha=-INF, beta=INF, ply=0):
        """Score of `board` for the side to move after `depth` plies."""
        self._tick()
        if depth <= 0:
            if not any(board.generate_legal_moves()):  # a leaf can still be mate or stalemate
                return -MATE if board.is_check() else 0.0
            return self.quiesce(board, alpha, beta) if self.settle else evaluate(board)
        if board.is_insufficient_material() or board.halfmove_clock >= 100:
            return 0.0

        key = chess.polyglot.zobrist_hash(board)
        if self.line and (key in self.history or key in self.line):
            return 0.0

        alpha_orig = alpha
        tt_entry = self.tt.get(key) if self.use_tt else None
        tt_move = None
        if tt_entry:
            tt_depth, tt_score, tt_flag, tt_move = tt_entry
            if tt_depth >= depth:
                if tt_flag == EXACT:
                    return tt_score
                if tt_flag == LOWERBOUND:
                    alpha = max(alpha, tt_score)
                elif tt_flag == UPPERBOUND:
                    beta = min(beta, tt_score)
                if alpha >= beta:
                    return tt_score

        moves = list(board.legal_moves)
        if not moves:
            return -MATE - depth if board.is_check() else 0.0

        killers = self.killers.get(ply, ())
        moves = _order(board, moves, tt_move=tt_move, killers=killers)
        if self.breadth:
            moves = moves[: self.breadth]

        self.line.append(key)
        best = -INF
        best_move = moves[0]
        try:
            for m in moves:
                board.push(m)
                v = -self.value(board, depth - 1, -beta, -alpha, ply + 1)
                board.pop()
                if v > best:
                    best = v
                    best_move = m
                alpha = max(alpha, v)
                if alpha >= beta:
                    if not board.is_capture(m):
                        k = self.killers.setdefault(ply, [None, None])
                        if m != k[0]:
                            k[1], k[0] = k[0], m
                    break
        finally:
            self.line.pop()

        if self.use_tt:
            # ponytail: dict TT with periodic clear, 2-bucket replacement table if cache thrashing occurs
            flag = EXACT if alpha_orig < best < beta else (LOWERBOUND if best >= beta else UPPERBOUND)
            if len(self.tt) >= 500_000:
                self.tt.clear()
            self.tt[key] = (depth, best, flag, best_move)
        return best


def scores(board, moves, plies, breadth=None, settle=True, nodes=None, use_tt=True):
    """{move: score for the mover} looking `plies` plies ahead, counting the move itself.
    Deepens one ply at a time and keeps the last full pass if it runs past `nodes` more nodes.
    Nodes, not seconds, so the same position gets the same search on a fast machine or a slow one."""
    s = Search(breadth, settle, history=_history(board), use_tt=use_tt)
    root_key = chess.polyglot.zobrist_hash(board)
    out = {}
    for d in range(1, max(1, plies) + 1):
        if d == 2 and nodes:  # the first pass always finishes, so there is always an answer
            s.budget = s.nodes + nodes
        work = board.copy(stack=False)  # a timeout unwinds mid-search, so never search the caller's board
        s.line = [root_key]
        try:
            done = {}
            for m in moves:
                work.push(m)
                done[m] = -s.value(work, d - 1, ply=1)
                work.pop()
            out = done
        except _Timeout:
            break
        moves = sorted(moves, key=lambda m: out.get(m, -INF), reverse=True)
    return out


def position(board, plies, breadth=None):
    """How good the position looks to the side to move after `plies` plies, captures settled."""
    return Search(breadth, True, history=_history(board)).value(board, plies)


def judge(board, move, plies, breadth=None):
    """Pawns the mover gave away with `move` compared to the best move it had, as this search sees it.
    `board` is the position before the move."""
    s = scores(board, list(board.legal_moves), plies, breadth)
    return max(0.0, max(s.values()) - s[move])
