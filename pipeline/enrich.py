"""Joins the extra free datasets (fetch_extra.py) onto the master entities. Called by build_master.py.

  dinesafe_since()   oldEstId -> first year inspected (2001-2023 archive) + establishment type
  bikeshare()        nearest Bike Share Toronto dock
  wikipedia()        Wikidata/Wikipedia link, founding year, page views, trends z-score
  opening_soon()     building permits turning a non-restaurant space into a restaurant (geocoded)
"""
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from er.match import Index, name_sim  # noqa: E402
from er.normalize import haversine_m, norm_name, split_address  # noqa: E402

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
log = lambda *a: print(*a, file=sys.stderr)  # noqa: E731


# ------------------------------------------------------------------------------ DineSafe archive
def dinesafe_since():
    """{old establishment id (int): (first_year, establishment_type)} from the 2001-2023 archive."""
    out = {}
    files = sorted((RAW / "dinesafe_hist").glob("*.csv"))
    for p in files:
        head = pd.read_csv(p, nrows=0, encoding="latin-1").columns
        col = {c.lower().strip(): c for c in head}
        idc = next((col[k] for k in col if "establishment id" in k or k in ("establishment_id", "estid")), None)
        dtc = next((col[k] for k in col if "inspection date" in k or k == "inspection_date"), None)
        tyc = next((col[k] for k in col if "establishment type" in k or k == "establishment_type"), None)
        if not idc or not dtc:
            log("  skip", p.name, list(head)[:8])
            continue
        cols = [c for c in (idc, dtc, tyc) if c]
        try:
            d = pd.read_csv(p, usecols=cols, encoding="latin-1", low_memory=False)
        except pd.errors.ParserError:      # a few archive files have unbalanced quotes: read row by row
            import csv
            with open(p, encoding="latin-1", newline="") as fh:
                rd = csv.reader((ln.replace('"', "") for ln in fh))
                hdr = next(rd)
                pos = [list(head).index(c) for c in cols]
                d = pd.DataFrame([[row[i] if i < len(row) else None for i in pos] for row in rd
                                  if len(row) == len(hdr)], columns=cols)
        d["y"] = pd.to_datetime(d[dtc], errors="coerce", format="mixed").dt.year
        g = d.dropna(subset=["y"]).groupby(idc).agg(y=("y", "min"), t=(tyc, "last") if tyc else ("y", "size"))
        for est, r in g.iterrows():
            try:
                k = int(est)
            except (TypeError, ValueError):
                continue
            if k not in out or r.y < out[k][0]:
                out[k] = (int(r.y), r.t if tyc else (out.get(k, (0, None))[1]))
            elif tyc and isinstance(r.t, str):
                out[k] = (out[k][0], r.t)
    log(f"dinesafe archive: {len(out)} establishments from {len(files)} files")
    return out


# ------------------------------------------------------------------------------ Bike Share
def bikeshare(ents):
    p = RAW / "bikeshare.json"
    if not p.exists():
        return
    st = [dict(name=s["name"], norm=s["name"], lat=s["lat"], lon=s["lon"]) for s in json.loads(p.read_text())]
    idx = Index(st)
    for e in ents:
        best = min(((haversine_m(e["lat"], e["lon"], st[i]["lat"], st[i]["lon"]), i) for i in idx.candidates(e)),
                   default=None)
        if best is None:  # nothing in the 3x3 grid (~330 m): fall back to a full scan
            best = min((haversine_m(e["lat"], e["lon"], s["lat"], s["lon"]), i) for i, s in enumerate(st))
        e["bike_station"], e["bike_min"] = st[best[1]]["name"].replace("  ", " "), round(best[0] * 1.3 / 80)


# ------------------------------------------------------------------------------ Wikipedia
def trends_z(views):
    """Last 30 days of page views vs the previous six 30-day blocks (Poisson-ish z, +1 smoothing)."""
    if len(views) < 120:
        return None
    blocks = [sum(views[max(0, len(views) - 30 * (k + 1)):len(views) - 30 * k]) for k in range(7)]
    last, prev = blocks[0], blocks[1:]
    mu = sum(prev) / len(prev)
    sd = max(math.sqrt(mu + 1), (sum((b - mu) ** 2 for b in prev) / len(prev)) ** 0.5)
    return max(-3.0, min(3.0, (last - mu) / sd))


def wikipedia(ents):
    p = RAW / "wikidata.json"
    if not p.exists():
        return 0
    items = json.loads(p.read_text())
    idx = Index(ents)
    n = 0
    for it in items:
        it_norm = norm_name(it["name"])
        cands = []
        for i in idx.candidates(dict(lat=it["lat"], lon=it["lon"])):
            e = ents[i]
            d = haversine_m(e["lat"], e["lon"], it["lat"], it["lon"])
            s = max([name_sim(it_norm, e["norm"])] + [name_sim(it_norm, a) for a in e.get("alt_norms", ())])
            if d <= 250 and s >= 85:
                cands.append((s - d / 20, e))
        if not cands:
            continue
        e = max(cands, key=lambda t: t[0])[1]
        v = it.get("views") or []
        e["wiki"] = dict(qid=it["qid"], url=it.get("article"), since=it.get("inception"),
                         pv30=sum(v[-30:]) if v else None, tz=trends_z(v))
        n += 1
    log("wikidata items linked:", n, "of", len(items))
    return n


# ------------------------------------------------------------------------------ Opening soon
RESTO_USE = re.compile(r"restaurant|eating|take.?out|cafe|café|bakery|bar\b|brew pub|food hall", re.I)
NAME_IN_DESC = re.compile(r"[\"“]([^\"”]{3,40})[\"”]")


def address_index():
    d = pd.read_csv(RAW / "address_points.csv", usecols=["ADDRESS_NUMBER", "LINEAR_NAME_FULL", "geometry"],
                    low_memory=False)
    idx = {}
    for num, street, g in d.itertuples(index=False):
        k = split_address(f"{num} {street}")
        if k[0] and k not in idx:
            try:
                lon, lat = json.loads(g)["coordinates"][0]
            except (ValueError, KeyError, IndexError, TypeError):
                continue
            idx[k] = (lat, lon)
    log("address points:", len(idx))
    return idx


def opening_soon(ents, today=None):
    p = RAW / "permits_active.csv"
    if not p.exists():
        return []
    today = today or date.today()
    d = pd.read_csv(p, low_memory=False)
    d["issued"] = pd.to_datetime(d.ISSUED_DATE, errors="coerce")
    d["applied"] = pd.to_datetime(d.APPLICATION_DATE, errors="coerce")
    d["when"] = d.issued.fillna(d.applied)
    use_to = d.PROPOSED_USE.fillna("").str.contains(RESTO_USE) & \
        ~d.PROPOSED_USE.fillna("").str.contains(r"production|manufactur|industrial|warehouse|grocery", case=False)
    use_from = d.CURRENT_USE.fillna("").str.contains(RESTO_USE)
    good_status = ~d.STATUS.fillna("").str.contains("Refus|Revoc|Cancel|Closed|Not Started", case=False)
    recent = d["when"] >= pd.Timestamp(today - timedelta(days=540))
    c = d[use_to & ~use_from & good_status & recent & d.PERMIT_TYPE.str.contains("Building|New", na=False)]
    if c.empty:
        return []
    addr = address_index()
    by_addr = {}
    for e in ents:
        if e.get("housenum") and e.get("street"):
            by_addr.setdefault((e["housenum"], e["street"]), []).append(e)
    out, seen = [], set()
    for r in c.sort_values("when", ascending=False).itertuples(index=False):
        street = " ".join(str(x) for x in (r.STREET_NAME, r.STREET_TYPE, r.STREET_DIRECTION)
                          if isinstance(x, str) and x.strip())
        key = split_address(f"{r.STREET_NUM} {street}")
        if not key[0] or key in seen or key not in addr:
            continue
        seen.add(key)
        when = r.when.date().isoformat()
        # already open? a food premises at the address inspected after the permit date
        if any((e.get("dinesafe") or {}).get("last", "") >= when for e in by_addr.get(key, [])):
            continue
        m = NAME_IN_DESC.search(r.DESCRIPTION or "")
        lat, lon = addr[key]
        out.append(dict(a=f"{r.STREET_NUM} {street.title()}", la=round(lat, 6), lo=round(lon, 6), d=when,
                        st=str(r.STATUS).strip(), use=str(r.PROPOSED_USE)[:60], n=m.group(1).strip() if m else None,
                        desc=re.sub(r"\s+", " ", str(r.DESCRIPTION or ""))[:220], pn=str(r.PERMIT_NUM)))
    log("opening soon (permits):", len(out))
    return out
