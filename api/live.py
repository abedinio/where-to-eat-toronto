"""Live crowd ratings for a shortlist (SPEC §1, §2B, §5). Phase 2.

Storage rules enforced here:
  * Google: only place_id is written (data/external_ids.json). Rating/count/price live in memory for
    the request and are returned to the browser — never written to disk or a DB.
  * Yelp: optional in-memory cache with TTL <= providers.yaml cache_ttl_hours (24 h max).
  * Tripadvisor: shown side by side only (blend: false); never cached.
  * A per-provider monthly call counter (counts only) backs the budget guard.
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "config" / "providers.yaml").read_text())
IDS_PATH = ROOT / "data" / "external_ids.json"
USAGE_PATH = ROOT / "data" / "usage.json"
KEYS = {"google": "GOOGLE_MAPS_API_KEY", "yelp": "YELP_API_KEY", "tripadvisor": "TRIPADVISOR_API_KEY"}
_lock = threading.Lock()


# ------------------------------------------------------------------------------------ budget guard
class Budget:
    """Counts calls per provider per month; refuses calls once projected spend passes budget_usd."""

    def __init__(self, path=USAGE_PATH, cfg=CFG, now=datetime.now):
        self.path, self.cfg, self.now = path, cfg, now
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def _month(self):
        return self.now().strftime("%Y-%m")

    def used(self, p):
        return self.data.get(self._month(), {}).get(p, 0)

    def projected_cost(self, p, extra=0):
        c = self.cfg[p]
        billable = max(0, self.used(p) + extra - c.get("free_calls_per_month", 0))
        return billable * c.get("usd_per_1000", 0) / 1000

    def allow(self, p, n=1):
        return self.projected_cost(p, n) <= self.cfg[p].get("budget_usd", 0) + 1e-9

    def record(self, p, n=1):
        with _lock:
            m = self.data.setdefault(self._month(), {})
            m[p] = m.get(p, 0) + n
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data))   # counts only


def enabled():
    return {p: bool(CFG[p].get("enabled") and os.environ.get(KEYS[p])) for p in KEYS}


# ------------------------------------------------------------------------------------ id store (allowed)
def load_ids():
    return json.loads(IDS_PATH.read_text()) if IDS_PATH.exists() else {}


def save_ids(ids):
    with _lock:
        IDS_PATH.write_text(json.dumps(ids, indent=0))


# ------------------------------------------------------------------------------------ Google (Places API New)
def google_find_id(r, key):
    """Text Search Essentials (IDs Only) — a free SKU. Returns place_id or None."""
    body = {"textQuery": f"{r['n']} {r.get('a') or ''} Toronto",
            "locationBias": {"circle": {"center": {"latitude": r["la"], "longitude": r["lo"]},
                                        "radius": float(CFG["google"]["match_max_m"])}},
            "maxResultCount": 1}
    res = requests.post("https://places.googleapis.com/v1/places:searchText", json=body, timeout=CFG["timeout_s"],
                        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": "places.id"})
    if res.status_code != 200:
        return None
    places = res.json().get("places") or []
    return places[0]["id"] if places else None
    # Distance check: IDs-only responses carry no location; the 75 m location bias + name query is the
    # match rule. Store confidence "bias" so a later Essentials Details call can verify if needed.


def google_details(place_id, key):
    res = requests.get(f"https://places.googleapis.com/v1/places/{place_id}", timeout=CFG["timeout_s"],
                       headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": CFG["google"]["field_mask"]})
    if res.status_code != 200:
        return None
    j = res.json()
    return {"rating": j.get("rating"), "count": j.get("userRatingCount", 0), "priceLevel": j.get("priceLevel"),
            "url": j.get("googleMapsUri"), "openNow": (j.get("currentOpeningHours") or {}).get("openNow"),
            "attribution": "Google Maps"}


# ------------------------------------------------------------------------------------ Yelp (optional)
_yelp_cache = {}


def yelp_lookup(r, key):
    ttl = min(24, CFG["yelp"].get("cache_ttl_hours", 24)) * 3600
    hit = _yelp_cache.get(r["id"])
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    res = requests.get("https://api.yelp.com/v3/businesses/search", timeout=CFG["timeout_s"],
                       headers={"Authorization": f"Bearer {key}"},
                       params={"term": r["n"], "latitude": r["la"], "longitude": r["lo"], "radius": 100, "limit": 1})
    if res.status_code != 200:
        return None
    b = (res.json().get("businesses") or [None])[0]
    out = b and {"rating": b.get("rating"), "count": b.get("review_count", 0), "price": b.get("price"),
                 "url": b.get("url"), "id": b.get("id"), "attribution": "Yelp"}
    _yelp_cache[r["id"]] = (time.time(), out)   # in memory only
    return out


# ------------------------------------------------------------------------------------ Tripadvisor (show-only)
def tripadvisor_lookup(r, key, ids):
    loc = ids.get("tripadvisor")
    base = "https://api.content.tripadvisor.com/api/v1/location"
    if not loc:
        res = requests.get(f"{base}/search", timeout=CFG["timeout_s"], headers={"accept": "application/json"},
                           params={"key": key, "searchQuery": r["n"], "latLong": f"{r['la']},{r['lo']}",
                                   "category": "restaurants", "radius": 0.1, "radiusUnit": "km"})
        data = (res.json().get("data") or []) if res.status_code == 200 else []
        if not data:
            return None, None
        loc = data[0]["location_id"]
    res = requests.get(f"{base}/{loc}/details", timeout=CFG["timeout_s"], params={"key": key},
                       headers={"accept": "application/json"})
    if res.status_code != 200:
        return None, loc
    j = res.json()
    return {"rating": float(j["rating"]) if j.get("rating") else None, "count": int(j.get("num_reviews") or 0),
            "url": j.get("web_url"), "attribution": "Tripadvisor", "blend": CFG["tripadvisor"].get("blend", False)}, loc


# ------------------------------------------------------------------------------------ orchestration
def live_for(rows, budget=None):
    """rows: list of restaurant dicts (web format). Returns ({rid: {provider: payload}}, note)."""
    budget = budget or Budget()
    on = enabled()
    ids = load_ids()
    results, notes = {}, []
    rows = rows[:int(yaml.safe_load((ROOT / "config" / "score.yaml").read_text())["shortlist_n"])]

    def one(r):
        out, rid = {}, r["id"]
        mine = ids.setdefault(rid, {})
        if on["google"]:
            key = os.environ[KEYS["google"]]
            if "google" not in mine:
                mine["google"] = google_find_id(r, key)          # free IDs-only SKU
            if mine.get("google") and budget.allow("google"):
                budget.record("google")
                out["google"] = google_details(mine["google"], key)
            elif mine.get("google"):
                notes.append("Google budget reached")
        if on["yelp"] and budget.allow("yelp"):
            budget.record("yelp")
            y = yelp_lookup(r, os.environ[KEYS["yelp"]])
            if y:
                mine["yelp"] = y.pop("id", None)
                out["yelp"] = y
        if on["tripadvisor"] and budget.allow("tripadvisor", 2):
            budget.record("tripadvisor", 2)
            t, loc = tripadvisor_lookup(r, os.environ[KEYS["tripadvisor"]], mine)
            if loc:
                mine["tripadvisor"] = loc
            if t:
                out["tripadvisor"] = t
        return rid, out

    with ThreadPoolExecutor(max_workers=8) as ex:
        for rid, out in ex.map(one, rows):
            results[rid] = out
    save_ids(ids)   # IDs only
    note = "; ".join(sorted(set(notes))) or None
    return results, note
