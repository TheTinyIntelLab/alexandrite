"""alexandrite          play in your browser
alexandrite --uci     run as a UCI engine for a chess GUI"""
import sys

if "--uci" in sys.argv:
    from .play import uci_loop

    uci_loop()
else:
    from .gui import main

    main()
