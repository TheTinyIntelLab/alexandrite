"""The v2 runner: fetch the data, measure the engine, write one summary. Read AGENTS.md first.

    uv run --python 3.14 --with scipy python v2/run.py --smoke        every step on a little data, ~15 min
    uv run --python 3.14 --with scipy python v2/run.py                the long unattended run ("before")
    uv run --python 3.14 --with scipy python v2/run.py --label after --steps setup bench habits check ladder test

Steps, in order:
  setup    find or download Stockfish 19, run the tests
  lichess  stream one month of the Lichess database, keep rated rapid and classical human games,
           and save up to --games-per-band games per 200-point rating band as PGN
  fide     FIDE-rated classical games from the Lichess broadcast database (fetch.py --fide)
  bench    human move matching (Maia-2 test set), WAC and STS, for files found in --bench-data
  habits   retrain the habit prior on the Lichess games into runs/<label>/ (never over the shipped file)
  check    the bot against held-out human games per band (tune.py --check), Lichess and FIDE
  ladder   every band against Stockfish at its rating, and each band against the one above
  test     the test suite
Each step logs to runs/<label>/<step>.log. runs/<label>/summary.md collects the tables. A step that
finished is skipped on the next start, so a stopped run picks up where it left off (--redo to force).
"""
import argparse
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alexandrite import fetch  # noqa: E402  (reuses the zstd streamer, the tag reader and the comment stripper)

STEPS = ("setup", "lichess", "fide", "bench", "habits", "check", "ladder", "test")
BANDS = tuple(range(400, 2600, 200))  # Lichess rating bands kept: 400 means 400-599, 2400 means 2400 and up
SF_URL = "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-{}"
SF_ASSET = {"Windows": "windows-x86-64-universal.zip", "Linux": "linux-x86-64-universal.tar.gz",
            "Darwin": "macos-universal.tar.gz"}
BLACK_NUMBER = re.compile(r"\b\d+\.\.\.")  # "1... Nf6" left behind once the clock comments go
BENCH_FILES = {"human": "maia2_test.csv", "wac": "WAC_sje.epd", "sts": "sts.epd"}


def stay_awake_and_nice():
    """Keep a Windows PC from sleeping, and run below normal priority so it stays usable."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL, inherited by the workers
    else:
        os.nice(10)


def run(a, name, args):
    """Run python with args, tee the output to the step's log, fail loudly."""
    log = a.out / f"{name}.log"
    cmd = [sys.executable, *map(str, args)]
    print(f"\n==> {name}\n    {' '.join(cmd)}", flush=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(" ".join(cmd) + "\n")
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace")
        for line in p.stdout:
            print(line, end="", flush=True)
            f.write(line)
    if p.wait():
        sys.exit(f"{name} failed with exit code {p.returncode}. See {log}")


def stockfish():
    if os.environ.get("STOCKFISH"):
        return Path(os.environ["STOCKFISH"])
    folder = ROOT / ".engines" / "stockfish"
    found = [p for p in folder.rglob("stockfish*") if p.is_file() and p.suffix in ("", ".exe")]
    if not found:
        url = SF_URL.format(SF_ASSET[platform.system()])
        print(f"Downloading {url}", flush=True)
        data = urllib.request.urlopen(url).read()
        folder.mkdir(parents=True, exist_ok=True)
        if url.endswith(".zip"):
            zipfile.ZipFile(io.BytesIO(data)).extractall(folder)
        else:
            tarfile.open(fileobj=io.BytesIO(data)).extractall(folder, filter="data")
        found = [p for p in folder.rglob("stockfish*") if p.is_file() and p.suffix in ("", ".exe")]
        os.chmod(found[0], 0o755)
    return found[0]


def step_setup(a):
    sf = os.environ["STOCKFISH"]
    version = subprocess.run([sf], input="uci\nquit\n", capture_output=True, text=True).stdout.splitlines()[0]
    (a.out / "setup.log").write_text(f"Stockfish: {sf} ({version})\n", encoding="utf-8")
    run(a, "setup", ["-m", "pytest", "-q"])


def lichess_game(pgn):
    """(average rating, cleaned PGN) for a finished rated rapid or classical game between two humans,
    else None. Clock and eval comments are stripped: Stockfish output must never reach the bot."""
    head, _, moves = pgn.partition("\n\n")
    t = dict(fetch.TAG.findall(head))
    if t.get("Variant", "Standard") != "Standard" or "FEN" in t or "BOT" in (t.get("WhiteTitle"), t.get("BlackTitle")):
        return None
    if t.get("Termination") not in ("Normal", "Time forfeit") or t.get("Result") not in ("1-0", "0-1", "1/2-1/2"):
        return None
    base, _, inc = t.get("TimeControl", "-").partition("+")
    if not (base.isdigit() and inc.isdigit()) or int(base) + 40 * int(inc) < 480:  # Lichess calls 8+ minutes rapid
        return None
    we, be = t.get("WhiteElo", ""), t.get("BlackElo", "")
    if not (we.isdigit() and be.isdigit()):
        return None
    return (int(we) + int(be)) // 2, head.strip() + "\n\n" + " ".join(BLACK_NUMBER.sub(" ", fetch.NOISE.sub(" ", moves)).split()) + "\n\n"


def step_lichess(a):
    folder = a.data / "lichess"
    done = folder / f"{a.month}.done"
    if done.exists():
        print(f"Lichess {a.month} already saved in {folder}")
        return
    folder.mkdir(parents=True, exist_ok=True)
    url = f"https://database.lichess.org/standard/lichess_db_standard_rated_{a.month}.pgn.zst"
    print(f"Streaming {url}\n  until every band has {a.games_per_band} games", flush=True)
    files = {b: (folder / f"{a.month}-{b}.part").open("w", encoding="utf-8") for b in BANDS}
    kept = dict.fromkeys(BANDS, 0)
    seen, t0 = 0, time.time()
    for pgn in fetch.broadcast_games(url):  # streams any zstd PGN, not just broadcasts
        seen += 1
        if seen % 1_000_000 == 0:
            print(f"  {seen:,} games read in {(time.time() - t0) / 60:.0f} min, kept {kept}", flush=True)
        if (g := lichess_game(pgn)) is None or g[0] < BANDS[0]:
            continue
        band = min(g[0] // 200 * 200, BANDS[-1])
        if kept[band] < a.games_per_band:
            files[band].write(g[1])
            kept[band] += 1
            if min(kept.values()) >= a.games_per_band:
                break
        if seen >= a.max_read:  # 2400+ rapid games are rare (about 1 in 5,000), so that band can stay short
            break
    for b, f in files.items():
        f.close()
        Path(f.name).replace(folder / f"{a.month}-{b}.pgn")
    done.write_text(f"{seen} games read, kept {kept}\n", encoding="utf-8")
    (a.out / "lichess.log").write_text(f"Lichess {a.month}: {seen:,} games read, kept per band {kept}\n", encoding="utf-8")
    print(f"kept {kept} of {seen:,} games")


def step_fide(a):
    run(a, "fide", ["-m", "alexandrite.fetch", "--fide", "--months", a.fide_months, "--raw-dir", a.data / "fide"])


def step_bench(a):
    have = [s for s, f in BENCH_FILES.items() if (a.bench_data / f).exists()]
    for s in BENCH_FILES.keys() - set(have):
        print(f"Skipping {s}: {a.bench_data / BENCH_FILES[s]} is missing (see AGENTS.md, Benchmark data)")
    limit = ["--limit", "30"] if a.smoke else []
    if "human" in have:  # 0 = each position's recorded rating, then the bands
        run(a, "bench", ["bench/run.py", "--data", a.bench_data, "--suite", "human", "--elo", 0, 800, 1200, 1600, 2000,
                         "--workers", a.workers, "--out", a.out / "human.csv", *limit])
    if tactics := [s for s in ("wac", "sts") if s in have]:
        run(a, "bench", ["bench/run.py", "--data", a.bench_data, "--suite", *tactics, "--elo", *a.bands,
                         "--workers", a.workers, "--out", a.out / "tactics.csv", *limit])


def step_habits(a):
    games = sorted((a.data / "lichess").glob(f"{a.month}-*.pgn"))
    if not games:
        sys.exit("No Lichess games yet. Run the lichess step first.")
    run(a, "habits", ["-m", "alexandrite.train_habits", *games, "--positions", a.positions,
                      "--out", a.out / "habits.npz"])


def step_check(a):
    common = ["--check", "--depth", a.depth, "--workers", a.workers, "--positions", a.check_positions]
    log = a.out / "check.log"
    log.write_text("### Lichess rapid and classical\n", encoding="utf-8")
    run(a, "check", ["-m", "alexandrite.tune", a.data / "lichess", *common, "--bands", 400, 800, 1200, 1600, 2000])
    with log.open("a", encoding="utf-8") as f:
        f.write("### FIDE classical\n")
    run(a, "check", ["-m", "alexandrite.tune", a.data / "fide", "--classical", *common, "--bands", 1600, 2000])


def step_ladder(a):
    ladder = a.out / "ladder"
    run(a, "ladder", ["-m", "alexandrite.calibrate", *a.bands, "--games", a.games, "--parallel", a.workers,
                      "--out", ladder / "stockfish"])
    run(a, "ladder", ["-m", "alexandrite.match", *a.bands, "--games", a.games, "--out", ladder / "bands"])


def step_test(a):
    run(a, "test", ["-m", "pytest", "-q"])


def summary(a, times):
    def tables(name):
        log = a.out / f"{name}.log"
        if not log.exists():
            return "(not run)"
        lines = log.read_text(encoding="utf-8").splitlines()
        keep = [s for s in lines if s.startswith(("|", "###")) or s.split()[:1] in (["human"], ["wac"], ["sts"])
                or any(k in s for k in ("weights", "loss", "Stockfish:", "kept", "positions in", " passed", " failed"))]
        return "\n".join("\n" + s + "\n" if s.startswith("###") else s for s in keep).strip() or "(no tables, see the log)"

    ladder = []
    for p in sorted((a.out / "ladder").glob("*/results.md")):  # the heading and the totals table, not every game
        parts = p.read_text(encoding="utf-8").split("\n\n")
        first = next(i for i, part in enumerate(parts) if part.startswith("|"))
        ladder += [x for part in parts[:first + 1] for x in (part.replace("# ", "### ", 1) if part.startswith("# ") else part, "")]
    body = [f"# v2 run: {a.label}", "",
            f"- Machine: {platform.platform()}, {platform.processor() or platform.machine()}, {os.cpu_count()} threads",
            f"- Python {platform.python_version()}, commit {git('rev-parse', '--short', 'HEAD')}"
            f"{' (uncommitted changes)' if git('status', '--porcelain') else ''}",
            f"- Settings: workers {a.workers}, Lichess {a.month} ({a.games_per_band} games per band), "
            f"habit positions {a.positions}, check positions {a.check_positions}, depth {a.depth}, "
            f"ladder games {a.games}, smoke {a.smoke}",
            f"- Step times: {', '.join(f'{k} {v / 3600:.1f} h' for k, v in times.items())}", ""]
    for name in ("setup", "lichess", "bench", "habits", "check", "test"):
        body += [f"## {name}", "", tables(name), ""]
    body += ["## ladder", "", *(ladder or ["(not run)"])]
    (a.out / "summary.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"\nWrote {a.out / 'summary.md'}")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--steps", nargs="+", choices=STEPS, default=["setup", "lichess", "fide", "bench", "habits", "check"])
    ap.add_argument("--label", default="before", help="runs/<label>/ gets the logs and summary")
    ap.add_argument("--smoke", action="store_true", help="every step on a little data")
    ap.add_argument("--redo", action="store_true", help="run steps again even if they finished before")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--data", type=Path, default=ROOT.parent / "v2-data", help="game downloads, outside the repo")
    ap.add_argument("--bench-data", type=Path, default=ROOT.parent / "data", help="maia2_test.csv, WAC_sje.epd, sts.epd")
    ap.add_argument("--month", default="2025-10", help="Lichess month, after Maia-2's training data ends (2023-11)")
    ap.add_argument("--games-per-band", type=int, default=10_000)
    ap.add_argument("--max-read", type=int, default=20_000_000, help="stop the Lichess stream after this many games")
    ap.add_argument("--fide-months", type=int, default=12)
    ap.add_argument("--positions", type=int, default=100_000, help="habit training positions (today's trainer: about 50 KB of RAM each)")
    ap.add_argument("--check-positions", type=int, default=1500, help="held-out positions per band")
    ap.add_argument("--depth", type=int, default=16, help="Stockfish depth when grading moves")
    ap.add_argument("--games", type=int, default=40, help="ladder games per pairing")
    ap.add_argument("--bands", type=int, nargs="+", default=[800, 1200, 1600, 2000, 2400, 3000])
    a = ap.parse_args()
    if a.smoke:
        a.label = a.label if a.label != "before" else "smoke"
        a.games_per_band, a.fide_months, a.positions, a.check_positions = 20, 1, 2000, 20
        a.depth, a.games, a.bands = 8, 2, [800, 1200]
    a.out = ROOT / "runs" / a.label
    a.out.mkdir(parents=True, exist_ok=True)
    os.environ.update(PYTHONUNBUFFERED="1", PYTHONUTF8="1", OPENBLAS_NUM_THREADS="1")  # one BLAS thread per worker
    stay_awake_and_nice()
    os.environ["STOCKFISH"] = str(stockfish())  # judge.py, tune.py and calibrate.py read it
    times = {}
    try:
        for s in a.steps:
            mark = a.out / f"{s}.done"
            if mark.exists() and not a.redo:
                print(f"\n==> {s}: finished earlier, skipping (--redo runs it again)")
                continue
            (a.out / f"{s}.log").unlink(missing_ok=True)
            t0 = time.time()
            globals()[f"step_{s}"](a)
            times[s] = time.time() - t0
            mark.touch()
    finally:
        summary(a, times)
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)  # allow sleep again


if __name__ == "__main__":
    main()
