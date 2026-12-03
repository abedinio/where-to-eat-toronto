import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import enrich  # noqa: E402


def test_trends_z():
    flat = [10] * 210
    assert abs(enrich.trends_z(flat)) < 0.5
    spike = [10] * 180 + [40] * 30
    assert enrich.trends_z(spike) > 2
    assert enrich.trends_z([1] * 50) is None


def test_opening_soon_file():
    p = ROOT / "web" / "data" / "opening_soon.json"
    if not p.exists():
        pytest.skip("build first")
    s = json.loads(p.read_text())
    assert len(s) > 10
    for x in s:
        assert 43.5 < x["la"] < 43.9 and -79.7 < x["lo"] < -79.1
        assert x["d"] >= "2025-01-01"
        assert "production" not in x["use"].lower()


def test_new_flag_excludes_archive_ids():
    import pandas as pd
    p = ROOT / "data" / "restaurants.parquet"
    if not p.exists():
        pytest.skip("build first")
    d = pd.read_parquet(p)
    # nothing flagged new can have been inspected before the current DineSafe window
    assert not (d.is_new & (d.since_year < 2023)).any()
