from alexandrite.fetch import chunk_pgn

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
