"""Fetch chess games via Citrine API and export to JSONL."""

import argparse
import io
import json
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

LICHESS_USERS = [
    "DrNykterstein",
    "DrDrunkenstein",
    "penguingm1",
    "nihalsarin2004",
    "alireza2003",
    "RebeccaHarris",
    "Zhigalko_Sergei",
]

PGN_MENTOR_PLAYERS = [
    "Kasparov",
    "Anand",
    "Carlsen",
    "Karpov",
    "Fischer",
    "Tal",
    "Nakamura",
    "Caruana",
    "Ding",
    "Gukesh",
    "Morphy",
]

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_RAW = BASE_DIR / "data" / "citrine" / "raw"
DEFAULT_EXPORT = BASE_DIR / "data" / "citrine" / "games.jsonl"
FIDE_RAW = BASE_DIR / "data" / "fide" / "raw"
FIDE_EXPORT = BASE_DIR / "data" / "fide" / "games.jsonl"
BROADCAST_LIST = "https://database.lichess.org/broadcast/list.txt"
HEADERS = {"User-Agent": "alexandrite-fetch"}
TAG = re.compile(r'^\[(\w+) "([^"]*)"\]', re.M)
NOISE = re.compile(r"\{[^}]*\}|\$\d+|;[^\n]*|[?!]+")  # comments, NAGs and ?! marks: Lichess fills them from Stockfish


def chunk_pgn(text: str, chunk_size: int = 200) -> list[str]:
    """Split PGN text into chunks of at most chunk_size games."""
    games, cur = [], []
    for line in text.splitlines(keepends=True):
        if line.startswith("[Event ") and cur:
            games.append("".join(cur))
            cur = []
        cur.append(line)
    if cur and any(l.strip() for l in cur):
        games.append("".join(cur))
    return ["".join(games[i : i + chunk_size]) for i in range(0, len(games), chunk_size)]


def post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_lichess(api: str, users: list[str]) -> dict:
    results = {}
    for user in users:
        print(f"Fetching Lichess: {user}...", flush=True)
        try:
            res = post_json(f"{api}/profiles", {"source": "lichess", "username": user, "max_games": 500})
            results[user] = {"found": res.get("found", 0), "new": res.get("new", 0), "errors": len(res.get("errors", []))}
        except Exception as e:
            print(f"  Failed {user}: {e}", file=sys.stderr)
            results[user] = {"error": str(e)}
    return results


def fetch_pgnmentor(api: str, players: list[str], raw_dir: Path, chunk_size: int = 200) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for player in players:
        zip_path = raw_dir / f"{player}.zip"
        if not zip_path.exists():
            print(f"Downloading PGN Mentor: {player}...", flush=True)
            req = urllib.request.Request(
                f"https://www.pgnmentor.com/players/{player}.zip",
                headers={"User-Agent": "alexandrite-fetch"},
            )
            try:
                with urllib.request.urlopen(req) as resp, open(zip_path, "wb") as f:
                    f.write(resp.read())
            except Exception as e:
                print(f"  Failed download {player}: {e}", file=sys.stderr)
                results[player] = {"error": f"download failed: {e}"}
                continue

        pgn_path = raw_dir / f"{player}.pgn"
        if not pgn_path.exists():
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    for name in zf.namelist():
                        if name.endswith(".pgn") and not name.startswith(("/", "..")):
                            zf.extract(name, raw_dir)
            except Exception as e:
                print(f"  Failed unzip {player}: {e}", file=sys.stderr)
                results[player] = {"error": f"unzip failed: {e}"}
                continue

        if not pgn_path.exists():
            results[player] = {"error": f"{player}.pgn not found in zip"}
            continue

        text = pgn_path.read_text(encoding="latin-1")
        chunks = chunk_pgn(text, chunk_size)
        total_games = 0
        total_new = 0
        print(f"Posting {player} ({len(chunks)} chunks, ~{text.count('[Event ')} games)...", flush=True)
        for chunk in chunks:
            try:
                res = post_json(f"{api}/games", {"pgn": chunk})
                total_games += len(res.get("games", []))
                total_new += res.get("new", 0)
            except Exception as e:
                print(f"  Chunk post error for {player}: {e}", file=sys.stderr)
        results[player] = {"games": total_games, "new": total_new}
    return results


def fide_game(pgn: str) -> str | None:
    """The game with its comments, annotations and side lines removed, if it's a finished standard
    game between two FIDE-rated players (both have a FIDE id and a rating); else None. Lichess
    broadcasts carry Stockfish evals in comments, and those must never reach Alexandrite."""
    head, _, moves = pgn.partition("\n\n")
    tags = dict(TAG.findall(head))
    if tags.get("Variant", "Standard") != "Standard" or "FEN" in tags:
        return None
    if tags.get("Result") not in ("1-0", "0-1", "1/2-1/2"):
        return None
    for side in ("White", "Black"):
        fide_id, elo = tags.get(f"{side}FideId", ""), tags.get(f"{side}Elo", "")
        if not (fide_id.isdigit() and int(fide_id) > 0 and elo.isdigit() and int(elo) > 0):
            return None
    moves = NOISE.sub(" ", moves)
    while "(" in moves:  # side lines, innermost first
        stripped = re.sub(r"\([^()]*\)", " ", moves)
        if stripped == moves:
            return None
        moves = stripped
    return head.strip() + "\n\n" + " ".join(moves.split()) + "\n\n"


def broadcast_games(url: str):
    """Stream one monthly Lichess broadcast file (zstd PGN) and yield its games as PGN text."""
    from compression import zstd  # Python 3.14+

    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req) as resp, zstd.ZstdFile(resp) as raw:
        cur = []
        for line in io.TextIOWrapper(raw, encoding="utf-8", errors="replace"):
            if line.startswith("[Event ") and cur:
                yield "".join(cur)
                cur = []
            cur.append(line)
        if cur:
            yield "".join(cur)


def fetch_fide(api: str | None, raw_dir: Path, months: int | None = None, chunk_size: int = 200) -> dict:
    """FIDE-rated over-the-board games from the Lichess broadcast database (CC0), newest month first.
    Each month is filtered to raw_dir/<month>.pgn once, then posted to Citrine once if api is set."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(BROADCAST_LIST, headers=HEADERS)) as resp:
        urls = resp.read().decode().split()[:months]
    results = {}
    for url in urls:
        stem = url.rsplit("/", 1)[-1].removesuffix(".pgn.zst")
        pgn_path, posted = raw_dir / f"{stem}.pgn", raw_dir / f"{stem}.posted"
        if not pgn_path.exists():
            print(f"Streaming {stem}...", flush=True)
            seen = kept = 0
            tmp = pgn_path.with_suffix(".part")
            try:
                with tmp.open("w", encoding="utf-8") as out:
                    for game in broadcast_games(url):
                        seen += 1
                        if clean := fide_game(game):
                            out.write(clean)
                            kept += 1
            except Exception as e:
                print(f"  Failed {stem}: {e}", file=sys.stderr)
                results[stem] = {"error": str(e)}
                continue
            tmp.rename(pgn_path)
            print(f"  kept {kept} of {seen} games", flush=True)
        if api is None or posted.exists():
            results[stem] = {"posted": "earlier" if api else "not posted"}
            continue
        total = new = 0
        for chunk in chunk_pgn(pgn_path.read_text(encoding="utf-8"), chunk_size):
            try:
                res = post_json(f"{api}/games", {"pgn": chunk})
                total += len(res.get("games", []))
                new += res.get("new", 0)
            except Exception as e:
                print(f"  Chunk post error for {stem}: {e}", file=sys.stderr)
        posted.touch()
        results[stem] = {"games": total, "new": new}
        print(f"  posted {stem}: {total} games, {new} new", flush=True)
    return results


def export_dataset(api: str, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Exporting dataset to {out_path}...", flush=True)
    req = urllib.request.Request(f"{api}/export?format=jsonl")
    with urllib.request.urlopen(req) as resp, open(out_path, "wb") as f:
        while chunk := resp.read(65536):
            f.write(chunk)


def main():
    parser = argparse.ArgumentParser(description="Fetch chess dataset via Citrine API")
    parser.add_argument("--api", default=None, help="Citrine API base URL (default localhost:8000; "
                        "with --fide, games are only saved as PGN unless this is given)")
    parser.add_argument("--raw-dir", type=Path, default=None, help="Directory for raw downloads")
    parser.add_argument("--export", type=Path, default=None, help="Output JSONL export path")
    parser.add_argument("--chunk-size", type=int, default=200, help="PGN games per chunk")
    parser.add_argument("--fide", action="store_true", help="only FIDE-rated games from Lichess broadcasts")
    parser.add_argument("--months", type=int, default=None, help="with --fide: newest N months only")
    args = parser.parse_args()

    if args.fide:
        api = args.api and args.api.rstrip("/")
        fetch_fide(api, args.raw_dir or FIDE_RAW, args.months, args.chunk_size)
        if api:
            export_dataset(api, args.export or FIDE_EXPORT)
    else:
        api = (args.api or "http://localhost:8000").rstrip("/")
        fetch_lichess(api, LICHESS_USERS)
        fetch_pgnmentor(api, PGN_MENTOR_PLAYERS, args.raw_dir or DEFAULT_RAW, args.chunk_size)
        export_dataset(api, args.export or DEFAULT_EXPORT)
    print("Done!")


if __name__ == "__main__":
    main()
