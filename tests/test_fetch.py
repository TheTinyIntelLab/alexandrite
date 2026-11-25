from alexandrite.fetch import chunk_pgn, fide_game

SAMPLE_PGN = """[Event "Game 1"]
[White "Player A"]
[Black "Player B"]

1. e4 e5 2. Nf3 Nc6 1-0

[Event "Game 2"]
[White "Player C"]
[Black "Player D"]

1. d4 d5 2. c4 e6 0-1

[Event "Game 3"]
[White "Player E"]
[Black "Player F"]

1. c4 c5 2. Nc3 Nc6 1/2-1/2
"""


def test_chunk_pgn():
    chunks = chunk_pgn(SAMPLE_PGN, chunk_size=2)
    assert len(chunks) == 2
    assert chunks[0].count("[Event ") == 2
    assert chunks[1].count("[Event ") == 1


def test_chunk_pgn_empty():
    assert chunk_pgn("") == []
    assert chunk_pgn("   \n\n  ") == []


FIDE_GAME = """[Event "Open"]
[Result "1-0"]
[WhiteElo "2103"]
[WhiteFideId "4312830"]
[BlackElo "1996"]
[BlackFideId "12528617"]

1. e4 { [%eval 0.18] [%clk 1:30:58] } 1... e5 $1 (1... c5 2. Nf3 { side line }) 2. Qh5?! Nc6 3. Bc4 Nf6?? 4. Qxf7# 1-0
"""


def test_fide_game_strips_evals_and_side_lines():
    clean = fide_game(FIDE_GAME)
    assert "eval" not in clean and "clk" not in clean and "c5" not in clean and "$" not in clean
    assert clean.endswith("1. e4 1... e5 2. Qh5?! Nc6 3. Bc4 Nf6?? 4. Qxf7# 1-0\n\n")


def test_fide_game_needs_two_fide_rated_players_and_a_result():
    assert fide_game(FIDE_GAME.replace('[BlackFideId "12528617"]\n', "")) is None
    assert fide_game(FIDE_GAME.replace('[WhiteFideId "4312830"]', '[WhiteFideId "0"]')) is None
    assert fide_game(FIDE_GAME.replace('[Result "1-0"]', '[Result "*"]')) is None
