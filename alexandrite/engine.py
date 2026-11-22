"""alexandrite's own judgement engine: a position evaluation and a small alpha-beta search.

Scores are in pawns from the side to move's view. The bot uses it two ways: to weigh its own
candidate moves, and to judge the player's moves. How deep it looks and how much noise its
judgement carries come from the Elo band (see foresight.PROFILE). Stockfish is never used here.
"""
import time

import chess

VALUE = {chess.PAWN: 1.0, chess.KNIGHT: 3.2, chess.BISHOP: 3.3, chess.ROOK: 5.0, chess.QUEEN: 9.0, chess.KING: 0.0}
MATE = 1000.0
INF = 10_000.0


def _centre(sq):
    """0 on the edge, 3 on the four centre squares."""
    f, r = chess.square_file(sq), chess.square_rank(sq)
    return 3.5 - max(abs(f - 3.5), abs(r - 3.5))


def _place(board, sq, p, endgame):
    """Small bonus for where a piece stands. Rough on purpose; the vectors add the personality."""
    t, f = p.piece_type, chess.square_file(sq)
    rank = chess.square_rank(sq) if p.color else 7 - chess.square_rank(sq)  # 0 = own back rank
    c = _centre(sq)
    if t == chess.PAWN:
        return 0.04 * rank + (0.06 * rank if endgame else 0) + (0.15 if f in (3, 4) and rank in (3, 4) else 0)
    if t == chess.KNIGHT:
        return 0.1 * (c - 1.5)
    if t == chess.BISHOP:
        return 0.05 * (c - 1.5)
    if t == chess.ROOK:
        open_file = not board.pieces(chess.PAWN, p.color) & chess.BB_FILES[f]
        return 0.15 * open_file + 0.2 * (rank == 6)
    if t == chess.QUEEN:
        return 0.03 * (c - 1.5)
    if endgame:
        return 0.1 * c  # king walks to the centre
    return 0.25 * (rank == 0 and f in (0, 1, 2, 6, 7)) - 0.1 * c  # king stays tucked away


def evaluate(board):
    """Static score in pawns for the side to move. Mate and stalemate are left to the search."""
    pieces = board.piece_map()
    heavy = sum(VALUE[p.piece_type] for p in pieces.values() if p.piece_type not in (chess.PAWN, chess.KING))
    endgame = heavy <= 13 or not board.pieces(chess.QUEEN, chess.WHITE) | board.pieces(chess.QUEEN, chess.BLACK)
    score = 0.0
    for sq, p in pieces.items():
        v = VALUE[p.piece_type] + _place(board, sq, p, endgame)
        score += v if p.color == board.turn else -v
    for color in (chess.WHITE, chess.BLACK):
        if len(board.pieces(chess.BISHOP, color)) >= 2:
            score += 0.3 if color == board.turn else -0.3
    return score


def _order(board, moves):
    """Promotions and captures first (most valuable victim, cheapest attacker), then central quiet moves."""
    def key(m):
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
    """One search with a node clock. `breadth` caps moves per inner node, like a human's short list.
    `settle` resolves captures at the leaves; without it the searcher stops mid-trade."""

    def __init__(self, breadth=None, settle=True, deadline=None):
        self.breadth, self.settle, self.deadline, self.nodes = breadth, settle, deadline, 0

    def _tick(self):
        self.nodes += 1
        if self.deadline and self.nodes % 256 == 0 and time.monotonic() > self.deadline:
            raise _Timeout

    def quiesce(self, board, alpha, beta, plies=4):
        self._tick()
        if board.is_check():  # no standing pat in check: every evasion is looked at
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
        best = -INF if board.is_check() else alpha
        for m in _order(board, moves):
            board.push(m)
            v = -self.quiesce(board, -beta, -max(alpha, best), plies - 1)
            board.pop()
            best = max(best, v)
            if best >= beta:
                break
        return best

    def value(self, board, depth, alpha=-INF, beta=INF):
        """Score of `board` for the side to move after `depth` plies."""
        self._tick()
        moves = list(board.legal_moves)
        if not moves:
            return -MATE - depth if board.is_check() else 0.0  # a sooner mate scores further from 0
        if board.is_insufficient_material() or board.halfmove_clock >= 100:
            return 0.0
        # ponytail: no repetition check or transposition table, add them if the top bands need speed
        if depth <= 0:
            return self.quiesce(board, alpha, beta) if self.settle else evaluate(board)
        moves = _order(board, moves)
        if self.breadth:
            moves = moves[: self.breadth]
        best = -INF
        for m in moves:
            board.push(m)
            v = -self.value(board, depth - 1, -beta, -alpha)
            board.pop()
            best = max(best, v)
            alpha = max(alpha, v)
            if alpha >= beta:
                break
        return best


def scores(board, moves, plies, breadth=None, settle=True, seconds=None):
    """{move: score for the mover} looking `plies` plies ahead, counting the move itself.
    Deepens one ply at a time and keeps the last full pass if `seconds` runs out."""
    s = Search(breadth, settle)
    out = {}
    for d in range(1, max(1, plies) + 1):
        if d == 2 and seconds:  # the first pass always finishes, so there is always an answer
            s.deadline = time.monotonic() + seconds
        work = board.copy(stack=False)  # a timeout unwinds mid-search, so never search the caller's board
        try:
            done = {}
            for m in moves:
                work.push(m)
                done[m] = -s.value(work, d - 1)
                work.pop()
            out = done
        except _Timeout:
            break
    return out


def position(board, plies, breadth=None):
    """How good the position looks to the side to move after `plies` plies, captures settled."""
    return Search(breadth, True).value(board, plies)


def judge(board, move, plies, breadth=None):
    """Pawns the mover gave away with `move` compared to the best move it had, as this search sees it.
    `board` is the position before the move."""
    s = scores(board, list(board.legal_moves), plies, breadth)
    return max(0.0, max(s.values()) - s[move])
