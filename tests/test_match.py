import io

import chess.pgn

from alexandrite.match import game


def test_game_saves_a_replayable_pgn_with_moods():
    pgn = game(400, 100, seed=0, max_plies=12)
    back = chess.pgn.read_game(io.StringIO(str(pgn)))
    assert back.headers["White"] == "alexandrite 400" and back.headers["Result"] in ("1-0", "0-1", "1/2-1/2")
    assert len(list(back.mainline_moves())) == 12
    assert "conf" in back.next().comment
