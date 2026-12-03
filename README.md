# Where Should I Eat? — Toronto

**Live dashboard: https://abedinio.github.io/where-to-eat-toronto/**

A dashboard of 18,512 Toronto restaurants, cafés and bars, built from open data. Each place gets one score
made of three parts: **crowd** (live ratings), **critics** (award lists) and **buzz** (news and new openings).
The method is explained on the dashboard's About page and in [config/score.yaml](config/score.yaml).

* **Phase 1 is complete.** It uses open data and critic lists only, and needs no paid APIs.
* **Phase 2 is wired up and tested** with mocked responses. Add API keys to turn on live crowd ratings.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium      # only needed for the UI tests
bash pipeline/run_all.sh                             # fetch, build, test (~5 min)
.venv/bin/python serve.py                            # http://localhost:8000
```

To turn on live ratings (Phase 2):

```bash
export GOOGLE_MAPS_API_KEY=...       # Places API (New) enabled
.venv/bin/python pipeline/ids_google.py 500          # optional: pre-match place IDs (free IDs-only SKU)
.venv/bin/python serve.py
```

Yelp and Tripadvisor are switched off in [config/providers.yaml](config/providers.yaml). To use them, set
`enabled: true` and export `YELP_API_KEY` or `TRIPADVISOR_API_KEY`. The budget guard keeps Google inside its
1,000 free calls a month unless you raise `budget_usd`.

## What's in the data (build of 2026-12-03)

| Source | Use | Rows |
|---|---|---|
| Overture Maps Places, release 2026-11-18.0 (includes Foursquare-sourced records) | base list, categories, brand | 14,239 places linked |
| OpenStreetMap (Overpass) | cuisine, diet, hours, wheelchair, outdoor seating, reservations | 8,831 linked; hours for 2,105 places |
| City of Toronto DineSafe (since 2023-11-10) | inspection history, ⚠/⛔ badges, new-opening detection | 10,565 linked |
| City of Toronto CaféTO + business licences incl. sidewalk cafés (*extra dataset*) | patios, 30+ seats ("groups"), "City licence since" | 1,846 patios; 4,146 with 30+ seats |
| City neighbourhoods (158), wards (25), TTC GTFS | filters, walk time to the nearest subway or LRT station | — |
| Critic lists (hand-entered, with source links) | critic score | 184 rows: 161 linked, 2 linked to several branches, 12 outside the City, 9 not found |
| City DineSafe archive 2001–2023 (*extra*) | "inspected since" year, stricter "new opening" flag, licence type | 17,877 establishments |
| City building permits (active) + address points (*extra*) | **Opening soon**: permits turning a non-food space into a restaurant, café or bar, filed in the last 18 months, not yet inspected | 142 permits + 11 liquor licence applications |
| Bike Share Toronto GBFS (*extra*) | nearest dock and walk time, "near Bike Share" filter | 1,076 stations |
| Wikidata (CC0) + Wikimedia page views (*extra*) | founding year, Wikipedia link, 30-day views, page-view trend added to buzz | 79 of 110 linked |
| AGCO open data: liquor sales licences, manufacturer licences, applications in public notice (*extra*) | "licensed" alcohol filter, Bring-Your-Own Wine, brewery/winery/distillery, opening soon | 3,226 licensed; 699 BYOW; 52 makers; 11 applications |
| OpenStreetMap extra tags | delivery, Wi-Fi, drive-through, takeaway filters | 138 delivery; 262 Wi-Fi |
| Toronto food-media RSS (Streets of Toronto, Toronto Life, NOW, CP24, Daily Hive, blogTO, Narcity, Tastet, Edible Toronto) | news buzz | 38 places mentioned in the last ~100 days |

**Insights** (header button) summarises whatever is filtered: new openings per month, busiest and most
critic-listed neighbourhoods, cuisine mix, ⚠ conditional-pass rates, age of places and most-read on Wikipedia.
The **Long-standing** preset shows places inspected since 2010 or earlier (or founded then, per Wikidata).

**Critic lists added in this round:** Canada's 50 Best Bars 2026 (21 Toronto bars), North America's 50 Best Bars
2026 (ranks 1–100), Air Canada's Best New Restaurants (2026 and 2025 Top 10, Toronto entries) and the MICHELIN 2026
special awards (Sommelier, Young Chef, Exceptional Cocktails, Mindful Voices).

## Gaps and substitutions

* **Michelin 2026 "Recommended":** only the 11 new entries are included. No public source I was allowed to use
  lists the 54 returning ones, and the spec forbids scraping the Michelin site. All stars and Bib Gourmands are
  complete.
* **La Liste:** only the 2025 edition's Toronto entries could be found. They are stored as year 2025, so the
  15%-a-year decay discounts them.
* **GDELT** refused every request from this network (HTTP 429). Instead, buzz comes from paged RSS backfills of
  five Toronto food outlets. `buzz_gdelt.py` stays in the pipeline and merges automatically once it works.
* **Foursquare OS Places** is gated on Hugging Face, so it isn't downloaded separately. Overture already carries
  Foursquare-sourced records (3,950 in the Toronto box).
* **Missing from open data:** N.L. Ginzburg, Yan Dining Room, Belle Isle and Pasta Privato are critic-listed
  but in no open dataset yet. Add them with an `add_place` row in [data/overrides.csv](data/overrides.csv).
* **Opening soon** is inferred from permit text. Some permits are renovations that never open, and the name is
  shown only when the permit description quotes one.
* **Not added (checked):** Winterlicious 2027's list isn't published yet (the festival runs Jan 29 – Feb 11), and
  toronto.ca builds the list in the browser, so there is no file to read. The City has no open dataset of food-truck
  or street-vending locations (the licences carry owners' addresses only). Farmers' markets on data.ontario.ca are
  just links. 50 Best Discovery and Wine Spectator are searchable websites, not lists. The Toronto Star and Globe
  feeds refused or returned no items. Very few OSM places carry `dog` (1) or `highchair` (8) tags.
* **Bars not in open data:** Cry Baby Gallery and XXX (Canada's 50 Best Bars) aren't in any open dataset yet.
* **Prices** are estimates (from venue type and critic level) until live Google `priceLevel` is available.
* **Trending:** no place currently reaches Buzz ≥ 90. That needs several news mentions concentrated in the last
  30 days. New openings alone reach about 84.
* **Entity-resolution precision and recall test:** run `pipeline/er/label_sample.py` (already done:
  `data/er_labels.csv`), then fill the `label` column with `same` or `different` for at least 200 rows. The test
  then runs automatically. Until then, synthetic pairs cover the rules: renames, branches, food courts and short
  names.

## Layout

```
pipeline/  fetch_*.py, enrich.py, critics/, er/, taxonomy/, buzz_*.py, build_master.py, score.py, ids_google.py
api/       live.py: Google, Yelp and Tripadvisor on demand; IDs-only storage; budget guard
serve.py   static dashboard + /api/status + /api/live
web/       index.html, js/app.js (UI), js/score.js (mirror of score.py), js/hours.js (OSM hours)
config/    score.yaml (all score parameters), providers.yaml
data/      critics/*.csv, overrides.csv, critic_links.csv (review sheet), restaurants.parquet, …
docs/      TERMS_CHECKLIST.md
tests/     score, ER, terms/budget/critics/DineSafe, Playwright UI (52 pass, 1 waits for labels)
```

Data © City of Toronto (Open Government Licence – Toronto) · © OpenStreetMap contributors (ODbL) · Overture
Maps Foundation. This project is not affiliated with Google, Yelp, Tripadvisor, OpenTable or Michelin.
