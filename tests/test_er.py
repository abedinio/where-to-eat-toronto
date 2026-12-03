"""Entity-resolution tests.

1. Synthetic pairs with known truth (always run): renames, abbreviations, branches, food courts.
2. Hand-labelled pairs (data/er_labels.csv, produced by pipeline/er/label_sample.py and labelled by a
   person): precision >= 0.95 and recall >= 0.90. Skipped until the file has >= 200 labelled rows.
"""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from er.match import dedupe, link, pair_score  # noqa: E402
from er.normalize import norm_name, phone10, split_address  # noqa: E402


def R(name, lat, lon, phone=None, address=None, website=None):
    num, street = split_address(address)
    return dict(name=name, norm=norm_name(name), lat=lat, lon=lon, phone=phone10(phone), housenum=num,
                street=street, domain=None)


SAME = [
    (R("Sushi Masaki Saito", 43.6745, -79.3960, "4169205225", "88 Avenue Rd"),
     R("SUSHI MASAKI SAITO", 43.67455, -79.39605, "416-920-5225", "88 Avenue Rd None M5R 2H2")),
    (R("The Lunch Lady of Saigon", 43.6480, -79.4203), R("LUNCH LADY OF SAIGON", 43.6482, -79.4201)),
    (R("Café Pamenar", 43.6545, -79.4012, address="307 Augusta Ave"),
     R("Cafe Pamenar Inc.", 43.6546, -79.4010, address="307 Augusta Ave")),
    (R("R&D", 43.6532, -79.3975), R("R and D Restaurant", 43.6533, -79.3976)),
    (R("Bar Raval", 43.6556, -79.4105, "6473442656"), R("Raval", 43.6559, -79.4109, "(647) 344-2656")),
    (R("Pizzeria Libretto", 43.6485, -79.4202, address="221 Ossington Ave"),
     R("Pizzeria Libretto Ossington", 43.6487, -79.4204, address="221 Ossington Ave")),
]
DIFFERENT = [
    # branches of a chain stay separate
    (R("Pizzeria Libretto", 43.6485, -79.4202), R("Pizzeria Libretto", 43.6492, -79.3843)),
    (R("Tim Hortons", 43.6500, -79.3800), R("Tim Hortons", 43.6510, -79.3810)),
    # neighbours in a food court with different names
    (R("Sushi Shop", 43.6535, -79.3802), R("Thai Express", 43.6535, -79.3802)),
    # short names that are substrings of others
    (R("Lee", 43.6447, -79.3999), R("Lee Garden", 43.6447, -79.4001)),
    (R("Alo", 43.6487, -79.3962), R("Aloette", 43.6487, -79.3961)),
]


@pytest.mark.parametrize("a,b", SAME)
def test_same(a, b):
    assert pair_score(a, b)[0], (a["name"], b["name"])


@pytest.mark.parametrize("a,b", DIFFERENT)
def test_different(a, b):
    assert not pair_score(a, b)[0], (a["name"], b["name"])


def test_link_is_one_to_one():
    base = [R("Hawker", 43.6550, -79.4020), R("Hawker Bar", 43.6560, -79.4200)]
    new = [R("HAWKER", 43.65502, -79.40202), R("Hawker", 43.65501, -79.40201)]
    res = link(base, new)
    assert sorted(i for _, i, _ in res if i is not None) == [0]


def test_dedupe_branches_kept():
    recs = [R("Starbucks", 43.65, -79.38), R("Starbucks", 43.6501, -79.3801), R("Starbucks", 43.66, -79.39)]
    cl = dedupe(recs)
    assert cl[0] == cl[1] and cl[2] != cl[0]


def test_normalisation():
    assert norm_name("The Café Société Restaurant Inc.") == "societe"
    assert norm_name("Rasa & Co") == "rasa"
    assert phone10("+1 (416) 555-0100") == "4165550100"
    assert split_address("1871 O'Connor Dr None M4A 1X1") == ("1871", "oconnor dr")
    assert split_address("163 Spadina Avenue, 3rd floor") == ("163", "spadina ave")


def test_hand_labelled_precision_recall():
    p = ROOT / "data" / "er_labels.csv"
    if not p.exists():
        pytest.skip("no hand-labelled pairs yet (run pipeline/er/label_sample.py)")
    rows = [r for r in csv.DictReader(open(p)) if r.get("label") in ("same", "different")]
    if len(rows) < 200:
        pytest.skip(f"only {len(rows)} labelled pairs; need 200")
    tp = fp = fn = 0
    for r in rows:
        a = R(r["a_name"], float(r["a_lat"]), float(r["a_lon"]), r["a_phone"], r["a_address"])
        b = R(r["b_name"], float(r["b_lat"]), float(r["b_lon"]), r["b_phone"], r["b_address"])
        pred, truth = pair_score(a, b)[0], r["label"] == "same"
        tp += pred and truth
        fp += pred and not truth
        fn += (not pred) and truth
    assert tp / max(1, tp + fp) >= 0.95
    assert tp / max(1, tp + fn) >= 0.90
