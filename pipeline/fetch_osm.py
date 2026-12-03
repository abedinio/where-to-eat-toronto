"""O3 OpenStreetMap food amenities inside the City of Toronto (ODbL).

Output: data/raw/osm.json (Overpass JSON). OSM-derived columns are kept in a separate
table (osm_attributes.parquet) by build_master.py, to honour ODbL share-alike.
"""
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
ENDPOINTS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter"]

QUERY = """
[out:json][timeout:300];
area["boundary"="administrative"]["admin_level"="6"]["name"="Toronto"]->.t;
(
  nwr["amenity"~"^(restaurant|cafe|bar|fast_food|pub|food_court|ice_cream|biergarten)$"](area.t);
);
out center tags;
"""


def main():
    for ep in ENDPOINTS:
        try:
            print("Overpass", ep, file=sys.stderr)
            r = requests.post(ep, data={"data": QUERY}, timeout=400,
                              headers={"User-Agent": "where-to-eat-toronto/0.1 (open-data research)"})
            r.raise_for_status()
            d = r.json()
            (RAW / "osm.json").write_text(json.dumps(d))
            print(len(d["elements"]), "OSM elements", file=sys.stderr)
            return
        except Exception as e:  # try next mirror
            print("failed:", e, file=sys.stderr)
            time.sleep(5)
    raise SystemExit("all Overpass endpoints failed")


if __name__ == "__main__":
    main()
