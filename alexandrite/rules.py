"""The hand-written evaluation, written as named terms times weights.

Each term counts something on the board from the side to move's view (its own count minus the
opponent's), already scaled by how much of a middlegame (mg) or endgame (eg) the position is.
The score is the weighted sum, in pawns. The terms are the same kinds of rules as before (material,
piece placement and mobility, passed, doubled and isolated pawns, rook files, king safety, the bishop
pair) plus a few more. The weights in WEIGHTS were fitted to who went on to win real games
(tune_rules.py), never to an engine's scores.
"""
import json
import os

import chess

ALL_PAWNS = chess.BB_FILES  # alias for readability below
PASSED_MASKS = {
    color: [
        (chess.BB_FILES[f] | (chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0))
        & sum(chess.BB_RANKS[r + 1 :] if color else chess.BB_RANKS[:r], 0)
        for sq in range(64)
        for f, r in [(chess.square_file(sq), chess.square_rank(sq))]
    ]
    for color in (chess.WHITE, chess.BLACK)
}
# squares in front of a pawn on the adjacent files: where an enemy pawn could come from to attack it
ADJACENT_FILES = [(chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0) for f in range(8)]
KING_ZONE = [chess.BB_KING_ATTACKS[sq] | chess.BB_SQUARES[sq] for sq in range(64)]
PIECE_VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}

NAMES = (
    "pawn_mg", "knight_mg", "bishop_mg", "rook_mg", "queen_mg",
    "pawn_eg", "knight_eg", "bishop_eg", "rook_eg", "queen_eg",
    "pawn_rank_mg", "pawn_rank_eg", "pawn_centre",
    "passed1_mg", "passed2_mg", "passed3_mg", "passed4_mg", "passed5_mg", "passed6_mg",
    "passed1_eg", "passed2_eg", "passed3_eg", "passed4_eg", "passed5_eg", "passed6_eg",
    "knight_centre", "knight_mob", "bishop_centre", "bishop_mob",
    "rook_open", "rook_half_open", "rook_7th", "rook_mob", "queen_centre", "queen_mob",
    "king_castled_mg", "king_centre_mg", "king_centre_eg",
    "bishop_pair", "shield2_mg", "shield3_mg", "ring_attacked_mg",
    "doubled", "isolated", "tempo",
    # added terms
    "passed_blocked", "passed_king_race_eg", "pawn_supported", "knight_outpost",
    "king_open_file_mg", "king_attackers_mg", "hanging_mine", "hanging_theirs",
    "knight_mob_eg", "bishop_mob_eg", "rook_mob_eg", "queen_mob_eg",
)
INDEX = {n: i for i, n in enumerate(NAMES)}

# The old hand-set rules, written in these terms. tune_rules.py starts from these.
HAND_SET = dict(
    pawn_mg=1.0, knight_mg=3.2, bishop_mg=3.3, rook_mg=5.0, queen_mg=9.0,
    pawn_eg=1.0, knight_eg=3.2, bishop_eg=3.3, rook_eg=5.0, queen_eg=9.0,
    pawn_rank_mg=0.04, pawn_rank_eg=0.10, pawn_centre=0.15,
    passed1_mg=0.0, passed2_mg=0.10, passed3_mg=0.15, passed4_mg=0.25, passed5_mg=0.45, passed6_mg=0.70,
    passed1_eg=0.0, passed2_eg=0.15, passed3_eg=0.25, passed4_eg=0.40, passed5_eg=0.75, passed6_eg=1.20,
    knight_centre=0.1, knight_mob=0.04, bishop_centre=0.05, bishop_mob=0.04,
    rook_open=0.25, rook_half_open=0.10, rook_7th=0.2, rook_mob=0.02, queen_centre=0.03, queen_mob=0.01,
    king_castled_mg=0.25, king_centre_mg=-0.1, king_centre_eg=0.1,
    bishop_pair=0.3, shield2_mg=0.10, shield3_mg=0.05, ring_attacked_mg=-0.05,
    doubled=-0.2, isolated=-0.2, tempo=0.05,
)


# Fitted by tune_rules.py to 578,768 quiet positions from 96,000 FIDE-rated over-the-board games
# (Lichess broadcast database, 2025-05 to 2025-10, both players rated 1800+). Held-out log loss
# 0.6353 with HAND_SET, 0.6277 with these.
FITTED = dict(
    pawn_mg=0.6668,
    knight_mg=3.2082,
    bishop_mg=3.143,
    rook_mg=4.6967,
    queen_mg=9.0597,
    pawn_eg=1.3769,
    knight_eg=3.1959,
    bishop_eg=3.2119,
    rook_eg=5.0684,
    queen_eg=9.0783,
    pawn_rank_mg=0.0642,
    pawn_rank_eg=0.0671,
    pawn_centre=0.0048,
    passed1_mg=-0.0024,
    passed2_mg=-0.0078,
    passed3_mg=0.0585,
    passed4_mg=0.339,
    passed5_mg=0.5647,
    passed6_mg=0.7666,
    passed1_eg=0.058,
    passed2_eg=0.1073,
    passed3_eg=0.2821,
    passed4_eg=0.5819,
    passed5_eg=0.9535,
    passed6_eg=1.3577,
    knight_centre=0.1254,
    knight_mob=0.0135,
    bishop_centre=0.0351,
    bishop_mob=0.0365,
    rook_open=0.2149,
    rook_half_open=0.1477,
    rook_7th=0.2694,
    rook_mob=0.0395,
    queen_centre=0.0169,
    queen_mob=0.0123,
    king_castled_mg=0.1489,
    king_centre_mg=-0.0605,
    king_centre_eg=0.2511,
    bishop_pair=0.4993,
    shield2_mg=0.0883,
    shield3_mg=0.0096,
    ring_attacked_mg=-0.2047,
    doubled=-0.185,
    isolated=-0.1686,
    tempo=0.0765,
    passed_blocked=-0.0828,
    passed_king_race_eg=0.1073,
    pawn_supported=0.0076,
    knight_outpost=0.24,
    king_open_file_mg=-0.2496,
    king_attackers_mg=-0.0177,
    hanging_mine=-0.0681,
    hanging_theirs=0.1009,
    knight_mob_eg=0.0934,
    bishop_mob_eg=0.0641,
    rook_mob_eg=0.0425,
    queen_mob_eg=0.1343,
)


def _centre(sq):
    f, r = chess.square_file(sq), chess.square_rank(sq)
    return 3.5 - max(abs(f - 3.5), abs(r - 3.5))


def _side(board, color, mg, eg, t):
    """Add `color`'s counts into t (a list indexed like NAMES)."""
    I = INDEX
    pawns = board.pieces_mask(chess.PAWN, color)
    opp_pawns = board.pieces_mask(chess.PAWN, not color)
    all_pawns = pawns | opp_pawns
    own = board.occupied_co[color]
    opp_pawn_att = 0
    for sq in chess.scan_forward(opp_pawns):
        opp_pawn_att |= chess.BB_PAWN_ATTACKS[not color][sq]
    opp_king = board.king(not color)
    own_king = board.king(color)

    for sq in chess.scan_forward(pawns):
        f = chess.square_file(sq)
        rank = chess.square_rank(sq) if color else 7 - chess.square_rank(sq)
        t[I["pawn_mg"]] += mg
        t[I["pawn_eg"]] += eg
        t[I["pawn_rank_mg"]] += rank * mg
        t[I["pawn_rank_eg"]] += rank * eg
        if f in (3, 4) and rank in (3, 4):
            t[I["pawn_centre"]] += 1
        if chess.BB_PAWN_ATTACKS[not color][sq] & pawns:
            t[I["pawn_supported"]] += 1
        if not (opp_pawns & PASSED_MASKS[color][sq]) and 1 <= rank <= 6:
            t[I[f"passed{rank}_mg"]] += mg
            t[I[f"passed{rank}_eg"]] += eg
            front = sq + 8 if color else sq - 8
            if board.occupied & chess.BB_SQUARES[front]:
                t[I["passed_blocked"]] += 1
            if opp_king is not None and own_king is not None:
                promo = chess.square(f, 7 if color else 0)
                t[I["passed_king_race_eg"]] += eg * (chess.square_distance(opp_king, promo) - chess.square_distance(own_king, promo)) * rank / 6
    files = [chess.popcount(pawns & chess.BB_FILES[f]) for f in range(8)]
    for f, cnt in enumerate(files):
        if cnt > 1:
            t[I["doubled"]] += cnt - 1
        if cnt and not (pawns & ADJACENT_FILES[f]):
            t[I["isolated"]] += cnt

    for sq in chess.scan_forward(board.pieces_mask(chess.KNIGHT, color)):
        mob = chess.popcount(chess.BB_KNIGHT_ATTACKS[sq] & ~own)
        t[I["knight_mg"]] += mg
        t[I["knight_eg"]] += eg
        t[I["knight_centre"]] += _centre(sq) - 1.5
        t[I["knight_mob"]] += mob
        t[I["knight_mob_eg"]] += mob * eg
        rank = chess.square_rank(sq) if color else 7 - chess.square_rank(sq)
        if 3 <= rank <= 5 and (chess.BB_PAWN_ATTACKS[not color][sq] & pawns) and not (
                opp_pawns & PASSED_MASKS[color][sq] & ADJACENT_FILES[chess.square_file(sq)]):
            t[I["knight_outpost"]] += 1
    for sq in chess.scan_forward(board.pieces_mask(chess.BISHOP, color)):
        mob = chess.popcount(board.attacks_mask(sq) & ~own)
        t[I["bishop_mg"]] += mg
        t[I["bishop_eg"]] += eg
        t[I["bishop_centre"]] += _centre(sq) - 1.5
        t[I["bishop_mob"]] += mob
        t[I["bishop_mob_eg"]] += mob * eg
    for sq in chess.scan_forward(board.pieces_mask(chess.ROOK, color)):
        f = chess.BB_FILES[chess.square_file(sq)]
        mob = chess.popcount(board.attacks_mask(sq) & ~own)
        rank = chess.square_rank(sq) if color else 7 - chess.square_rank(sq)
        t[I["rook_mg"]] += mg
        t[I["rook_eg"]] += eg
        if not (all_pawns & f):
            t[I["rook_open"]] += 1
        elif not (pawns & f):
            t[I["rook_half_open"]] += 1
        if rank == 6:
            t[I["rook_7th"]] += 1
        t[I["rook_mob"]] += mob
        t[I["rook_mob_eg"]] += mob * eg
    for sq in chess.scan_forward(board.pieces_mask(chess.QUEEN, color)):
        mob = chess.popcount(board.attacks_mask(sq) & ~own)
        t[I["queen_mg"]] += mg
        t[I["queen_eg"]] += eg
        t[I["queen_centre"]] += _centre(sq) - 1.5
        t[I["queen_mob"]] += mob
        t[I["queen_mob_eg"]] += mob * eg
    if len(board.pieces(chess.BISHOP, color)) >= 2:
        t[I["bishop_pair"]] += 1

    k = own_king
    if k is not None:
        f = chess.square_file(k)
        rank = chess.square_rank(k) if color else 7 - chess.square_rank(k)
        c = _centre(k)
        if rank == 0 and f in (0, 1, 2, 6, 7):
            t[I["king_castled_mg"]] += mg
        t[I["king_centre_mg"]] += c * mg
        t[I["king_centre_eg"]] += c * eg
        if mg > 0.05:
            if f in (0, 1, 2, 5, 6, 7) and rank <= 1:
                s_files = (chess.BB_FILE_A | chess.BB_FILE_B | chess.BB_FILE_C) if f <= 2 else (chess.BB_FILE_F | chess.BB_FILE_G | chess.BB_FILE_H)
                r2 = chess.BB_RANK_2 if color else chess.BB_RANK_7
                r3 = chess.BB_RANK_3 if color else chess.BB_RANK_6
                t[I["shield2_mg"]] += mg * chess.popcount(pawns & s_files & r2)
                t[I["shield3_mg"]] += mg * chess.popcount(pawns & s_files & r3)
            ring = chess.BB_KING_ATTACKS[k]
            t[I["ring_attacked_mg"]] += mg * sum(board.is_attacked_by(not color, s) for s in chess.scan_forward(ring))
            for ff in (f - 1, f, f + 1):
                if 0 <= ff <= 7 and not (pawns & chess.BB_FILES[ff]):
                    t[I["king_open_file_mg"]] += mg
            zone = KING_ZONE[k]
            attackers = 0
            for sq in chess.scan_forward(board.occupied_co[not color] & ~(board.pawns | board.kings)):
                if board.attacks_mask(sq) & zone:
                    attackers += 1
            t[I["king_attackers_mg"]] += mg * attackers


def _loose_value(board, color):
    """Value of `color`'s pieces attacked and either undefended or attacked by something cheaper."""
    total = 0
    for sq in chess.scan_forward(board.occupied_co[color] & ~board.kings):
        att = board.attackers_mask(not color, sq)
        if not att:
            continue
        v = PIECE_VAL[board.piece_type_at(sq)]
        cheapest = min(PIECE_VAL[board.piece_type_at(a)] or 100 for a in chess.scan_forward(att))
        if cheapest < v or not board.attackers_mask(color, sq):
            total += v
    return total


def phase(board):
    mg = min(24, chess.popcount(board.knights | board.bishops) + 2 * chess.popcount(board.rooks)
             + 4 * chess.popcount(board.queens)) / 24
    return mg, 1.0 - mg


def terms(board):
    """The term counts for the side to move: its own minus the opponent's."""
    mg, eg = phase(board)
    us, them = [0.0] * len(NAMES), [0.0] * len(NAMES)
    _side(board, board.turn, mg, eg, us)
    _side(board, not board.turn, mg, eg, them)
    t = [a - b for a, b in zip(us, them)]
    t[INDEX["tempo"]] = 1.0
    t[INDEX["hanging_mine"]] = _loose_value(board, board.turn)
    t[INDEX["hanging_theirs"]] = _loose_value(board, not board.turn)
    return t


def weights_vector(w):
    return [float(w.get(n, 0.0)) for n in NAMES]


WEIGHTS = dict(HAND_SET if os.environ.get("ALEXANDRITE_EVAL") == "hand" else FITTED)
if os.environ.get("ALEXANDRITE_RULES"):  # a weights file, for experiments
    WEIGHTS = json.load(open(os.environ["ALEXANDRITE_RULES"]))
_W = weights_vector(WEIGHTS)


def set_weights(w):
    global _W
    WEIGHTS.clear()
    WEIGHTS.update(w)
    _W = weights_vector(WEIGHTS)


def evaluate(board):
    """Static score in pawns for the side to move. Mate and stalemate are left to the search."""
    return sum(a * b for a, b in zip(_W, terms(board)))
