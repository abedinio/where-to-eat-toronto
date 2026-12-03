"""O11 local food-media buzz from public RSS feeds.

Headlines are matched against distinctive restaurant names in memory; only (rid, url, date)
is persisted (data/buzz/rss_seen.json accumulates across runs, so counts grow over time).
Output: data/buzz/rss.json {rid: {n30, n90, links}}.
"""
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buzz_names import FOOD_CONTEXT, distinctive  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BUZZ = ROOT / "data" / "buzz"
FEEDS = {
    "streetsoftoronto.com": "https://streetsoftoronto.com/feed/",
    "nowtoronto.com": "https://nowtoronto.com/feed/",
    "torontolife.com": "https://torontolife.com/feed/",
    "cp24.com": "https://www.cp24.com/arc/outboundfeeds/rss/?outputType=xml",
    "dailyhive.com": "https://dailyhive.com/feed/toronto",
    "blogto.com": "https://feeds.feedburner.com/blogto",
    "narcity.com": "https://www.narcity.com/feeds/toronto.rss",
    "tastet.ca": "https://tastet.ca/en/feed/",
    "ediblecommunities.com": "https://ediblecommunities.com/toronto/feed/",
}
UA = {"User-Agent": "where-to-eat-toronto/0.1 (personal open-data dashboard; RSS reader)"}


PAGED = {"streetsoftoronto.com", "nowtoronto.com", "torontolife.com", "dailyhive.com", "tastet.ca",
         "ediblecommunities.com"}  # WordPress ?paged=N
NEEDS_TORONTO = {"tastet.ca"}   # national/Quebec outlet: count an item only if it mentions Toronto
BACKFILL_DAYS = 100
MAX_PAGES = 40


def fetch_items():
    items = []
    for dom, url in FEEDS.items():
        page, n = 1, 0
        while page <= (MAX_PAGES if dom in PAGED else 1):
            u = url if page == 1 else f"{url}{'&' if '?' in url else '?'}paged={page}"
            got, oldest = _fetch_one(dom, u, items)
            n += got
            if not got or oldest is None or (datetime.now(timezone.utc) - oldest).days > BACKFILL_DAYS:
                break
            page += 1
            time.sleep(1.0)
        print(f"  {dom}: {n} items ({page} page{'s' if page > 1 else ''})", file=sys.stderr)
    return items


def _fetch_one(dom, url, items):
    n, oldest = 0, None
    if True:
        try:
            r = requests.get(url, headers=UA, timeout=30)
            if r.status_code != 200:
                print(f"  {dom}: HTTP {r.status_code} for {url}", file=sys.stderr)
                return 0, None
            try:
                root = ET.fromstring(r.content)
            except ET.ParseError:       # e.g. blogTO: namespace prefixes used without a declaration
                txt = re.sub(r"<(/?)[A-Za-z]+:", r"<\1", r.text)
                root = ET.fromstring(re.sub(r"\s[A-Za-z]+:([A-Za-z]+=)", r" \1", txt).encode())
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")[:600]
                link = (it.findtext("link") or "").strip()
                try:
                    dt = parsedate_to_datetime(it.findtext("pubDate"))
                except (TypeError, ValueError):
                    dt = datetime.now(timezone.utc)
                items.append((dom, title + " " + desc, link, dt))
                n += 1
                oldest = dt if oldest is None or dt < oldest else oldest
        except Exception as e:
            print(f"  {dom}: {e}", file=sys.stderr)
    return n, oldest


def main():
    BUZZ.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(ROOT / "data" / "restaurants.parquet")
    crit = d.K.notna() | d.opentable_top100
    keep = [(rid, n, c) for rid, n, c, ch in zip(d.rid, d.name, crit, d.chain)
            if (c or not ch) and distinctive(n, critic=bool(c))]
    # token index: first significant token -> [(rid, compiled pattern)]
    index = {}
    for rid, n, _ in keep:
        toks = re.findall(r"\w+", n.lower())
        key = next((t for t in toks if t not in ("the", "and")), toks[0] if toks else "")
        index.setdefault(key, []).append((rid, re.compile(r"(?<!\w)" + re.escape(n) + r"(?!\w)", re.I)))
    print(f"matching against {len(keep)} distinctive names", file=sys.stderr)
    seen_p = BUZZ / "rss_seen.json"
    seen = json.loads(seen_p.read_text()) if seen_p.exists() and "--reset" not in sys.argv else {}
    for dom, text, link, dt in fetch_items():
        if not FOOD_CONTEXT.search(text) or (dom in NEEDS_TORONTO and "toronto" not in text.lower()):
            continue
        for tok in set(re.findall(r"\w+", text.lower())):
            for rid, p in index.get(tok, ()):
                if p.search(text):
                    seen.setdefault(rid, {})[link] = [dom, dt.date().isoformat()]
    seen_p.write_text(json.dumps(seen))
    now = datetime.now(timezone.utc).date()
    out = {}
    for rid, links in seen.items():
        ages = [(now - datetime.fromisoformat(v[1]).date()).days for v in links.values()]
        lk = sorted(([u, v[0], v[1]] for u, v in links.items()), key=lambda x: x[2], reverse=True)
        out[rid] = dict(n30=sum(a <= 30 for a in ages), n90=sum(a <= 90 for a in ages), links=lk[:3])
    (BUZZ / "rss.json").write_text(json.dumps(out))
    print(f"RSS: {len(out)} restaurants mentioned", file=sys.stderr)


if __name__ == "__main__":
    main()
