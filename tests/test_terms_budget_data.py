"""Static terms checks, budget guard, critic linkage and DineSafe windows."""
import ast
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))


# ------------------------------------------------------------------------- test_terms
def test_no_code_path_writes_google_content():
    """Only external_ids.json (IDs) and usage.json (counts) may be written by the live module."""
    src = (ROOT / "api" / "live.py").read_text()
    tree = ast.parse(src)
    writes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in
              ("write_text", "write", "dump", "to_parquet", "to_csv", "execute")]
    targets = set()
    for w in writes:
        seg = ast.get_source_segment(src, w)
        targets.add(seg.split(".write_text")[0].split(".")[-1] if ".write_text" in seg else seg)
    assert targets <= {"IDS_PATH", "path"}, targets
    # and what goes to external_ids is the ids dict, whose values are ids only
    assert "mine[\"google\"] = google_find_id" in src
    assert "rating" not in src.split("def save_ids")[1].split("def ")[0]


def test_master_has_no_platform_ratings():
    p = ROOT / "data" / "restaurants.parquet"
    if not p.exists():
        pytest.skip("build first")
    cols = set(pd.read_parquet(p).columns)
    assert not cols & {"rating", "google_rating", "userRatingCount", "yelp_rating", "review_count"}


def test_yelp_cache_ttl_within_limit():
    cfg = yaml.safe_load((ROOT / "config" / "providers.yaml").read_text())
    assert cfg["yelp"]["cache_ttl_hours"] <= 24
    assert cfg["tripadvisor"]["blend"] is False


# ------------------------------------------------------------------------- test_budget
def test_budget_guard_stops_at_projected_limit(tmp_path):
    from api.live import Budget
    cfg = {"google": {"budget_usd": 1.0, "free_calls_per_month": 10, "usd_per_1000": 20}}
    b = Budget(path=tmp_path / "u.json", cfg=cfg, now=lambda: datetime(2026, 12, 3))
    n = 0
    while b.allow("google") and n < 1000:
        b.record("google")
        n += 1
    # 10 free + 1.00 / 0.02 = 50 billable
    assert n == 60
    # new month resets
    b2 = Budget(path=tmp_path / "u.json", cfg=cfg, now=lambda: datetime(2027, 1, 2))
    assert b2.allow("google")


def test_budget_zero_means_free_tier_only(tmp_path):
    from api.live import Budget
    cfg = {"google": {"budget_usd": 0, "free_calls_per_month": 3, "usd_per_1000": 20}}
    b = Budget(path=tmp_path / "u.json", cfg=cfg, now=lambda: datetime(2026, 12, 3))
    for _ in range(3):
        assert b.allow("google")
        b.record("google")
    assert not b.allow("google")


# ------------------------------------------------------------------------- test_critics
def test_every_critic_row_linked_once_or_flagged():
    p = ROOT / "data" / "critic_links.csv"
    if not p.exists():
        pytest.skip("build first")
    rows = list(csv.DictReader(open(p)))
    assert rows
    for r in rows:
        assert r["status"] in {"linked", "ambiguous", "unlinked", "outside_city"}
        n = len([x for x in r["rids"].split(";") if x])
        if r["status"] == "linked":
            assert n == 1, r
        elif r["status"] == "ambiguous":
            assert 2 <= n <= 3, r
        else:
            assert n == 0, r


def test_critic_csvs_have_sources():
    for p in (ROOT / "data" / "critics").glob("*.csv"):
        for r in csv.DictReader(open(p)):
            assert r["source_url"].startswith("http"), (p.name, r["name"])
            assert r["year"].isdigit()


# ------------------------------------------------------------------------- test_dinesafe
def test_dinesafe_first_inspection_and_windows():
    import build_master as BM
    from datetime import date
    raw = ROOT / "data" / "raw" / "dinesafe.csv"
    if not raw.exists():
        pytest.skip("fetch first")
    ds, window, insp = BM.load_dinesafe()
    d = pd.read_csv(raw, usecols=["estId", "inspectionDate", "inspectionStatus"], low_memory=False)
    one = ds[0]
    est = one["dinesafe"]["est_id"]
    sub = d[d.estId == est]
    assert one["dinesafe"]["first"] == sub.inspectionDate.min()
    assert one["dinesafe"]["last"] == sub.inspectionDate.max()
    today = pd.Timestamp(date.today())
    for rec in ds[:3000]:
        x = rec["dinesafe"]
        h = rec["history"]
        assert x["closed_12m"] == any(i["status"] == "Closed" and pd.Timestamp(i["date"]) >= today - pd.Timedelta(days=365) for i in h)
        assert x["conditional_6m"] == any(i["status"] == "Conditional Pass" and pd.Timestamp(i["date"]) >= today - pd.Timedelta(days=183) for i in h)


def test_web_file_shape():
    p = ROOT / "web" / "data" / "restaurants.json"
    if not p.exists():
        pytest.skip("build first")
    d = json.loads(p.read_text())
    assert len(d) > 5000
    ids = [r["id"] for r in d]
    assert len(ids) == len(set(ids))
    for r in d[:500]:
        assert 43.5 < r["la"] < 43.9 and -79.7 < r["lo"] < -79.1
        assert "rating" not in r
