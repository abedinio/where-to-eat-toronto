"""Fetch City of Toronto open data (OGL-Toronto) via the CKAN API.

Outputs to data/raw/:
  dinesafe.csv, cafeto.geojson, neighbourhoods.geojson, wards.geojson, ttc_stops.csv
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"


def resources(slug):
    r = requests.get(f"{CKAN}/package_show", params={"id": slug}, timeout=60)
    r.raise_for_status()
    return r.json()["result"]["resources"]


def pick(slug, pred):
    for res in resources(slug):
        if pred(res):
            return res["url"]
    raise RuntimeError(f"no matching resource in {slug}")


def download(url, dest, **params):
    print("GET", url[:110], "->", dest.name, file=sys.stderr)
    r = requests.get(url, params=params, timeout=600)
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    # O4 DineSafe (datastore dump, CSV)
    download(pick("dinesafe", lambda x: x.get("datastore_active")), RAW / "dinesafe.csv", format="csv")
    # O5 CaféTO
    download(pick("cafeto-curb-lane-parklet-cafe-locations",
                  lambda x: x["name"].endswith("4326.geojson")), RAW / "cafeto.geojson")
    # O6 Neighbourhoods (158) and wards (25)
    download(pick("neighbourhoods", lambda x: x["name"] == "Neighbourhoods - 4326.geojson"),
             RAW / "neighbourhoods.geojson")
    download(pick("city-wards", lambda x: x["name"] == "City Wards Data - 4326.geojson"),
             RAW / "wards.geojson")
    # O7 TTC GTFS -> keep subway / LRT stations only
    url = pick("ttc-routes-and-schedules", lambda x: x.get("format") == "ZIP")
    print("GET TTC GTFS", file=sys.stderr)
    z = zipfile.ZipFile(io.BytesIO(requests.get(url, timeout=600).content))
    extract_stations(z, RAW / "ttc_stations.csv")


def extract_stations(z, dest):
    import pandas as pd
    names = {n.split("/")[-1]: n for n in z.namelist()}
    routes = pd.read_csv(z.open(names["routes.txt"]))
    trips = pd.read_csv(z.open(names["trips.txt"]), usecols=["route_id", "trip_id"])
    stops = pd.read_csv(z.open(names["stops.txt"]))
    # route_type 1 = subway, 0 = tram/LRT (Lines 5/6 + streetcars). Streetcars are route_type 0 too,
    # so keep subway (1) plus LRT routes numbered 5/6 (Eglinton/Finch West).
    rail = routes[(routes.route_type == 1) | (routes.route_short_name.astype(str).isin(["5", "6"]))]
    rail_trips = trips[trips.route_id.isin(rail.route_id)].trip_id
    st_ids = set()
    for chunk in pd.read_csv(z.open(names["stop_times.txt"]), usecols=["trip_id", "stop_id"], chunksize=2_000_000):
        st_ids.update(chunk[chunk.trip_id.isin(rail_trips)].stop_id.unique())
    s = stops[stops.stop_id.isin(st_ids)].copy()
    # collapse platforms to station names
    s["station"] = (s.stop_name.str.replace(r"\s*-\s*(North|South|East|West)bound.*$", "", regex=True)
                    .str.replace(r"\s+(Platform|Station).*$", " Station", regex=True).str.strip())
    out = s.groupby("station").agg(lat=("stop_lat", "mean"), lon=("stop_lon", "mean")).reset_index()
    out.to_csv(dest, index=False)
    print(f"{len(out)} rail stations", file=sys.stderr)


if __name__ == "__main__":
    main()
