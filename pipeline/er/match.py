"""Entity resolution: link records from different sources that describe the same restaurant.

Blocking: ~110 m grid cells (3x3 neighbourhood searched), so pairs further than ~110-220 m apart
are never compared unless they share a phone number (phone index).
Scoring: a weighted rule (splink is optional and not required at this scale):
    name similarity (rapidfuzz token_set_ratio + ratio), street number, phone, website domain, distance.
Branches of a chain stay separate because a same-name pair must also be within 75 m.
"""
from collections import defaultdict

from rapidfuzz import fuzz

from .normalize import haversine_m

CELL_LAT, CELL_LON = 0.001, 0.0014  # ~111 m x ~113 m at Toronto's latitude


def name_sim(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 100.0
    ts = fuzz.token_set_ratio(a, b)
    r = fuzz.ratio(a, b)
    # token_set_ratio is 100 for any subset ("lee" vs "lee garden"): temper it with plain ratio
    short = min(len(a), len(b))
    if short <= 4:
        return r
    return max(r, 0.6 * ts + 0.4 * r) if ts < 100 else max(r, 88.0 if short >= 6 else 80.0)


def pair_score(a, b):
    """Return (accept: bool, score: float, features: dict) for two record dicts."""
    d = haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])
    ns = name_sim(a["norm"], b["norm"])
    ph = bool(a.get("phone") and a.get("phone") == b.get("phone"))
    hn = bool(a.get("housenum") and a.get("housenum") == b.get("housenum"))
    dom = bool(a.get("domain") and a.get("domain") == b.get("domain")
               and a["domain"] not in GENERIC_DOMAINS)
    accept = ((d <= 75 and ns >= 85)
              or (d <= 150 and ns >= 70 and (ph or hn or dom))
              or (d <= 40 and hn and ns >= 55)
              or (d <= 400 and ph and ns >= 50))
    score = ns + 30 * ph + 15 * hn + 10 * dom - d / 5
    return accept, score, dict(dist=d, name_sim=ns, phone=ph, housenum=hn, domain=dom)


GENERIC_DOMAINS = {"facebook.com", "instagram.com", "linktr.ee", "google.com", "yelp.com",
                   "ubereats.com", "doordash.com", "skipthedishes.com", "sites.google.com",
                   "business.site", "square.site", "wixsite.com", "order.online"}


class Index:
    def __init__(self, records):
        self.records = records
        self.grid = defaultdict(list)
        self.by_phone = defaultdict(list)
        for i, r in enumerate(records):
            self.grid[self.cell(r)].append(i)
            if r.get("phone"):
                self.by_phone[r["phone"]].append(i)

    @staticmethod
    def cell(r):
        return int(r["lat"] // CELL_LAT), int(r["lon"] // CELL_LON)

    def add(self, r):
        i = len(self.records)
        self.records.append(r)
        self.grid[self.cell(r)].append(i)
        if r.get("phone"):
            self.by_phone[r["phone"]].append(i)
        return i

    def candidates(self, r):
        cy, cx = self.cell(r)
        out = set()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                out.update(self.grid.get((cy + dy, cx + dx), ()))
        if r.get("phone"):
            out.update(self.by_phone.get(r["phone"], ()))
        return out


def link(base_records, new_records, one_to_one=True):
    """Match each new record to at most one base record.

    Returns list of (new_idx, base_idx or None, features) — greedy by descending score,
    so with one_to_one each base record is claimed once.
    """
    idx = Index(list(base_records))
    proposals = []
    for j, r in enumerate(new_records):
        for i in idx.candidates(r):
            ok, s, feat = pair_score(idx.records[i], r)
            if ok:
                proposals.append((s, j, i, feat))
    proposals.sort(key=lambda t: -t[0])
    taken_base, taken_new, out = set(), set(), {}
    for s, j, i, feat in proposals:
        if j in taken_new or (one_to_one and i in taken_base):
            continue
        taken_new.add(j)
        taken_base.add(i)
        out[j] = (i, feat)
    return [(j, out.get(j, (None, None))[0], out.get(j, (None, None))[1]) for j in range(len(new_records))]


def dedupe(records, max_dist=40, min_sim=92):
    """Collapse near-identical duplicates inside one source. Returns list of cluster ids."""
    idx = Index(list(records))
    parent = list(range(len(records)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for j, r in enumerate(records):
        for i in idx.candidates(r):
            if i >= j:
                continue
            o = records[i]
            if haversine_m(r["lat"], r["lon"], o["lat"], o["lon"]) <= max_dist and \
                    name_sim(r["norm"], o["norm"]) >= min_sim:
                parent[find(j)] = find(i)
    return [find(i) for i in range(len(records))]
