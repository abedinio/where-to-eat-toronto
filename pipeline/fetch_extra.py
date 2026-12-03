"""Extra free datasets (all storable and publishable).

  City of Toronto (Open Government Licence – Toronto):
    permits_active.csv        Building Permits – Active (daily)        -> "opening soon" restaurants
    address_points.csv        Address Points (One Address Repository)  -> geocode permit addresses
    dinesafe_hist/            DineSafe historical inspections 2001-2023 -> "inspected since", better "new" flag
  Bike Share Toronto GBFS station_information (City open data portal) -> nearest Bike Share dock
  Wikidata (CC0) restaurants/bars/cafés in the Toronto box + English Wikipedia sitelinks
  Wikimedia pageviews (free REST API) for those articles             -> "fame" + trends signal
  AGCO open data (Open Government Licence – Ontario): liquor sales licences, manufacturers,
    liquor applications in public notice -> "licensed", BYOW, brewery/winery/distillery, opening soon
"""
import io
import json
import sys
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"
UA = {"User-Agent": "where-to-eat-toronto/0.1 (open-data dashboard; https://github.com/abedinio/where-to-eat-toronto)"}
log = lambda *a: print(*a, file=sys.stderr)  # noqa: E731


def ckan_url(slug, pred):
    rs = requests.get(f"{CKAN}/package_show", params={"id": slug}, timeout=60).json()["result"]["resources"]
    return next(r["url"] for r in rs if pred(r))


def get(url, dest, **params):
    log("GET", url[:100])
    r = requests.get(url, params=params, timeout=900, headers=UA)
    r.raise_for_status()
    dest.write_bytes(r.content)


def city():
    get(ckan_url("building-permits-active-permits", lambda r: r.get("datastore_active")),
        RAW / "permits_active.csv", format="csv")
    get(ckan_url("address-points-municipal-toronto-one-address-repository",
                 lambda r: r["name"] == "Address Points - 4326.csv"), RAW / "address_points.csv")
    url = ckan_url("dinesafe", lambda r: r["name"] == "Dinesafe Historical Data")
    log("GET DineSafe historical")
    z = zipfile.ZipFile(io.BytesIO(requests.get(url, timeout=900, headers=UA).content))
    out = RAW / "dinesafe_hist"
    out.mkdir(exist_ok=True)
    for n in z.namelist():
        if n.endswith(".csv"):
            (out / Path(n).name).write_bytes(z.read(n))


def bikeshare():
    feed = requests.get(ckan_url("bike-share-toronto", lambda r: "gbfs-general" in r["name"]), timeout=60).json()
    url = next(f["url"] for f in feed["data"]["en"]["feeds"] if f["name"] == "station_information")
    st = requests.get(url, timeout=60, headers=UA).json()["data"]["stations"]
    json.dump([dict(name=s["name"], lat=s["lat"], lon=s["lon"]) for s in st], open(RAW / "bikeshare.json", "w"))
    log(len(st), "Bike Share stations")


WD_QUERY = """SELECT ?item ?itemLabel ?coord ?article ?inception WHERE {
  SERVICE wikibase:box { ?item wdt:P625 ?coord.
    bd:serviceParam wikibase:cornerSouthWest "Point(-79.64 43.58)"^^geo:wktLiteral;
                    wikibase:cornerNorthEast "Point(-79.11 43.86)"^^geo:wktLiteral. }
  VALUES ?cls { wd:Q11707 wd:Q30022 wd:Q187456 wd:Q212198 wd:Q1751429 wd:Q274393 wd:Q8063 wd:Q131734 wd:Q1631129 }
  ?item wdt:P31 ?c. ?c wdt:P279* ?cls.
  OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }
  OPTIONAL { ?item wdt:P571 ?inception }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""


def wikidata():
    r = requests.get("https://query.wikidata.org/sparql", params={"query": WD_QUERY}, timeout=180,
                     headers={**UA, "Accept": "application/sparql-results+json"})
    r.raise_for_status()
    items = {}
    for b in r.json()["results"]["bindings"]:
        q = b["item"]["value"].rsplit("/", 1)[-1]
        lon, lat = map(float, b["coord"]["value"][6:-1].split())
        it = items.setdefault(q, dict(qid=q, name=b["itemLabel"]["value"], lat=lat, lon=lon,
                                      article=b.get("article", {}).get("value"),
                                      inception=(b.get("inception", {}).get("value") or "")[:4] or None))
        it["article"] = it["article"] or b.get("article", {}).get("value")
    items = list(items.values())
    log(len(items), "Wikidata places;", sum(1 for i in items if i["article"]), "with English Wikipedia")
    # daily pageviews for the last 210 days (user agents only)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=209)
    for it in items:
        if not it["article"]:
            continue
        title = it["article"].rsplit("/wiki/", 1)[-1]
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
               f"{title}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
        res = requests.get(url, headers=UA, timeout=30)
        it["views"] = [x["views"] for x in res.json().get("items", [])] if res.status_code == 200 else []
        time.sleep(0.2)
    json.dump(items, open(RAW / "wikidata.json", "w"))


AGCO = ["OpenDataLiquorSalesLicences_En", "OpenDataManufacturersLicences_En", "LiquorApplicationsUndergoingPublicNotice"]


def agco():
    out = RAW / "agco"
    out.mkdir(exist_ok=True)
    for f in AGCO:
        get(f"https://www.agco.ca/sites/default/files/opendata/{f}.csv", out / f"{f}.csv")


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["city", "bikeshare", "wikidata", "agco"]
    for w in which:
        globals()[w]()
