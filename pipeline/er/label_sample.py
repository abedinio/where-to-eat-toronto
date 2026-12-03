"""Draw candidate pairs for hand-labelling (SPEC §7 test_er: 200 labelled pairs).

Writes data/er_labels.csv with an empty `label` column. Fill each row with `same` or `different`
(by checking Street View / the websites), then run pytest tests/test_er.py.
The sample mixes pairs the matcher accepts and near-misses it rejects, so both precision and recall are tested.
"""
import csv
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import build_master as BM  # noqa: E402
from er.match import Index, pair_score  # noqa: E402

OUT = HERE.parents[1] / "data" / "er_labels.csv"


def main(n=240, seed=7):
    random.seed(seed)
    ov = BM.load_overture()
    ds, _, _ = BM.load_dinesafe()
    idx = Index(list(ov))
    accepted, near = [], []
    for d in random.sample(ds, 6000):
        for i in idx.candidates(d):
            ok, s, f = pair_score(ov[i], d)
            if ok:
                accepted.append((ov[i], d, f))
            elif f["dist"] < 150 and f["name_sim"] >= 45:
                near.append((ov[i], d, f))
    pairs = random.sample(accepted, min(n // 2, len(accepted))) + random.sample(near, min(n // 2, len(near)))
    random.shuffle(pairs)
    with open(OUT, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["a_name", "a_address", "a_phone", "a_lat", "a_lon", "b_name", "b_address", "b_phone", "b_lat",
                    "b_lon", "dist_m", "name_sim", "predicted", "label"])
        for a, b, f in pairs:
            ok = pair_score(a, b)[0]
            w.writerow([a["name"], a["address"], a["phone"], a["lat"], a["lon"], b["name"], b["address"], b["phone"],
                        b["lat"], b["lon"], round(f["dist"]), round(f["name_sim"]), "same" if ok else "different", ""])
    print(f"wrote {len(pairs)} pairs to {OUT} — fill the `label` column")


if __name__ == "__main__":
    main()
