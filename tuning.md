# FIDE classical tuning at 1600 and 2000

On held-out games, both bands gave away less winning chance per move and blundered less often. At 1600, the gap in average loss fell from 4.4 to 3.3 percentage points. At 2000 it fell from 5.4 to 4.1 points. That closes about a quarter of the gap at each band.

## Held-out games

These games were excluded from the search. The before and after checks used the same 1,500 positions per band. Loss is the average winning chance given away per move. A blunder gives away at least 30 percentage points.

| Band | Positions | Humans loss / blunders | Bot before | Bot after |
| ---: | ---: | ---: | ---: | ---: |
| 1600 | 1,500 | 2.9% / 1.1% | 7.3% / 6.5% | 6.2% / 4.5% |
| 2000 | 1,500 | 2.4% / 0.9% | 7.8% / 7.7% | 6.5% / 5.3% |

## Search

```powershell
uv run --python 3.14 python -m alexandrite.tune ..\fide-games --classical --depth 16 --workers 28 --bands 1600 2000 --positions 3000 --min-positions 150 --rounds 8 --timeout 36000 --every-setting --apply
```

| Band | Positions | Human loss / blunders | Bot before | Bot after | Chosen profile |
| ---: | ---: | ---: | ---: | ---: | :--- |
| 1600 | 3,000 | 2.7% / 0.9% | 7.1% / 5.8% | 5.8% / 4.1% | (5, 10, 0.40, 1.00, 60, 0.07) |
| 2000 | 3,000 | 2.3% / 0.6% | 7.7% / 6.6% | 6.6% / 4.9% | (5, 10, 0.50, 1.00, 60, 0.07) |

The profile columns are horizon, breadth, recognition, safety check, candidates, and temperature. Both bands kept safety checks at 1.00. The 1600 horizon rose one ply, the allowed limit. Both profiles ended at a temperature of 0.07, above the 0.05 floor.

The ordering pass raised 1600 recognition from 0.00 to 0.40, then raised 2000 horizon from 4 to 5, breadth from 9 to 10, and candidates from 30 to 60. At 2400 it raised breadth from 7 to 10 and candidates from 40 to 60, then lowered temperature from 0.10 to 0.07. At 3000 it raised breadth from 8 to 10. These last two bands were adjusted by the ordering pass.

## Run

Started from commit `0f4c20b` on an Intel Core i7-14700K with 20 cores, 28 threads, and 32 GB RAM. The machine ran Windows 10 Pro build 19045, BIOS F16, and microcode `0x11D`. The run used Python 3.14.0 and Stockfish 19 at depth 16, with games from the Lichess broadcasts from November 2025 through October 2026 (12 months, 469 MiB).

The smoke run passed in 21 minutes. The heavy baseline used 16 workers and took about 26 minutes. The first search stopped after seven hours and left no checkpoint. A restart with 16 workers was replaced by the 28-worker run. The completed search took 10 hours 34 minutes, and its held-out check took 1 hour 7 minutes. Peak CPU temperature was unavailable.

The parser logged one illegal move while reading the broadcast files. All measurements above completed. The setup tests reported a Python deprecation warning from python-chess.

## Band matches

The [80-game match run](matches/fide-classical.md) took 17 minutes. The 1200, 1600, and 2000 bands beat the band below them. The 2400 band scored 5.5 of 20 against 2000, so the overall band order regressed even though both tuned bands improved on the held-out games.

## Verification

The final suite reported 76 passed, 1 skipped, and 1 deprecation warning. The Python wheel and source distribution, Windows launcher, and paper PDF all built. The Windows launcher answered `uci` and `isready`.
