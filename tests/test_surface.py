"""The public surface of 1.0: script names, command-line flags and UCI options.
Changing any of these needs a new major version (see CHANGELOG.md)."""
import argparse
import io
import tomllib
from pathlib import Path

import pytest

from alexandrite import __main__, gui, play, review


def test_script_entry_points():
    toml = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8"))
    assert toml["project"]["scripts"] == {
        "alexandrite": "alexandrite.__main__:main",
        "alexandrite-uci": "alexandrite.play:uci_loop",
        "alexandrite-review": "alexandrite.review:main",
    }


@pytest.mark.parametrize("argv, called", [
    (["--app"], ("app",)),
    (["--uci"], ("uci",)),
    (["--gui"], ("gui", 1200, None)),
    (["--elo", "1600"], ("gui", 1600, None)),  # no questions once the rating is given
    (["--gui", "--me", "1400"], ("gui", 1200, 1400)),
    (["--elo", "1600", "--me", "1400"], ("gui", 1600, 1400)),
])
def test_alexandrite_flags(monkeypatch, argv, called):
    calls = []
    monkeypatch.setattr(gui, "app", lambda: calls.append(("app",)))
    monkeypatch.setattr(gui, "main", lambda *a: calls.append(("gui", *a)))
    monkeypatch.setattr(play, "uci_loop", lambda: calls.append(("uci",)))
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("asked a question"))
    __main__.main(argv)
    assert calls == [called]


def test_review_flags(monkeypatch):
    parse = argparse.ArgumentParser.parse_args

    class Built(Exception):
        pass

    def grab(parser, *a):  # stop main() once its parser exists, before it loads games or serves
        raise Built(parser)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    with pytest.raises(Built) as e:
        review.main()
    parser = e.value.args[0]
    a = parse(parser, [])
    assert (a.paths, a.port, a.no_browser) == ([], 8766, False)
    a = parse(parser, ["a.pgn", "games", "--port", "9000", "--no-browser"])
    assert (a.paths, a.port, a.no_browser) == (["a.pgn", "games"], 9000, True)


def test_uci_options():
    out = io.StringIO()
    play.uci_loop(io.StringIO("uci\nquit\n"), out)
    assert [line for line in out.getvalue().splitlines() if line.startswith("option")] == [
        "option name UCI_LimitStrength type check default true",
        "option name UCI_Elo type spin default 1200 min 100 max 3000",
        "option name UCI_Opponent type string default none",
    ]
