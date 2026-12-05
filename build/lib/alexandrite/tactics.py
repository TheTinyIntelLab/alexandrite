"""Tactic detectors. Each result carries `depth`: plies until the payoff lands.

The bot only "sees" a tactic if its depth is within its horizon (see foresight later).
"""
from dataclasses import dataclass

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


@dataclass(frozen=True)
class Tactic:
    kind: str  # fork, pin, discovered, mate
    move: chess.Move
    depth: int  # plies until the payoff: move, reply, payoff = 3


def hanging(board, color):
    """Squares of `color`'s pieces the opponent wins: attacked, and either
    undefended or attacked by a cheaper piece.
    ponytail: ignores pins and exchanges deeper than one capture."""
    out = []
    for sq, p in board.piece_map().items():
        if p.color != color or p.piece_type == chess.KING:
            continue
        att = board.attackers(not color, sq)
        if not att:
            continue
        cheapest = min(VAL[board.piece_type_at(a)] for a in att)
        if not board.attackers(color, sq) or cheapest < VAL[p.piece_type]:
            out.append(sq)
    return out


def _worth_attacking(board, sq, mover_val, me):
    """An enemy piece the mover threatens for real: the king, a bigger piece, or a loose one."""
    p = board.piece_at(sq)
    if p is None or p.color == me:
        return False
    if p.piece_type == chess.KING:
        return True
    return VAL[p.piece_type] > mover_val or not board.attackers(not me, sq)


def _safe(board, sq, me):
    """True if the opponent cannot profitably capture the piece on `sq`."""
    mover_val = VAL[board.piece_type_at(sq)]
    for a in board.attackers(not me, sq):
        if not board.attackers(me, sq) or VAL[board.piece_type_at(a)] < mover_val:
            return False
    return True


def _fork(board, move, me):
    """Called with the move already pushed."""
    sq = move.to_square
    mover_val = VAL[board.piece_type_at(sq)]
    if mover_val == VAL[chess.KING]:
        return False
    targets = [t for t in board.attacks(sq) if _worth_attacking(board, t, mover_val, me)]
    return len(targets) >= 2 and _safe(board, sq, me)


def _pin(board, move, me):
    sq = move.to_square
    if board.piece_type_at(sq) not in SLIDERS:
        return False
    opp = not me
    for t, p in board.piece_map().items():
        if p.color == opp and p.piece_type not in (chess.KING, chess.PAWN):
            if board.is_pinned(opp, t) and sq in chess.SquareSet(board.pin(opp, t)):
                return True
    return False


def _slider_targets(board, color):
    """(slider square, target square) pairs for pieces `color` attacks that are worth it."""
    out = set()
    for sq, p in board.piece_map().items():
        if p.color == color and p.piece_type in SLIDERS:
            for t in board.attacks(sq):
                q = board.piece_at(t)
                if q and q.color != color and (q.piece_type == chess.KING or VAL[q.piece_type] >= 3):
                    out.add((sq, t))
    return out


def mate_in(board, n):
    """A move that forces mate within `n` of our moves, trying checks only (like a human).
    ponytail: checks-only misses quiet mating moves; fine below ~2000 Elo."""
    for m in list(board.legal_moves):
        if not board.gives_check(m):
            continue
        board.push(m)
        if board.is_checkmate():
            board.pop()
            return m
        forced = n > 1
        if forced:
            for r in list(board.legal_moves):
                board.push(r)
                found = mate_in(board, n - 1)
                board.pop()
                if found is None:
                    forced = False
                    break
        board.pop()
        if forced:
            return m
    return None


def back_rank_weak(board, color):
    """King on its back rank with every flight square on the next rank blocked by its own pieces."""
    k = board.king(color)
    if k is None or chess.square_rank(k) != (0 if color else 7):
        return False
    step = 1 if color else -1
    for df in (-1, 0, 1):
        f = chess.square_file(k) + df
        if 0 <= f <= 7:
            p = board.piece_at(chess.square(f, chess.square_rank(k) + step))
            if p is None or p.color != color:
                return False
    return True


def tactics_by_move(board, max_mate=2):
    """All tactics available to the side to move, keyed by move."""
    me = board.turn
    before = _slider_targets(board, me)
    out = {}
    for m in list(board.legal_moves):
        found = []
        board.push(m)
        if board.is_checkmate():
            found.append(Tactic("mate", m, 1))
        else:
            if _fork(board, m, me):
                found.append(Tactic("fork", m, 3))
            if _pin(board, m, me):
                found.append(Tactic("pin", m, 3))
            new = {(s, t) for s, t in _slider_targets(board, me) - before if s != m.to_square}
            if new:
                found.append(Tactic("discovered", m, 3))
        board.pop()
        if found:
            out[m] = found
    for n in range(1, max_mate + 1):
        m = mate_in(board, n)
        if m and not any(t.kind == "mate" for t in out.get(m, [])):
            out.setdefault(m, []).append(Tactic("mate", m, 2 * n - 1))
    return out
