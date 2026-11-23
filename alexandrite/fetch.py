"""Fetch chess games via Citrine API and export to JSONL."""

import argparse
import json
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


def export_dataset(api: str, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Exporting dataset to {out_path}...", flush=True)
    req = urllib.request.Request(f"{api}/export?format=jsonl")
    with urllib.request.urlopen(req) as resp, open(out_path, "wb") as f:
        while chunk := resp.read(65536):
            f.write(chunk)


def main():
    parser = argparse.ArgumentParser(description="Fetch chess dataset via Citrine API")
    parser.add_argument("--api", default="http://localhost:8000", help="Citrine API base URL")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW, help="Directory for raw downloads")
    parser.add_argument("--export", type=Path, default=DEFAULT_EXPORT, help="Output JSONL export path")
    parser.add_argument("--chunk-size", type=int, default=200, help="PGN games per chunk")
    args = parser.parse_args()

    api = args.api.rstrip("/")
    fetch_lichess(api, LICHESS_USERS)
    fetch_pgnmentor(api, PGN_MENTOR_PLAYERS, args.raw_dir, args.chunk_size)
    export_dataset(api, args.export)
    print("Done!")


if __name__ == "__main__":
    main()
