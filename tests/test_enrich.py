import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import enrich  # noqa: E402
WEB = ROOT / "web" / "data"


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


# ------------------------------------------------------------------ AGCO + extra critic lists
def test_agco_address_parsing():
    from enrich import agco_address
    assert agco_address("37 KING ST E") == ("37", "king st e")
    assert agco_address("UNIT 3 - 120 QUEEN ST W") == ("120", "queen st w")
    assert agco_address("100-20 VICTORIA ST") == ("20", "victoria st")
    assert agco_address("1500 BIRCHMOUNT RD UNIT 2A, SCARBOROUGH, ON, M1P2G5") == ("1500", "birchmount rd")


def test_extra_critic_points():
    import score as S
    P = S.CFG["critic"]["points"]
    sig = S.critic_signals({"extra": [("c50bars", "", 1, 2026), ("na50bars", "", 54, 2026)]})
    assert [round(p, 1) for _, p, _ in sig] == [P["c50bars_base"] + P["c50bars_span"], P["na50bars_long"]]
    # a Michelin special award counts as a Guide listing only when the place has no Michelin distinction
    assert S.critic_signals({"extra": [("michelin_award", "Sommelier Award", None, 2026)]})[0][1] == P["michelin_recommended"]
    assert len(S.critic_signals({"michelin": "1star", "extra": [("michelin_award", "x", None, 2026)]})) == 1


def test_web_has_agco_and_bar_lists():
    rows = [json.loads(l.rstrip(",")) for l in (WEB / "restaurants.json").read_text().splitlines()[1:-1]]
    byname = {r["n"]: r for r in rows}
    assert sum(1 for r in rows if r.get("lq")) > 1000            # liquor-licensed places
    assert any(r.get("byo") for r in rows)                      # BYOW endorsement
    assert any(x[0] == "c50bars" and x[2] == 2 for x in byname["Bar Pompette"]["xc"])
    soon = json.loads((WEB / "opening_soon.json").read_text())
    assert any(x.get("src") == "agco" for x in soon)


def test_licence_conditions_are_read():
    """Regression: conditions were read from an address column, so '30+ seats' and licence patios were empty."""
    rows = [json.loads(l.rstrip(",")) for l in (WEB / "restaurants.json").read_text().splitlines()[1:-1]]
    assert sum(1 for r in rows if r.get("g30")) > 1000
    assert sum(1 for r in rows if r.get("pa") == "private patio (licence)") > 100
