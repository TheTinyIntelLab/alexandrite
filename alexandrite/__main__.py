"""alexandrite              in a terminal: asks for the bot's rating, then opens the game in your browser
alexandrite --elo 1600   the same, without asking (--me 1400 sets your own rating too)
alexandrite --uci        run as a UCI engine. A chess program that starts alexandrite gets this anyway,
                         because it talks through a pipe instead of a terminal
alexandrite --gui        the browser game without asking, for servers
alexandrite --app        the desktop app: its own window, rating picked on its start screen"""
import sys

from .play import ELO_MAX, ELO_MIN


def _rating(text):
    v = int(text)
    if not ELO_MIN <= v <= ELO_MAX:
        raise ValueError(f"pick a rating from {ELO_MIN} to {ELO_MAX}")
    return v


def ask(prompt, default, inp=input):
    """Ask until the answer is a rating in range, or empty for the default."""
    while True:
        text = inp(prompt).strip()
        if not text:
            return default
        try:
            return _rating(text)
        except ValueError:
            print(f"  Type a number from {ELO_MIN} to {ELO_MAX}, or press Enter for {default or 'none'}.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--app" in argv:
        from .gui import app

        return app()
    if "--uci" in argv or (not argv and not sys.stdin.isatty()):
        from .play import uci_loop

        return uci_loop()
    def flag(name):
        if name not in argv:
            return None
        try:
            return _rating(argv[argv.index(name) + 1])
        except (IndexError, ValueError):
            sys.exit(f"{name} needs a rating from {ELO_MIN} to {ELO_MAX}")

    elo, me = flag("--elo"), flag("--me")
    if elo is None and "--gui" not in argv:
        print("Alexandrite plays like a person of the rating you pick, from 100 to 3000.")
        try:
            elo = ask("Bot rating [1200]: ", 1200)
            me = ask("Your rating, so it knows who it's facing [skip]: ", None)
        except (EOFError, KeyboardInterrupt):
            print()
            return
    from .gui import main as gui

    gui(elo or 1200, me)


if __name__ == "__main__":
    main()
