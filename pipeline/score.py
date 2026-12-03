"""Reference implementation of the Unified Score (SPEC §4).

The browser (web/js/score.js) re-implements U and the crowd score so sliders work instantly;
this module is the tested source of truth and is used by the pipeline for K and B.
"""
import math
from datetime import date
from pathlib import Path

import yaml

CFG = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "score.yaml").read_text())


def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


# ---------------------------------------------------------------- 4.1 crowd (live, never stored)
def crowd_score(ratings, cfg=CFG):
    """ratings: {platform: (rating, count)}. Returns dict or None when no usable platform."""
    plat = cfg["crowd"]["platforms"]
    s = cfg["crowd"]["per_review_sd"]
    num = den = 0.0
    zs, n_eff, used = {}, 0, []
    for p, (r, n) in ratings.items():
        if p not in plat or r is None or not n:
            continue
        P = plat[p]
        r_t = (n * r + P["m"] * P["mu"]) / (n + P["m"])
        z = (r_t - P["mu"]) / P["sigma"]
        se = s / math.sqrt(n + P["m"]) / P["sigma"]   # se in z units
        zs[p] = z
        n_eff += n
        if P["q"] > 0:
            num += P["q"] * z / se ** 2
            den += P["q"] / se ** 2
            used.append(p)
    if den == 0:
        return None
    z_c = num / den
    se_c = den ** -0.5
    gap = max(zs.values()) - min(zs.values()) if len(zs) > 1 else 0.0
    return dict(C=100 * phi(z_c), lo=100 * phi(z_c - 1.645 * se_c), hi=100 * phi(z_c + 1.645 * se_c),
                z=z_c, se=se_c, z_by_platform=zs, n_eff=n_eff, platforms=used,
                mixed=gap > cfg["crowd"]["mixed_reviews_z_gap"])


# ---------------------------------------------------------------- 4.2 critic (stored facts)
def critic_signals(entry, cfg=CFG):
    """entry: dict with keys michelin, c100_rank, c100_new_rank, na50_rank, la_liste_score,
    foodism_rank, toronto_life, oad_rank, plus *_year. Returns list of (label, points, year)."""
    P = cfg["critic"]["points"]
    out = []
    m = entry.get("michelin")
    if m:
        out.append((f"Michelin {m}", P[f"michelin_{m}"], entry.get("michelin_year", cfg["current_year"])))
    if entry.get("na50_rank"):
        out.append(("North America's 50 Best", P["na50"], entry.get("na50_year")))
    if entry.get("c100_rank"):
        k = entry["c100_rank"]
        out.append(("Canada's 100 Best", P["c100_base"] + P["c100_span"] * (1 - (k - 1) / 99),
                    entry.get("c100_year")))
    if entry.get("c100_new_rank"):
        out.append(("Canada's Best New", P["c100_new"], entry.get("c100_new_year")))
    if entry.get("la_liste_score"):
        out.append(("La Liste", max(P["la_liste_floor"], entry["la_liste_score"]), entry.get("la_liste_year")))
    if entry.get("oad_rank"):
        k = entry["oad_rank"]
        out.append(("Opinionated About Dining",
                    P["oad_max"] - (P["oad_max"] - P["oad_min"]) * min(1, (k - 1) / 99), entry.get("oad_year")))
    if entry.get("foodism_rank"):
        out.append(("Foodism Toronto", P["foodism"], entry.get("foodism_year")))
    if entry.get("toronto_life"):
        out.append(("Toronto Life", P["toronto_life"], entry.get("toronto_life_year")))
    for L, _dist, k, yr in entry.get("extra", ()):    # bar lists, Air Canada, Michelin special awards
        if L == "c50bars":
            out.append(("Canada's 50 Best Bars", P["c50bars_base"] + P["c50bars_span"] * (1 - (k - 1) / 49), yr))
        elif L == "na50bars":
            out.append(("North America's 50 Best Bars", P["na50bars_top"] if k <= 50 else P["na50bars_long"], yr))
        elif L == "acbn":
            out.append(("Air Canada Best New", P["acbn"], yr))
        elif L == "michelin_award" and not m:        # an award implies a Guide listing
            out.append(("Michelin special award", P["michelin_recommended"], yr))
    return out


def critic_score(entry, cfg=CFG):
    sig = critic_signals(entry, cfg)
    if not sig:
        return None                                  # missing, not zero
    C = cfg["critic"]
    yr = cfg["current_year"]
    decayed = [pts * C["decay_per_year"] ** max(0, yr - (y or yr)) for _, pts, y in sig]
    best = max(decayed)
    others = len(decayed) - 1
    return min(100.0, best + C["breadth_bonus_per_list"] * min(C["breadth_max_lists"], others))


# ---------------------------------------------------------------- 4.3 buzz
def poisson_z(observed_30d, base_total, base_months):
    """news_30d vs expected monthly rate from a longer window (+1 smoothing)."""
    lam = (base_total + 1) / max(base_months, 1)
    return (observed_30d - lam) / math.sqrt(lam)


def new_opening_z(first_seen, today=None, cfg=CFG):
    if not first_seen:
        return 0.0
    today = today or date.today()
    if isinstance(first_seen, str):
        first_seen = date.fromisoformat(first_seen[:10])
    age = (today - first_seen).days
    full, zero = cfg["buzz"]["new_opening_full_days"], cfg["buzz"]["new_opening_zero_days"]
    if age < 0 or age >= zero:
        return 0.0
    if age <= full:
        return 1.0
    return 1.0 - (age - full) / (zero - full)


def buzz_score(news_30d=None, news_base=None, base_months=3, first_seen=None, new_critic=False,
               trends_z=None, today=None, cfg=CFG):
    """Weighted z over the signals that are present; None if nothing is present."""
    W = cfg["buzz"]["weights"]
    parts = {}
    if news_30d is not None and news_base is not None:
        parts["news"] = max(-3.0, min(3.0, poisson_z(news_30d, news_base, base_months)))
    if first_seen is not None:
        parts["new_opening"] = new_opening_z(first_seen, today, cfg)
    if new_critic:
        parts["new_critic"] = cfg["buzz"]["new_critic_z"]
    if trends_z is not None:
        parts["trends"] = trends_z
    if not parts:
        return None
    # weighted *sum* (signals add up: a new place with press is buzzier than either alone)
    z = sum(W[k] * v for k, v in parts.items()) / math.sqrt(sum(W[k] ** 2 for k in parts))
    return dict(B=100 * phi(z), z=z, parts=parts)


# ---------------------------------------------------------------- 4.4 unified
def unified(C=None, K=None, B=None, weights=None, cfg=CFG):
    w = weights or cfg["unified"]["weights"]
    num = den = 0.0
    for v, k in ((C, "crowd"), (K, "critic"), (B, "buzz")):
        if v is not None and w[k] > 0:
            num += w[k] * v
            den += w[k]
    if den == 0:
        return None
    return dict(U=num / den, label="Unified Score" if C is not None else "Open-data score")


def confidence(n_eff=0, n_platforms=0, critic_listed=False, cfg=CFG):
    c = cfg["confidence"]
    if (n_eff >= c["high_reviews"] and n_platforms >= c["high_platforms"]) or critic_listed:
        return "high"
    if n_eff >= c["medium_reviews"]:
        return "medium"
    return "low"
