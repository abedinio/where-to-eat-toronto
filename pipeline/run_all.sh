#!/usr/bin/env bash
# Rebuild everything (weekly; DineSafe changes daily). Run from the project root:  bash pipeline/run_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
$PY pipeline/fetch_city.py          # DineSafe, CaféTO, neighbourhoods, wards, TTC
$PY pipeline/fetch_osm.py           # OpenStreetMap food amenities (Overpass)
$PY pipeline/fetch_overture.py      # Overture Places, latest release
curl -s "$($PY -c "import requests;print([r['url'] for r in requests.get('https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show',params={'id':'municipal-licensing-and-standards-business-licences-and-permits'}).json()['result']['resources'] if r.get('datastore_active')][0])")" -o data/raw/business_licences.csv
$PY pipeline/fetch_extra.py         # permits, address points, DineSafe 2001-2023, Bike Share, Wikidata + pageviews
$PY pipeline/critics/seed_critics.py
$PY pipeline/build_master.py        # first pass (buzz scripts read the master list)
$PY pipeline/buzz_rss.py
$PY pipeline/buzz_gdelt.py 220 || echo "GDELT unavailable — continuing with RSS buzz only"
$PY pipeline/build_master.py        # final pass with buzz
$PY -m pytest -q tests
