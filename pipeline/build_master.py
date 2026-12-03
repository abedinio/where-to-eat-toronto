"""Build the stored master list (open data + critic facts + buzz) and the web data file.

Inputs  : data/raw/* (fetch_*.py), data/critics/*.csv, data/buzz/*.json (optional), data/overrides.csv
Outputs : data/restaurants.parquet         master table (no platform ratings — none are stored)
          data/osm_attributes.parquet      OSM-derived columns (ODbL, kept separate)
          data/dinesafe_history.parquet    per-establishment inspection history
          data/critic_links.csv            critic row -> rid review sheet
          web/data/restaurants.json        compact file the dashboard loads
          web/data/meta.json               build date, counts, source dates
"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from er.match import dedupe, link, name_sim  # noqa: E402
from er.normalize import domain, haversine_m, norm_name, phone10, split_address  # noqa: E402
import enrich  # noqa: E402
import score as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW, DATA, WEB = ROOT / "data" / "raw", ROOT / "data", ROOT / "web" / "data"
TODAY = date.today()
log = lambda *a: print(*a, file=sys.stderr)  # noqa: E731

# ------------------------------------------------------------------------------------------- taxonomy
TAX = list(csv.DictReader(open(Path(__file__).parent / "taxonomy" / "cuisines.csv")))
TAX.sort(key=lambda r: (int(r["priority"]), -len(r["keyword"])))

FOOD_BASIC = {"restaurant", "casual_eatery", "coffee_shop", "bar", "fast_food_restaurant", "cafe",
              "non_alcoholic_beverage_venue", "smoothie_juice_bar", "food_service", "lounge", "brewery",
              "bakery", "dessert_shop", "pub", "winery", "food_court", "ice_cream_shop", "tea_room",
              "food_truck", "bagel_shop", "donut_shop"}
NOT_FOOD_CAT = re.compile(r"store|market|grocery|supermarket|wholesale|distributor|catering|delivery|"
                          r"butcher|supplier|manufactur|vending|convenience|liquor|farm|food_bank|meal_kit")
VENUE = [("bar", re.compile(r"bar|pub|lounge|brewery|winery|tavern|biergarten|gastropub")),
         ("cafe", re.compile(r"coffee|cafe|tea|bubble|juice|smoothie")),
         ("bakery", re.compile(r"bakery|patisserie|bagel|donut|doughnut")),
         ("dessert", re.compile(r"dessert|ice_cream|gelato|frozen_yogurt|chocolat")),
         ("fast_food", re.compile(r"fast_food|food_court|food_truck"))]
RESTO_KW = re.compile(r"restaurant|resto|cafe|café|bistro|grill|kitchen|pizza|sushi|bar\b|pub\b|"
                      r"diner|eatery|tavern|ramen|pho|shawarma|burger|taco|noodle|bbq|thai|curry|"
                      r"trattoria|osteria|izakaya|brasserie|cantina|bakery|coffee|tea\b|dumpling", re.I)
DINESAFE_EXCLUDE = re.compile(r"school|hospital|daycare|day care|nursing|retirement|long term|church|"
                              r"supermarket|grocer|convenience|food bank|pharmacy|shoppers|walmart|"
                              r"loblaw|metro\b|no frills|sobeys|food basics|freshco|costco|"
                              r"\bcamp\b|community cent|arena|cinema|theatre|hotel kitchen", re.I)


def cuisines_from(tokens):
    """tokens: list of strings like 'sushi_restaurant', 'japanese;sushi'. Return ordered unique cuisines."""
    blob = " " + " ".join(t.lower().replace(";", " ").replace(",", " ") for t in tokens if t) + " "
    blob = blob.replace("_restaurant", " ")
    out = []
    for r in TAX:
        kw = r["keyword"]
        if re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", blob) and r["cuisine"] not in out:
            out.append(r["cuisine"])
    if "Latin American" in out or "Canadian & Contemporary" in out:
        out = [c for c in out if c != "American"]
    # drop generic parents when a child is present (e.g. "Japanese" when "Japanese – Sushi")
    out = [c for c in out if not any(o != c and o.startswith(c + " –") for o in out)]
    generic = {"Pub & Bar", "Fast Food", "Coffee & Tea"}
    if len(out) > 1:
        out = [c for c in out if c not in generic] or out
    return out[:3]


def venue_type(tokens):
    blob = " ".join(t for t in tokens if t).lower()
    for v, rx in VENUE:
        if rx.search(blob):
            return v
    return "restaurant"


# ------------------------------------------------------------------------------------------- loaders
def load_boundaries():
    nb = json.load(open(RAW / "neighbourhoods.geojson"))["features"]
    wd = json.load(open(RAW / "wards.geojson"))["features"]
    nb_geoms = [shape(f["geometry"]) for f in nb]
    wd_geoms = [shape(f["geometry"]) for f in wd]
    return (STRtree(nb_geoms), nb_geoms, [f["properties"]["AREA_NAME"] for f in nb],
            STRtree(wd_geoms), wd_geoms, [f["properties"]["AREA_NAME"] for f in wd])


def locate(tree, geoms, names, lon, lat):
    p = Point(lon, lat)
    for i in tree.query(p):
        if geoms[i].contains(p):
            return names[i]
    return None


def rec(src, sid, name, lat, lon, phone=None, address=None, website=None, **extra):
    num, street = split_address(address)
    return dict(src=src, sid=str(sid), name=name, norm=norm_name(name), lat=float(lat), lon=float(lon),
                phone=phone10(phone), address=address, housenum=num, street=street,
                domain=domain(website), website=website, **extra)


def load_overture():
    d = pd.read_parquet(RAW / "overture.parquet")
    top = d.hierarchy.map(lambda h: h[0] if h is not None and len(h) else None)
    keep = (top == "food_and_drink") & (d.basic_category.isin(FOOD_BASIC) | d.category.str.contains(
        "restaurant|cafe|coffee|bar|pub|bakery|eatery|diner|bistro", na=False))
    keep &= ~d.category.fillna("").str.contains(NOT_FOOD_CAT)
    keep &= d.operating_status.fillna("open").eq("open")
    d = d[keep & d.name.notna()]
    log("overture food-service:", len(d))
    out = []
    for r in d.itertuples(index=False):
        toks = [r.category or "", r.basic_category or ""] + list(r.alt_categories if r.alt_categories is not None else [])
        out.append(rec("overture", r.id, r.name, r.lat, r.lon, r.phone, r.address, r.website,
                       brand=r.brand, confidence=float(r.confidence or 0), cat_tokens=toks,
                       ov_source=r.source_dataset, ov_license=r.license))
    return out


def load_osm():
    els = json.load(open(RAW / "osm.json"))["elements"]
    out = []
    for e in els:
        t = e.get("tags", {})
        if not t.get("name"):
            continue
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        if lat is None:
            continue
        addr = " ".join(x for x in [t.get("addr:housenumber"), t.get("addr:street")] if x) or None
        out.append(rec("osm", f"{e['type'][0]}{e['id']}", t["name"], lat, lon,
                       t.get("phone") or t.get("contact:phone"), addr,
                       t.get("website") or t.get("contact:website"), tags=t, brand=t.get("brand"),
                       cat_tokens=[t.get("amenity", ""), t.get("cuisine", "")]))
    log("osm named food amenities:", len(out))
    return out


def load_dinesafe():
    d = pd.read_csv(RAW / "dinesafe.csv", low_memory=False)
    d["inspectionDate"] = pd.to_datetime(d.inspectionDate, errors="coerce")
    d = d.dropna(subset=["latitude", "longitude", "inspectionDate"])
    window_start = d.inspectionDate.min().date()
    insp = (d.groupby(["estId", "inspectionDate"])
            .agg(status=("inspectionStatus", "first"),
                 crucial=("severity", lambda s: int((s == "C - Crucial").sum())),
                 significant=("severity", lambda s: int((s == "S - Significant").sum())),
                 minor=("severity", lambda s: int((s == "M - Minor").sum())),
                 fined=("amountFined", lambda s: float(pd.to_numeric(s, errors="coerce").fillna(0).sum())))
            .reset_index().sort_values(["estId", "inspectionDate"]))
    last = d.sort_values("inspectionDate").groupby("estId").tail(1).set_index("estId")
    g = insp.groupby("estId")
    first_dt, last_dt = g.inspectionDate.min(), g.inspectionDate.max()
    t = pd.Timestamp(TODAY)
    closed_12m = insp[(insp.status == "Closed") & (insp.inspectionDate >= t - pd.Timedelta(days=365))].estId.unique()
    cond_6m = insp[(insp.status == "Conditional Pass") & (insp.inspectionDate >= t - pd.Timedelta(days=183))].estId.unique()
    hist = {k: [dict(date=r.inspectionDate.strftime("%Y-%m-%d"), status=r.status, c=r.crucial,
                     s=r.significant, m=r.minor, fine=r.fined) for r in v.itertuples()]
            for k, v in insp.groupby("estId")}
    out = []
    for est, r in last.iterrows():
        out.append(rec("dinesafe", est, r.estName, r.latitude, r.longitude, r.phone, r.address,
                       dinesafe=dict(est_id=est, olds=[int(r.oldEstId)] if pd.notna(r.oldEstId) else [],
                                     first=first_dt[est].strftime("%Y-%m-%d"),
                                     last=last_dt[est].strftime("%Y-%m-%d"),
                                     last_status=r.inspectionStatus,
                                     closed_12m=est in set(closed_12m), conditional_6m=est in set(cond_6m)),
                       history=hist.get(est, [])))
    log("dinesafe establishments:", len(out), "window starts", window_start)
    return out, window_start, insp


def load_cafeto():
    feats = json.load(open(RAW / "cafeto.geojson"))["features"]
    out = []
    for f in feats:
        p = f["properties"]
        g = f.get("geometry")
        if not g:
            continue
        c = shape(g).centroid
        out.append(dict(name=p.get("OPERATOR_NAME"), norm=norm_name(p.get("OPERATOR_NAME")),
                        address=p.get("BUSINESS_ADDRESS") or p.get("MUNICIPAL_ADDRESS"),
                        kind=p.get("CATEGORY") or p.get("INTERVENTION_TYPE"), lat=c.y, lon=c.x))
    return out


def load_licences():
    d = pd.read_csv(RAW / "business_licences.csv", low_memory=False, encoding="latin-1", dtype=str)
    d = d[d.Category.isin(["EATING ESTABLISHMENT", "SIDEWALK CAFE"]) & d["Cancel Date"].isna()]
    out = defaultdict(list)
    for cat, name, issued, addr, cond in zip(d.Category, d["Operating Name"], d.Issued.fillna(""),
                                             d["Licence Address Line 1"], d.Conditions.fillna("")):
        num, street = split_address(addr)
        if not num:
            continue
        cond = cond.upper()
        out[(num, street)].append(dict(norm=norm_name(name), conditions=cond,
                                       issued=issued[-4:] if issued[-4:].isdigit() else "",
                                       patio=cat == "SIDEWALK CAFE" or "PATIO ON PRIVATE" in cond
                                       or "CAFE ON PUBLIC" in cond,
                                       seats_over_30="CAPACITY OVER 30" in cond, no_seating="NO SEATING" in cond))
    return out


def load_stations():
    return pd.read_csv(RAW / "ttc_stations.csv").to_dict("records")


# ------------------------------------------------------------------------------------------- critics
CRITIC_COLS = ["list", "name", "distinction", "rank", "score", "year", "city", "new_entry", "source_url"]


def load_critics():
    rows = []
    for p in sorted((DATA / "critics").glob("*.csv")):
        rows += list(csv.DictReader(open(p)))
    return rows


def load_overrides():
    p = DATA / "overrides.csv"
    if not p.exists():
        return []
    return [r for r in csv.DictReader(open(p)) if not (r.get("kind") or "").startswith("#")]


def link_critics(critics, ents, overrides):
    """Return {rid: [critic rows]} and a review sheet."""
    by_norm = defaultdict(list)
    for e in ents:
        by_norm[e["norm"]].append(e)
        for alias in e.get("alt_norms", ()):
            by_norm[alias].append(e)
    ov = defaultdict(list)
    for o in overrides:
        if o["kind"] == "critic_link":
            ov[o["value1"].lower()].append(o)
    linked, sheet = defaultdict(list), []
    for c in critics:
        if c["city"] and c["city"] != "Toronto":
            sheet.append(dict(**c, status="outside_city", rids="", matched_names=""))
            continue
        n = norm_name(c["name"])
        os_ = ov.get(c["name"].lower())
        if os_:  # manual override(s): match_name (+ optional address fragment); several rows = several branches
            cands = [e for e in ents for o in os_
                     if (norm_name(o["value2"]) == e["norm"] or norm_name(o["value2"]) in e["alt_norms"])
                     and (not o.get("value3") or o["value3"].lower() in (e.get("address") or "").lower())]
            cands = list({e["rid"]: e for e in cands}.values())
        else:
            cands = list({id(e): e for e in by_norm.get(n, [])}.values())
            if not cands and len(n) >= 5:
                cands = [e for e in ents if e["norm"] and name_sim(n, e["norm"]) >= 92
                         and abs(len(e["norm"]) - len(n)) <= 6]
        # prefer places corroborated by several sources / recently inspected
        cands.sort(key=lambda e: (len(e["sources"]), (e.get("dinesafe") or {}).get("last", "")), reverse=True)
        if len(cands) > 3:
            cands = [e for e in cands if len(e["sources"]) >= 2][:3] or cands[:1]
        status = "linked" if len(cands) == 1 else ("ambiguous" if cands else "unlinked")
        for e in cands:
            linked[e["rid"]].append(c)
        sheet.append(dict(**c, status=status, rids=";".join(e["rid"] for e in cands),
                          matched_names=";".join(f"{e['name']} @ {e.get('address') or ''}" for e in cands)))
    return linked, sheet


def critic_entry(rows):
    """Collapse a restaurant's critic rows into the master-table critic columns."""
    e = {}
    order = {"2star": 4, "1star": 3, "bib": 2, "recommended": 1}
    for r in rows:
        L, yr = r["list"], int(r["year"])
        if L == "michelin" and order.get(r["distinction"], 0) > order.get(e.get("michelin"), 0):
            e["michelin"], e["michelin_year"] = r["distinction"], yr
            e["michelin_new"] = r["new_entry"] == "yes"
        elif L == "c100":
            e["c100_rank"], e["c100_year"] = int(r["rank"]), yr
        elif L == "c100_new":
            e["c100_new_rank"], e["c100_new_year"] = int(r["rank"]), yr
        elif L == "na50":
            e["na50_rank"], e["na50_year"] = int(r["rank"]), yr
            e["na50_new"] = r["new_entry"] == "yes"
        elif L == "la_liste":
            e["la_liste_score"], e["la_liste_year"] = float(r["score"]), yr
        elif L == "foodism":
            e["foodism_rank"], e["foodism_year"] = int(r["rank"]), yr
        elif L == "toronto_life":
            e["toronto_life"], e["toronto_life_year"] = True, yr
        elif L == "opentable":
            e["opentable_top100"], e["opentable_year"] = True, yr
        elif L in ("c50bars", "na50bars", "acbn", "michelin_award"):
            rank = int(r["rank"]) if (r.get("rank") or "").strip() else None
            e.setdefault("extra", []).append((L, r.get("distinction") or "", rank, yr))
            if r.get("new_entry") == "yes" and yr >= S.CFG["current_year"] and L in ("acbn", "na50bars"):
                e["extra_new"] = True
    e["critic_links"] = sorted({(r["list"], r["source_url"]) for r in rows})
    return e


# ------------------------------------------------------------------------------------------- main
def make_rid(src, sid):
    return hashlib.sha1(f"{src}:{sid}".encode()).hexdigest()[:10]


def main():
    nb_tree, nb_geoms, nb_names, wd_tree, wd_geoms, wd_names = load_boundaries()
    stations = load_stations()

    # ---- 1. candidates
    ov = load_overture()
    cl = dedupe(ov)
    best = {}
    for r, c in zip(ov, cl):
        if c not in best or r["confidence"] > best[c]["confidence"]:
            best[c] = r
    ov = list(best.values())
    log("overture after in-source dedupe:", len(ov))
    osm = load_osm()
    ds, ds_window, insp = load_dinesafe()

    ents = []
    for r in ov:
        ents.append(dict(rid=make_rid("ov", r["sid"]), **{k: r[k] for k in (
            "name", "norm", "lat", "lon", "phone", "address", "housenum", "street", "domain", "website",
            "brand", "cat_tokens")}, confidence=r["confidence"], sources={"overture": r["sid"]},
            ov_license=r["ov_license"], alt_norms=set()))

    # ---- 2. link OSM -> entities (unmatched OSM become new entities)
    res = link(ents, osm)
    n_new = 0
    for j, i, feat in res:
        o = osm[j]
        if i is not None:
            e = ents[i]
            e["sources"]["osm"] = o["sid"]
            e["osm_tags"] = o["tags"]
            e["cat_tokens"] = e["cat_tokens"] + o["cat_tokens"]
            e["alt_norms"].add(o["norm"])
            e["brand"] = e["brand"] or o["brand"]
            e["phone"] = e["phone"] or o["phone"]
            e["website"] = e["website"] or o["website"]
        else:
            n_new += 1
            ents.append(dict(rid=make_rid("osm", o["sid"]), **{k: o[k] for k in (
                "name", "norm", "lat", "lon", "phone", "address", "housenum", "street", "domain", "website",
                "brand", "cat_tokens")}, confidence=0.8, sources={"osm": o["sid"]}, osm_tags=o["tags"],
                alt_norms=set()))
    log(f"osm: {sum(1 for _, i, _ in res if i is not None)} linked, {n_new} new")

    # ---- 3. link DineSafe -> entities (many DineSafe premises are not restaurants: only keep matches,
    #         or unmatched premises whose name has strong restaurant keywords)
    res = link(ents, ds)
    n_link = n_new = 0
    for j, i, feat in res:
        d = ds[j]
        if i is not None:
            n_link += 1
            e = ents[i]
            e["sources"]["dinesafe"] = d["sid"]
            e["dinesafe"], e["history"] = d["dinesafe"], d["history"]
            e["alt_norms"].add(d["norm"])
            e["phone"] = e["phone"] or d["phone"]
            if not e.get("address") or not e.get("housenum"):
                e["address"], e["housenum"], e["street"] = d["address"], d["housenum"], d["street"]
        elif RESTO_KW.search(d["name"] or "") and not DINESAFE_EXCLUDE.search(d["name"] or ""):
            n_new += 1
            ents.append(dict(rid=make_rid("ds", d["sid"]), **{k: d[k] for k in (
                "name", "norm", "lat", "lon", "phone", "address", "housenum", "street", "domain", "website")},
                brand=None, cat_tokens=[d["name"].lower()], confidence=0.7, sources={"dinesafe": d["sid"]},
                dinesafe=d["dinesafe"], history=d["history"], alt_norms=set()))
    log(f"dinesafe: {n_link} linked, {n_new} new (keyword)")

    # ---- 3b. extra DineSafe ids for an already-linked place (a new estId is issued on ownership change)
    left = [d for (j, i, _), d in zip(res, ds) if i is None and not RESTO_KW.search(d["name"] or "")]
    n_extra = 0
    for j, i, _ in link(ents, left, one_to_one=False):
        if i is not None and ents[i].get("dinesafe"):
            merge_dinesafe(ents[i], left[j]["dinesafe"], left[j]["history"])
            n_extra += 1
    log("dinesafe secondary ids merged:", n_extra)

    # ---- 3c. same-address duplicates across sources + manual merges / additions
    ents = merge_same_address(ents, load_overrides())

    # ---- 4. existence / closure rules
    recent = (TODAY - timedelta(days=270)).isoformat()
    stale = (TODAY - timedelta(days=365)).isoformat()
    kept = []
    for e in ents:
        ds_ = e.get("dinesafe")
        srcs = set(e["sources"])
        inspected_recently = bool(ds_ and ds_["last"] >= recent)
        if "manual" in srcs:
            pass
        elif srcs == {"overture"} and e["confidence"] < 0.6:
            continue
        if srcs == {"dinesafe"} and ds_["last"] < stale:
            continue
        # DineSafe stops inspecting closed premises: a long-silent DineSafe record downgrades confidence
        e["active_evidence"] = "inspected" if inspected_recently else ("multi_source" if len(srcs) > 1 else "single")
        kept.append(e)
    ents = kept
    log("after existence rules:", len(ents))

    # ---- 5. geography
    kept = []
    for e in ents:
        e["ward"] = locate(wd_tree, wd_geoms, wd_names, e["lon"], e["lat"])
        if not e["ward"]:
            continue  # outside the City of Toronto
        e["neighbourhood"] = locate(nb_tree, nb_geoms, nb_names, e["lon"], e["lat"])
        best_d, best_s = 1e9, None
        for s in stations:
            dd = haversine_m(e["lat"], e["lon"], s["lat"], s["lon"])
            if dd < best_d:
                best_d, best_s = dd, s["station"]
        e["near_station"], e["near_station_min"] = best_s, round(best_d * 1.3 / 80)  # 1.3 detour, 80 m/min
        kept.append(e)
    ents = kept
    log("inside City of Toronto:", len(ents))

    # ---- 5b. extra free data: Bike Share docks, Wikipedia/Wikidata, DineSafe archive, building permits
    enrich.bikeshare(ents)
    enrich.wikipedia(ents)
    ds_since = enrich.dinesafe_since()
    soon = enrich.opening_soon(ents, TODAY) + enrich.agco_applications(ents)
    enrich.agco_liquor(ents)
    enrich.agco_makers(ents)

    # ---- 6. patios: CaféTO + business licences
    caf = load_cafeto()
    cres = link([dict(**e) for e in ents], [rec("cafeto", i, c["name"], c["lat"], c["lon"], None, c["address"])
                                            for i, c in enumerate(caf)])
    n_patio = 0
    for j, i, _ in cres:
        if i is not None:
            ents[i]["patio_cafeto"] = caf[j]["kind"]
            n_patio += 1
    log("cafeto patios linked:", n_patio)
    lic = load_licences()
    n_lic = 0
    for e in ents:
        cands = lic.get((e.get("housenum"), e.get("street")), [])
        hits = [L for L in cands if name_sim(L["norm"], e["norm"]) >= 70] or (cands if len(cands) == 1 else [])
        if hits:   # an eating-establishment licence and a sidewalk-café licence can share one address
            e["licence"] = dict(hits[0], patio=any(L["patio"] for L in hits),
                                seats_over_30=any(L["seats_over_30"] for L in hits),
                                issued=min((L["issued"] for L in hits if L["issued"]), default=""))
            n_lic += 1
    log("business licences linked:", n_lic)

    # ---- 7. critics
    critics = load_critics()
    linked, sheet = link_critics(critics, ents, load_overrides())
    with open(DATA / "critic_links.csv", "w", newline="") as f:
        w = csv.DictWriter(f, CRITIC_COLS + ["status", "rids", "matched_names"])
        w.writeheader()
        w.writerows(sheet)
    log("critic rows:", Counter(r["status"] for r in sheet))

    # ---- 8. buzz caches (optional)
    gdelt = json.loads((DATA / "buzz" / "gdelt.json").read_text()) if (DATA / "buzz" / "gdelt.json").exists() else {}
    rss = json.loads((DATA / "buzz" / "rss.json").read_text()) if (DATA / "buzz" / "rss.json").exists() else {}

    # ---- 9. assemble rows
    brand_counts = Counter(norm_name(e.get("brand") or e["name"]) for e in ents)
    rows, osm_rows, hist_rows = [], [], []
    new_cut = (TODAY - timedelta(days=S.CFG["buzz"]["new_opening_zero_days"])).isoformat()
    # a premises first seen near the start of the DineSafe window may simply pre-date it
    ds_floor = (ds_window + timedelta(days=60)).isoformat()
    for e in ents:
        t = e.get("osm_tags") or {}
        toks = list(e.get("cat_tokens") or [])
        cuis = cuisines_from(toks)
        vtype = venue_type([x for x in toks[:2]] + [t.get("amenity", "")])
        diet = sorted({k for k, tag in (("vegan", "diet:vegan"), ("vegetarian", "diet:vegetarian"),
                                        ("halal", "diet:halal"), ("gluten_free", "diet:gluten_free"),
                                        ("kosher", "diet:kosher"))
                       if t.get(tag) in ("yes", "only")}
                      | {"vegan" for x in toks if "vegan" in (x or "")}
                      | {"vegetarian" for x in toks if "vegetarian" in (x or "") or "vegan" in (x or "")}
                      | {"halal" for x in toks if "halal" in (x or "")}
                      | {"kosher" for x in toks if "kosher" in (x or "")}
                      | {"gluten_free" for x in toks if "gluten_free" in (x or "")})
        ds_ = e.get("dinesafe") or {}
        cr = critic_entry(linked[e["rid"]]) if e["rid"] in linked else {}
        K = S.critic_score(cr) if cr else None
        arch = [ds_since[o] for o in ds_.get("olds", []) if o in ds_since]
        since_year = min([a[0] for a in arch] + ([int(ds_["first"][:4])] if ds_.get("first") else [])) or None \
            if (arch or ds_.get("first")) else None
        est_type = next((a[1] for a in arch if isinstance(a[1], str)), None)
        # "new" = first inspection inside the current window AND no record in the 2001-2023 archive
        first_seen = ds_.get("first") if ds_.get("first", "") >= ds_floor and not arch else None
        is_new = bool(first_seen and first_seen >= new_cut)
        wk = e.get("wiki") or {}
        g = gdelt.get(e["rid"]) or {}
        rs = rss.get(e["rid"]) or {}
        news_30 = (g.get("n30") or 0) + (rs.get("n30") or 0) if (g or rs) else None
        news_90 = (g.get("n90") or 0) + (rs.get("n90") or 0) if (g or rs) else None
        new_critic = bool(cr.get("michelin_new") or cr.get("na50_new") or cr.get("c100_new_rank")
                          or cr.get("extra_new"))
        bz = S.buzz_score(news_30d=news_30, news_base=news_90, base_months=3,
                          first_seen=first_seen if is_new else None, new_critic=new_critic,
                          trends_z=wk.get("tz"), today=TODAY)
        B = bz["B"] if bz else None
        # a place with no buzz signals at all gets no B (missing, not zero)
        if bz and not (news_30 or is_new or new_critic or (wk.get("tz") or 0) > 0):
            B = None
        chain = bool(e.get("brand")) or brand_counts[norm_name(e.get("brand") or e["name"])] >= 4
        lic = e.get("licence") or {}
        patio = bool(e.get("patio_cafeto")) or t.get("outdoor_seating") == "yes" or lic.get("patio", False)
        price = price_hint(vtype, cuis, cr, chain, t)
        row = dict(
            rid=e["rid"], name=e["name"], brand=e.get("brand"), chain=chain, venue=vtype,
            address=e.get("address"), lat=round(e["lat"], 6), lon=round(e["lon"], 6),
            neighbourhood=e.get("neighbourhood"), ward=e.get("ward"),
            cuisine_tags=cuis, diet_tags=diet, website=e.get("website"), phone=e.get("phone"),
            patio=patio, patio_kind=e.get("patio_cafeto") or ("private patio (licence)" if lic.get("patio") else
                                                              ("outdoor seating (OSM)" if t.get("outdoor_seating") == "yes" else None)),
            seats_over_30=lic.get("seats_over_30"),
            near_station=e["near_station"], near_station_min=e["near_station_min"],
            dinesafe_est_id=ds_.get("est_id"), first_inspection_date=ds_.get("first"),
            last_inspection_date=ds_.get("last"), last_status=ds_.get("last_status"),
            closed_12m=bool(ds_.get("closed_12m")), conditional_6m=bool(ds_.get("conditional_6m")),
            is_new=is_new, first_seen=first_seen,
            michelin=cr.get("michelin"), c100_rank=cr.get("c100_rank"), c100_new_rank=cr.get("c100_new_rank"),
            na50_rank=cr.get("na50_rank"), la_liste_score=cr.get("la_liste_score"),
            la_liste_year=cr.get("la_liste_year"), foodism_rank=cr.get("foodism_rank"),
            opentable_top100=bool(cr.get("opentable_top100")), toronto_life=bool(cr.get("toronto_life")),
            critic_links=[list(x) for x in cr.get("critic_links", [])], new_critic=new_critic,
            news_30d=news_30, news_90d=news_90, news_links=(g.get("links", []) + rs.get("links", []))[:6],
            trends_idx=wk.get("tz"), since_year=since_year, est_type=est_type,
            bike_station=e.get("bike_station"), bike_min=e.get("bike_min"),
            extra_critics=[dict(l=L, d=d_, k=k, y=y) for L, d_, k, y in cr.get("extra", [])],
            liquor=(e.get("liquor") or {}).get("kind"), byow=bool((e.get("liquor") or {}).get("byow")),
            maker=e.get("maker"), licensed_since=lic.get("issued") or None,
            wiki_url=wk.get("url"), wiki_qid=wk.get("qid"), wiki_since=wk.get("since"), wiki_pv30=wk.get("pv30"),
            K=None if K is None else round(K, 1), B=None if B is None else round(B, 1),
            buzz_parts=bz["parts"] if bz and B is not None else None,
            price_hint=price,
            google_place_id=None, yelp_id=None, tripadvisor_id=None,
            sources=sorted(e["sources"]), source_ids=e["sources"], active_evidence=e["active_evidence"],
            ov_license=e.get("ov_license"), updated_at=TODAY.isoformat())
        rows.append(row)
        if t:
            osm_rows.append(dict(rid=e["rid"], osm_id=e["sources"].get("osm"), cuisine=t.get("cuisine"),
                                 opening_hours=t.get("opening_hours"), outdoor_seating=t.get("outdoor_seating"),
                                 wheelchair=t.get("wheelchair"), takeaway=t.get("takeaway"),
                                 delivery=t.get("delivery"), reservation=t.get("reservation"),
                                 wifi=("yes" if t.get("internet_access") in ("wlan", "yes", "wifi") else
                                       "no" if t.get("internet_access") == "no" else None),
                                 drive_through=t.get("drive_through"),
                                 brewery="yes" if t.get("microbrewery") == "yes" or t.get("brewery") or
                                 t.get("craft") in ("brewery", "distillery", "winery") else None,
                                 dog=t.get("dog"), kids=t.get("kids_area") or t.get("changing_table"),
                                 alcohol=osm_alcohol(t),
                                 diet=";".join(f"{k[5:]}={v}" for k, v in t.items() if k.startswith("diet:"))))
        for h in e.get("history") or []:
            hist_rows.append(dict(rid=e["rid"], **h))

    # ---- 10. hours: copy OSM hours into the web file (ODbL attribution in About)
    osm_by = {r["rid"]: r for r in osm_rows}

    df = pd.DataFrame(rows)
    df.drop(columns=["source_ids"]).to_parquet(DATA / "restaurants.parquet", index=False)
    pd.DataFrame(osm_rows).to_parquet(DATA / "osm_attributes.parquet", index=False)
    pd.DataFrame(hist_rows).to_parquet(DATA / "dinesafe_history.parquet", index=False)
    log("master rows:", len(df), "| with K:", df.K.notna().sum(), "| with B:", df.B.notna().sum(),
        "| new:", df.is_new.sum(), "| patio:", df.patio.sum())

    write_web(rows, osm_by, hist_rows, critics, sheet, ds_window, soon)


def merge_dinesafe(e, d, history):
    a = e["dinesafe"]
    e["dinesafe"] = dict(est_id=a["est_id"] if a["last"] >= d["last"] else d["est_id"],
                         first=min(a["first"], d["first"]), last=max(a["last"], d["last"]),
                         last_status=a["last_status"] if a["last"] >= d["last"] else d["last_status"],
                         closed_12m=a["closed_12m"] or d["closed_12m"],
                         conditional_6m=a["conditional_6m"] or d["conditional_6m"],
                         olds=sorted(set(a.get("olds", [])) | set(d.get("olds", []))))
    e["history"] = sorted((e.get("history") or []) + (history or []), key=lambda h: h["date"])
    e["sources"]["dinesafe"] = e["dinesafe"]["est_id"]


def absorb(keep, other):
    for k, v in other["sources"].items():
        keep["sources"].setdefault(k, v)
    keep["alt_norms"] |= other.get("alt_norms", set()) | {other["norm"]}
    for k in ("osm_tags", "phone", "website", "brand", "address", "housenum", "street"):
        if not keep.get(k) and other.get(k):
            keep[k] = other[k]
    keep["cat_tokens"] = list(keep.get("cat_tokens") or []) + list(other.get("cat_tokens") or [])
    if other.get("dinesafe"):
        if keep.get("dinesafe"):
            merge_dinesafe(keep, other["dinesafe"], other.get("history"))
        else:
            keep["dinesafe"], keep["history"] = other["dinesafe"], other.get("history")


def merge_same_address(ents, overrides):
    """Merge entities sharing street number + street with near-identical names, plus manual merges."""
    groups = defaultdict(list)
    for i, e in enumerate(ents):
        if e.get("housenum") and e.get("street"):
            groups[(e["housenum"], e["street"])].append(i)
    drop = set()
    for idx in groups.values():
        for a_ in range(len(idx)):
            for b_ in range(a_ + 1, len(idx)):
                a, b = ents[idx[a_]], ents[idx[b_]]
                if idx[a_] in drop or idx[b_] in drop:
                    continue
                if name_sim(a["norm"], b["norm"]) >= 88 and haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) <= 250:
                    keep, other = (a, b) if len(a["sources"]) >= len(b["sources"]) else (b, a)
                    absorb(keep, other)
                    drop.add(idx[b_] if keep is a else idx[a_])
    for o in overrides:
        if o["kind"] != "merge":
            continue
        pat, addr = norm_name(o["value1"]), (o.get("value2") or "").lower()
        hits = [i for i, e in enumerate(ents) if i not in drop and pat in e["norm"]
                and addr in (e.get("address") or "").lower()]
        if len(hits) > 1:
            hits.sort(key=lambda i: -len(ents[i]["sources"]))
            for i in hits[1:]:
                absorb(ents[hits[0]], ents[i])
                drop.add(i)
    out = [e for i, e in enumerate(ents) if i not in drop]
    for o in overrides:  # places missing from every open dataset (e.g. very new openings)
        if o["kind"] == "add_place" and o.get("value2"):
            lat, lon = map(float, o["value2"].split(","))
            num, street = split_address(o.get("value3"))
            out.append(dict(rid=make_rid("manual", o["value1"]), name=o["value1"], norm=norm_name(o["value1"]),
                            lat=lat, lon=lon, phone=None, address=o.get("value3"), housenum=num, street=street,
                            domain=None, website=None, brand=None, cat_tokens=[o.get("note") or "restaurant"],
                            confidence=1.0, sources={"manual": o["value1"]}, alt_norms=set()))
    log(f"same-address/manual merges: {len(drop)}; entities now {len(out)}")
    return out


def osm_alcohol(t):
    if t.get("amenity") in ("bar", "pub", "biergarten"):
        return "yes"
    if any(t.get(k) == "yes" for k in ("drink:beer", "drink:wine", "drink:cocktail", "alcohol", "bar")):
        return "yes"
    if t.get("alcohol") == "no":
        return "no"
    return None


def price_hint(vtype, cuis, cr, chain, t):
    """Rough $-$$$$ estimate (labelled 'est.' in the UI). Live Google priceLevel replaces it in Phase 2."""
    if cr.get("michelin") in ("2star", "1star") or cr.get("na50_rank") or (cr.get("c100_rank") or 999) <= 30:
        return 4
    if cr.get("michelin") == "bib":
        return 2
    if cr.get("c100_rank") or cr.get("la_liste_score") or cr.get("michelin") == "recommended":
        return 3
    if vtype in ("cafe", "bakery", "dessert", "fast_food"):
        return 1
    hi = {"Steakhouse", "Japanese – Sushi", "French", "Seafood", "Wine & Cocktail Bar"}
    lo = {"Pizza", "Chicken & Wings", "Deli & Sandwiches", "Burgers", "Fast Food", "Bubble Tea",
          "Vietnamese", "Middle Eastern", "Caribbean", "Juice & Smoothies", "Coffee & Tea", "Bakery"}
    if any(c in hi for c in cuis):
        return 3
    if chain or any(c in lo for c in cuis):
        return 1
    return 2


def write_web(rows, osm_by, hist_rows, critics, sheet, ds_window, soon=()):
    WEB.mkdir(parents=True, exist_ok=True)
    hist = defaultdict(list)
    for h in hist_rows:
        hist[h["rid"]].append([h["date"], h["status"], h["c"], h["s"], h["m"]])
    out = []
    for r in rows:
        o = osm_by.get(r["rid"], {})
        x = dict(id=r["rid"], n=r["name"], la=r["lat"], lo=r["lon"], a=r["address"], nb=r["neighbourhood"],
                 w=r["ward"], c=r["cuisine_tags"], v=r["venue"], d=r["diet_tags"], p=r["price_hint"],
                 st=r["near_station"], sm=r["near_station_min"])
        opt = dict(web=r["website"], ph=r["phone"], ch=r["chain"] or None, br=r["brand"],
                   pa=r["patio_kind"] if r["patio"] else None, g30=r["seats_over_30"] or None,
                   hrs=o.get("opening_hours"), wc=o.get("wheelchair"), res=o.get("reservation"),
                   dog=o.get("dog"), kid=o.get("kids"), alc=o.get("alcohol"), tk=o.get("takeaway"),
                   dl=o.get("delivery"), wf=o.get("wifi"), dt=o.get("drive_through"),
                   lq=r["liquor"], byo=r["byow"] or None, mk=r["maker"] or ("Brewpub (OSM)" if o.get("brewery") else None),
                   xc=[[x["l"], x["d"], x["k"], x["y"]] for x in r["extra_critics"]] or None, lsy=r["licensed_since"],
                   ds=r["dinesafe_est_id"], fi=r["first_inspection_date"], li=r["last_inspection_date"],
                   ls=r["last_status"], x12=r["closed_12m"] or None, c6=r["conditional_6m"] or None,
                   nw=r["is_new"] or None, fs=r["first_seen"],
                   mi=r["michelin"], c1=r["c100_rank"], cn=r["c100_new_rank"], na=r["na50_rank"],
                   ll=r["la_liste_score"], fo=r["foodism_rank"], ot=r["opentable_top100"] or None,
                   tl=r["toronto_life"] or None, cl=r["critic_links"] or None, nc=r["new_critic"] or None,
                   n30=r["news_30d"], n90=r["news_90d"], nl=r["news_links"] or None,
                   K=r["K"], B=r["B"], bp=r["buzz_parts"], src=r["sources"], ae=r["active_evidence"],
                   hi=hist.get(r["rid"])[-8:] if hist.get(r["rid"]) else None,
                   sy=r["since_year"], et=r["est_type"], bk=r["bike_station"], bkm=r["bike_min"],
                   wk=r["wiki_url"], wq=r["wiki_qid"], wy=r["wiki_since"], pv=r["wiki_pv30"],
                   tz=None if r["trends_idx"] is None else round(r["trends_idx"], 2))
        x.update({k: v for k, v in opt.items() if v not in (None, False, [], "")})
        out.append(x)
    # one JSON array, one record per line (diff-friendly, easy to inspect)
    (WEB / "restaurants.json").write_text(
        "[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in out) + "\n]\n")
    meta = dict(built=TODAY.isoformat(), count=len(out), dinesafe_window_start=ds_window.isoformat(),
                critic_rows=len(critics), critic_status=dict(Counter(s["status"] for s in sheet)),
                sources={k: v for k, v in Counter(s for r in rows for s in r["sources"]).items()},
                overture_release=overture_release(), opening_soon=len(soon),
                liquor_licensed=sum(1 for r in rows if r["liquor"]), byow=sum(1 for r in rows if r["byow"]),
                makers=sum(1 for r in rows if r["maker"]))
    (WEB / "opening_soon.json").write_text(
        "[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in soon) + "\n]\n")
    (WEB / "meta.json").write_text(json.dumps(meta, indent=1))
    log("wrote", WEB / "restaurants.json", f"{(WEB / 'restaurants.json').stat().st_size / 1e6:.1f} MB")


def overture_release():
    p = RAW / "log_overture.txt"
    if p.exists():
        m = re.search(r"Overture release (\S+)", p.read_text())
        return m.group(1) if m else None


if __name__ == "__main__":
    main()
