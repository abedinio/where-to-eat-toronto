"""Phase 2: pre-match restaurants to Google place IDs with Text Search Essentials (IDs Only) — a free,
unlimited SKU (R18). Only the place_id is stored (allowed indefinitely, R1/R2): data/external_ids.json.

    GOOGLE_MAPS_API_KEY=... .venv/bin/python pipeline/ids_google.py [limit]

By default matches critic-listed and multi-source places first; the live endpoint also matches lazily.
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.live import google_find_id, load_ids, save_ids  # noqa: E402


def main(limit=2000):
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise SystemExit("set GOOGLE_MAPS_API_KEY")
    rows = json.loads((ROOT / "web" / "data" / "restaurants.json").read_text())
    rows.sort(key=lambda r: (r.get("K") is None, -len(r.get("src", []))))
    ids = load_ids()
    done = 0
    for r in rows:
        if done >= limit:
            break
        if "google" in ids.get(r["id"], {}):
            continue
        ids.setdefault(r["id"], {})["google"] = google_find_id(r, key)
        done += 1
        if done % 50 == 0:
            save_ids(ids)
            print(done, file=sys.stderr)
        time.sleep(0.05)
    save_ids(ids)
    print(f"matched {done} places; {sum(1 for v in ids.values() if v.get('google'))} have a place_id")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
