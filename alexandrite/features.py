"""Turn every legal move into a feature vector. All numbers are from the mover's side.

The vector is what the state vector later weights. Units are rough pawns; the weights absorb scale.
"""
import chess

from .tactics import VAL, hanging, tactics_by_move

NAMES = ("material", "safety", "threat", "tactic", "king_safety", "activity", "structure", "sharpness", "simplify")
# What a tactic is worth to the mover once seen. Tunable.
TACTIC_VALUE = {"fork": 3.0, "pin": 1.5, "discovered": 2.0, "mate": 20.0}
CENTER = (chess.D4, chess.E4, chess.D5, chess.E5)


def _hang_value(board, color):
    return sum(VAL[board.piece_type_at(s)] for s in hanging(board, color))


def _king_safety(board, color):
    k = board.king(color)
    zone = [k, *board.attacks(k)]
    attacked = sum(board.is_attacked_by(not color, s) for s in zone)
    step = 1 if color else -1
    shield = sum(
        1
        for s in board.attacks(k)
        if chess.square_rank(s) == chess.square_rank(k) + step
        and (p := board.piece_at(s))
        and p.piece_type == chess.PAWN
        and p.color == color
    )
    return shield - attacked


def _activity(board, color):
    score = 0.0
    home = 0 if color else 7
    for sq, p in board.piece_map().items():
        if p.color != color:
            continue
        if p.piece_type not in (chess.PAWN, chess.KING):
            score += 0.1 * len(board.attacks(sq))
            if p.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(sq) != home:
                score += 0.3  # developed
        if sq in CENTER:
            score += 0.3
    return score


def _structure(board, color):
    files = [chess.square_file(s) for s in board.pieces(chess.PAWN, color)]
    doubled = len(files) - len(set(files))
    isolated = sum(1 for f in set(files) if f - 1 not in files and f + 1 not in files)
    return -(doubled + isolated)


def _diff(fn, board, me):
    return fn(board, me) - fn(board, not me)


def all_features(board, sees=lambda tactic: True):
    """{move: [feature values in NAMES order]}. A tactic only counts if `sees(tactic)` is true."""
    me = board.turn
    tacs = tactics_by_move(board)
    hang_me = _hang_value(board, me)
    base = {fn: _diff(fn, board, me) for fn in (_king_safety, _activity, _structure)}
    out = {}
    for m in list(board.legal_moves):
        mover = board.piece_at(m.from_square)
        mover_val = VAL[mover.piece_type]
        captured = board.piece_at(m.to_square)
        cap_val = VAL[captured.piece_type] if captured else (1 if board.is_en_passant(m) else 0)
        promo = VAL[m.promotion] - 1 if m.promotion else 0
        check = board.gives_check(m)
        board.push(m)
        seen = sum(TACTIC_VALUE[t.kind] for t in tacs.get(m, []) if sees(t))
        out[m] = [
            cap_val + promo,
            hang_me - _hang_value(board, me),
            _hang_value(board, not me) + (1 if check else 0),  # threats left standing after the move
            seen,
            _diff(_king_safety, board, me) - base[_king_safety],
            _diff(_activity, board, me) - base[_activity],
            _diff(_structure, board, me) - base[_structure],
            # ponytail: counts forcing replies, not how much the evaluation swings
            sum(1 for r in board.legal_moves if board.is_capture(r) or board.gives_check(r)),
            cap_val if captured and cap_val >= mover_val else 0,  # an even or better trade, not a grab
        ]
        board.pop()
    return out
