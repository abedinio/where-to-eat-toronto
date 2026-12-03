"""O11 news buzz from the GDELT DOC 2.0 API (free; full-text news search over a rolling ~3 months).

Stores counts + up to 3 article URLs per restaurant in data/buzz/gdelt.json — never article text.
Only distinctive names are queried (common/generic names would match unrelated news).
GDELT asks for at most one request every 5 seconds; we wait 6 s and back off on refusals.

Note: DOC 2.0 only searches the last 3 months, so the momentum baseline is news_90d/3 (not 365d/12).
"""
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buzz_names import distinctive  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "buzz" / "gdelt.json"
API = "https://api.gdeltproject.org/api/v2/doc/doc"
MAX_AGE_DAYS = 6  # re-query a restaurant at most weekly


def candidates(limit):
    d = pd.read_parquet(ROOT / "data" / "restaurants.parquet")
    is_crit = d.K.notna() | d.opentable_top100
    d = d[[(c or not ch) and distinctive(n, critic=bool(c)) for n, c, ch in zip(d.name, is_crit, d.chain)]]
    crit = d[d.K.notna() | d.opentable_top100]
    new = d[d.is_new & (d.sources.map(len) >= 2)].sort_values("first_seen", ascending=False)
    pick = pd.concat([crit, new]).drop_duplicates("rid").head(limit)
    return list(zip(pick.rid, pick.name))


def query(name):
    q = f'"{name}" Toronto'
    for attempt in range(4):
        r = requests.get(API, params=dict(query=q, mode="artlist", maxrecords=250, timespan="3months",
                                          format="json", sort="datedesc"), timeout=60)
        if r.status_code == 200 and r.text.lstrip().startswith("{"):
            return r.json().get("articles", [])
        if "limit requests" in r.text or r.status_code == 429:
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 200 and not r.text.strip():
            return []
        print("  gdelt:", r.status_code, r.text[:120], file=sys.stderr)
        return None
    return None


def main(limit=250):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cache = json.loads(OUT.read_text()) if OUT.exists() else {}
    now = datetime.now(timezone.utc)
    todo = [(rid, n) for rid, n in candidates(limit)
            if rid not in cache or (now - datetime.fromisoformat(cache[rid]["at"])).days > MAX_AGE_DAYS]
    print(f"GDELT: {len(todo)} restaurants to query (~{len(todo) * 6 // 60} min)", file=sys.stderr)
    for k, (rid, name) in enumerate(todo):
        arts = query(name)
        time.sleep(6)
        if arts is None:
            continue
        n30 = n90 = 0
        links = []
        for a in arts:
            try:
                dt = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            except (KeyError, ValueError):
                continue
            age = (now - dt).days
            n90 += age <= 90
            n30 += age <= 30
            if len(links) < 3:
                links.append([a.get("url"), a.get("domain"), dt.date().isoformat()])
        cache[rid] = dict(name=name, n30=n30, n90=n90, links=links, at=now.isoformat())
        if k % 10 == 0:
            OUT.write_text(json.dumps(cache, indent=0))
            print(f"  {k + 1}/{len(todo)} {name}: 30d={n30} 90d={n90}", file=sys.stderr)
    OUT.write_text(json.dumps(cache, indent=0))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 250)
