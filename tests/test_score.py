import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import score as S  # noqa: E402


def test_shrinkage_small_sample_scores_below_large_sample():
    tiny = S.crowd_score({"google": (5.0, 3)})
    big = S.crowd_score({"google": (4.6, 2000)})
    assert tiny["C"] < big["C"]


def test_platform_normalisation_google_45_close_to_yelp_40():
    g = S.crowd_score({"google": (4.5, 100000)})["z"]
    y = S.crowd_score({"yelp": (4.0, 100000)})["z"]
    # Google 4.5 -> (4.5-4.3)/.35 = .57 ; Yelp 4.0 -> (4.0-3.7)/.55 = .55
    assert abs(g - y) < 0.1


def test_missing_critic_does_not_lower_u():
    C, B = 80.0, 60.0
    with_missing = S.unified(C=C, K=None, B=B)["U"]
    assert with_missing == (0.6 * C + 0.1 * B) / 0.7
    assert S.critic_score({}) is None
    # a critic score equal to the others' average leaves U unchanged
    assert abs(S.unified(C=70, K=70, B=None)["U"] - S.unified(C=70, K=None, B=None)["U"]) < 1e-9


def test_interval_narrows_with_more_reviews():
    a = S.crowd_score({"google": (4.5, 20)})
    b = S.crowd_score({"google": (4.5, 2000)})
    assert (b["hi"] - b["lo"]) < (a["hi"] - a["lo"])


def test_mixed_reviews_flag():
    m = S.crowd_score({"google": (4.8, 1500), "yelp": (3.0, 800)})
    assert m["mixed"]
    ok = S.crowd_score({"google": (4.5, 1500), "yelp": (4.0, 800)})
    assert not ok["mixed"]


def test_tripadvisor_show_only_not_blended():
    a = S.crowd_score({"google": (4.5, 500)})
    b = S.crowd_score({"google": (4.5, 500), "tripadvisor": (2.0, 5000)})
    assert abs(a["C"] - b["C"]) < 1e-9
    assert "tripadvisor" in b["z_by_platform"] and "tripadvisor" not in b["platforms"]


def test_open_data_label_without_crowd():
    assert S.unified(C=None, K=90, B=None)["label"] == "Open-data score"
    assert S.unified(C=80, K=90, B=None)["label"] == "Unified Score"


def test_critic_points_and_breadth_and_decay():
    assert S.critic_score({"michelin": "1star", "michelin_year": 2026}) == 95
    k = S.critic_score({"michelin": "1star", "michelin_year": 2026, "c100_rank": 7, "c100_year": 2026,
                        "foodism_rank": 3, "foodism_year": 2026, "la_liste_score": 95, "la_liste_year": 2025})
    assert k == 100  # 95 + 2*3 capped
    old = S.critic_score({"la_liste_score": 95, "la_liste_year": 2025})
    assert abs(old - 95 * 0.85) < 1e-9
    assert abs(S.critic_score({"c100_rank": 1, "c100_year": 2026}) - 95) < 1e-9
    assert abs(S.critic_score({"c100_rank": 100, "c100_year": 2026}) - 70) < 1e-9


def test_buzz_new_opening_decay():
    t = date(2026, 12, 3)
    assert S.new_opening_z("2026-10-01", t) == 1.0
    assert 0 < S.new_opening_z("2026-03-01", t) < 1
    assert S.new_opening_z("2025-01-01", t) == 0.0
    assert S.buzz_score(today=t) is None
    assert S.buzz_score(first_seen="2026-11-01", today=t)["B"] > 50


def test_confidence_levels():
    assert S.confidence(400, 2) == "high"
    assert S.confidence(400, 1) == "medium"
    assert S.confidence(10, 1, critic_listed=True) == "high"
    assert S.confidence(10, 1) == "low"


def test_js_constants_match_yaml():
    js = (ROOT / "web" / "js" / "score.js").read_text()
    for p, P in S.CFG["crowd"]["platforms"].items():
        m = re.search(p + r":\s*\{\s*mu:\s*([\d.]+),\s*sigma:\s*([\d.]+),\s*m:\s*(\d+),\s*q:\s*([\d.]+)", js)
        assert m, p
        assert [float(x) for x in m.groups()] == [P["mu"], P["sigma"], P["m"], P["q"]], p
    w = S.CFG["unified"]["weights"]
    assert f"crowd: {w['crowd']}" in js.replace("0.60", "0.6") or f"crowd: {w['crowd']:.1f}" in js
