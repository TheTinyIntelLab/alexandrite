# Band matches after FIDE classical tuning

The 2000 band took 13 of 20 points against 1600. Against 2000, the 2400 band took 5.5 points, so the stronger settings in its profile did not carry through to head-to-head play.

Each pairing played 20 games, alternating colours. A win earns one point and a draw earns half a point.

| Pairing | Higher band's points | Score |
| --- | ---: | ---: |
| 1200 vs 800 | 13.5 / 20 | 67.5% |
| 1600 vs 1200 | 18 / 20 | 90% |
| 2000 vs 1600 | 13 / 20 | 65% |
| 2400 vs 2000 | 5.5 / 20 | 27.5% |

```powershell
uv run --python 3.14 python -m alexandrite.match 800 1200 1600 2000 2400 --games 20 --out logs/fide-classical-matches
```

The [tuning report](../tuning.md) gives the held-out results for 1600 and 2000.
