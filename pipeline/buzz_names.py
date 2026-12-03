"""Which restaurant names are distinctive enough to count news mentions (SPEC §10: buzz favours
easy-to-name places; generic or common names are excluded)."""
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOOD_CONTEXT = re.compile(r"\b(restaurant|resto|chef|menu|dining|diner|dinner|lunch|brunch|eat|eats|food|"
                          r"dish|dishes|bar|cafe|café|bakery|patio|opening|opens|opened|cocktail|pizza|"
                          r"sushi|tasting|michelin|kitchen|takeout|pop-up|bistro|taco|ramen|noodle|wine)\b", re.I)
GENERIC_FIRST = re.compile(r"^(the )?(pizza|sushi|pho|cafe|coffee|grill|kitchen|bar|pub|thai|burger|shawarma|"
                           r"bakery|deli|express|house|garden|palace|king|golden|new|royal|star|italian|indian|"
                           r"chinese|korean|japanese|mexican|french|greek|vietnamese|caribbean|cocktail|celebrity|bagel|patties|"
                           r"chicken|wings|lunch|a)\b", re.I)
BLOCK = {"marketplace", "stories", "the john", "miracle toronto", "lunch box", "mexican food", "moments", "the one",
         "the local", "the works", "citizen", "caffeine", "revival", "parlour", "brampton"}


@lru_cache(None)
def common_words():
    words = set()
    p = Path("/usr/share/dict/words")
    if p.exists():
        words |= {w.strip() for w in p.read_text().splitlines() if w and w[0].islower()}
    words |= {"bar", "cafe", "grill", "kitchen", "house", "restaurant", "the", "and", "of", "on", "in", "co"}
    return frozenset(words)


@lru_cache(None)
def place_names():
    names = {"toronto", "brampton", "mississauga", "markham", "vaughan", "scarborough", "etobicoke", "north york",
             "york", "oakville", "ontario", "canada", "the beach", "the beaches", "national", "the federal",
             "downtown", "midtown", "uptown", "yorkville", "chinatown", "little italy", "kensington"}
    nb = ROOT / "web" / "data" / "neighbourhoods.json"
    if nb.exists():
        for f in json.loads(nb.read_text())["features"]:
            names.add(f["properties"]["name"].lower())
            names.update(p.strip().lower() for p in re.split(r"[-/]", f["properties"]["name"]))
    return frozenset(names)


def distinctive(name, critic=False):
    n = re.sub(r"\s+", " ", re.sub(r"[^\w\s'&+.-]", " ", name or "")).strip()
    low = n.lower()
    if len(n) < 3 or low in place_names() or low in BLOCK:
        return False
    if critic:                      # critic-listed names are checked against food context only
        return len(n) >= 3
    if len(n) < 6 or GENERIC_FIRST.match(n):
        return False
    toks = [t for t in re.findall(r"[a-z0-9']+", low) if t not in ("the", "and", "&")]
    if not toks:
        return False
    cw = common_words()
    all_common = all(t in cw or t.isdigit() for t in toks)
    if all_common and len(toks) <= 2:
        return False
    return len(toks) >= 2 or len(n) >= 7
