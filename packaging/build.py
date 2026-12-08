"""Build the desktop app and the UCI engine for this computer's system into dist/.

    uv run --with pyinstaller python packaging/build.py [--stockfish PATH]

The app bundles Stockfish (for move ratings) with its license, and opens its own window.
The engine is a console program for chess programs. Neither needs Python installed.
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE, DIST = ROOT / "packaging", ROOT / "dist"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stockfish", default=os.environ.get("STOCKFISH") or ROOT / ".engines/stockfish/stockfish-linux-x86-64-universal")
    sf = Path(ap.parse_args().stockfish).resolve()  # PyInstaller reads relative paths from its own temp folder
    if not sf.is_file():
        sys.exit(f"Stockfish not found at {sf}. Pass --stockfish PATH.")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    system = {"linux": "linux", "win32": "windows", "darwin": "macos"}[sys.platform]
    arch = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine().lower()]
    tag, win, mac, sep = f"{version}-{system}-{arch}", sys.platform == "win32", sys.platform == "darwin", os.pathsep
    work = Path(tempfile.mkdtemp(prefix="alexandrite-build-"))

    # the app finds Stockfish at <bundle>/stockfish/stockfish[.exe]
    staged = work / "stockfish" / ("stockfish.exe" if win else "stockfish")
    staged.parent.mkdir()
    shutil.copy2(sf, staged)
    notices = [HERE / "THIRD-PARTY.md"] + [sf.parent / n for n in ("Copying.txt", "AUTHORS") if (sf.parent / n).is_file()]

    def pyinstaller(name, script, *extra, onefile=True):
        subprocess.run([sys.executable, "-m", "PyInstaller", "--onefile" if onefile else "--onedir", "--noconfirm",
                        "--name", name, "--distpath", DIST, "--workpath", work, "--specpath", work, "--paths", ROOT,
                        "--exclude-module", "pytest", *extra, script], check=True)

    learned = [f"--add-data={ROOT / 'alexandrite' / f}{sep}alexandrite" for f in ("habits.npz", "net.npz")]
    app = [*learned, f"--add-data={ROOT / 'alexandrite' / 'web'}{sep}alexandrite/web", f"--add-binary={staged}{sep}stockfish",
           *(f"--add-data={n}{sep}stockfish" for n in notices)]
    if win:
        app.append("--noconsole")
    if mac:
        app.append("--windowed")  # an Alexandrite.app; onefile apps are deprecated on macOS
    pyinstaller(f"Alexandrite-{tag}", HERE / "app.py", *app, onefile=not mac)
    pyinstaller(f"alexandrite-engine-{tag}", HERE / "engine.py", *learned)
    if mac:
        # ditto keeps the symlinks inside the .app; shutil.make_archive left the linked folders empty
        subprocess.run(["ditto", "-c", "-k", "--keepParent", DIST / f"Alexandrite-{tag}.app", DIST / f"Alexandrite-{tag}.zip"], check=True)
        shutil.rmtree(DIST / f"Alexandrite-{tag}.app")
        shutil.rmtree(DIST / f"Alexandrite-{tag}", ignore_errors=True)
    for n in notices:
        shutil.copy2(n, DIST / (n.name if n.parent == HERE else f"STOCKFISH-{n.name}"))
    shutil.rmtree(work, ignore_errors=True)
    print("\n".join(sorted(p.name for p in DIST.iterdir())))


if __name__ == "__main__":
    main()
