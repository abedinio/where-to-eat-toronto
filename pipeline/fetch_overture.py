"""O1 Overture Maps Places for the Toronto bounding box (CDLA-Permissive-2.0 / Apache-2.0 per source).

Reads the latest release straight from S3 with DuckDB, keeping food-service categories.
Output: data/raw/overture.parquet
"""
import re
import sys
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BBOX = dict(xmin=-79.64, xmax=-79.11, ymin=43.58, ymax=43.86)   # City of Toronto envelope
FOOD = ("restaurant", "cafe", "coffee", "bar", "pub", "bakery", "food", "diner", "bistro", "brewery",
        "pizza", "sushi", "burger", "dessert", "ice_cream", "tea", "juice", "noodle", "ramen",
        "steakhouse", "taco", "brasserie", "gastropub", "lounge", "winery", "deli", "eatery", "grill",
        "buffet", "barbecue", "bbq", "shawarma", "falafel", "kebab", "poke", "dim_sum", "dumpling",
        "creperie", "bagel", "donut", "sandwich", "wings", "chicken", "seafood", "tapas", "izakaya")


def latest_release():
    # List release prefixes in the public bucket (anonymous S3 ListObjectsV2).
    url = ("https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
           "?list-type=2&prefix=release/&delimiter=/")
    rels = re.findall(r"<Prefix>release/([^<]+)/</Prefix>", requests.get(url, timeout=30).text)
    return sorted(rels)[-1]


def main(release=None):
    release = release or latest_release()
    print("Overture release", release, file=sys.stderr)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2';")
    pat = "|".join(FOOD)
    sql = f"""
    COPY (
      SELECT id, names.primary AS name, taxonomy.primary AS category, basic_category,
             taxonomy.hierarchy AS hierarchy, taxonomy.alternates AS alt_categories,
             brand.names.primary AS brand,
             confidence, websites[1] AS website, phones[1] AS phone,
             addresses[1].freeform AS address, addresses[1].postcode AS postcode,
             ST_X(geometry) AS lon, ST_Y(geometry) AS lat,
             sources[1].dataset AS source_dataset, sources[1].license AS license, operating_status
      FROM read_parquet('s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*',
                        hive_partitioning=1, union_by_name=1)
      WHERE bbox.xmin BETWEEN {BBOX['xmin']} AND {BBOX['xmax']}
        AND bbox.ymin BETWEEN {BBOX['ymin']} AND {BBOX['ymax']}
        AND (regexp_matches(coalesce(taxonomy.primary,''), '{pat}')
             OR list_contains(taxonomy.hierarchy, 'food_and_drink'))
    ) TO '{RAW / "overture.parquet"}' (FORMAT parquet)
    """
    # Schema note: releases from late 2026 use taxonomy.* / basic_category (older ones: categories.*).
    con.execute(sql)
    n = con.execute(f"SELECT count(*) FROM '{RAW / 'overture.parquet'}'").fetchone()[0]
    print(n, "Overture food places", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
