"""Hand-entered critic facts (names, distinctions, ranks, years only — no critic text).

Collected 2026-12-03 from the public pages listed in source_url. Re-run to regenerate
data/critics/*.csv; edit the lists below (not the CSVs) to correct an entry.

Known gaps (documented in the About page):
  * Michelin 2026: the 54 *returning* "Recommended" restaurants could not be retrieved from an
    accessible public source (the Michelin site must not be scraped). Only the 11 new ones are listed.
  * La Liste: only the 2025 edition's Toronto entries were reachable; stored with year=2025 so the
    time decay discounts them.
"""
import csv
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "critics"
COLS = ["list", "name", "distinction", "rank", "score", "year", "city", "new_entry", "source_url"]

MICH = "https://tastet.ca/en/news/michelin-guide-toronto-2026-all-the-award-winners/"
C100 = "https://canadas100best.com/best-restaurants/2026/?city=Toronto"
C100N = "https://canadas100best.com/best-new-restaurants/"
NA50 = "https://www.theworlds50best.com/stories/News/north-americas-50-best-restaurants-2026-1-50-list.html"
LALI = "https://streetsoftoronto.com/food/restaurants/7-toronto-restaurants-just-made-this-prestigious-list-of-top-1000-in-the-world/"
OT = "https://www.ctvnews.ca/toronto/photos/2026/11/09/of-opentables-best-restaurants-in-canada-31-in-toronto-made-the-cut-heres-where/"
FOOD = "https://www.ctvnews.ca/toronto/photos/2026/03/26/these-23-restaurants-are-the-best-in-toronto-already-this-year-according-to-a-food-magazine/"

michelin = (
    [("Restaurant Pearl Morissette", "2star", "Lincoln", "no")]
    + [(n, "1star", "Toronto", "no") for n in [
        "aKin", "Alo", "DaNico", "Don Alfonso 1890", "Edulis", "Enigma Yorkville",
        "Kaiseki Yu-zen Hashimoto", "Kappo Sato", "Osteria Giulia", "Quetzal",
        "Restaurant 20 Victoria", "Shoushin", "Sushi Masaki Saito"]]
    + [("The Pine", "1star", "Creemore", "no")]
    + [(n, "bib", "Toronto", "no") for n in [
        "Alma", "Bar Raval", "BB's", "Campechano", "Cherry Street Bar-B-Que", "Chica's Chicken",
        "Conejo Negro", "Enoteca Sociale", "Favorites Thai", "Grey Gardens",
        "Indian Street Food Company", "Mhel", "Puerto Bravo", "R&D", "Rasa", "Ricky + Olivia",
        "SumiLicious Smoked Meat & Deli", "Sunnys Chinese", "The Ace", "The Cottage Cheese",
        "Tiflisi", "White Lily Diner"]]
    + [("7 Enoteca", "bib", "Oakville", "no"), ("Barrel Heart Brewing", "bib", "Dundas", "no"),
       ("Guru Lukshmi", "bib", "Mississauga", "no"), ("Sundays", "bib", "Uxbridge", "no")]
    + [(n, "bib", "Toronto", "yes") for n in
       ["Antylia", "Golden Horseshoe Barbecue", "The Lunch Lady of Saigon"]]
    + [("Les Incompetents", "bib", "St. Catharines", "yes"), ("RPM Bakehouse", "bib", "Jordan", "yes")]
    + [(n, "recommended", "Toronto", "yes") for n in
       ["156 ONEFIVESIX", "Bar Allegro", "Bar ARDO", "Bar Eugenie", "Liliana", "PUNCH", "Takja"]]
    + [("LORE", "recommended", "Collingwood", "yes"), ("oddBird", "recommended", "St. Catharines", "yes"),
       ("Pho Ngoc Yen", "recommended", "Mississauga", "yes"),
       ("Revé", "recommended", "Niagara-on-the-Lake", "yes")]
)

c100 = [(4, "Quetzal"), (5, "Edulis"), (7, "Alo"), (10, "20 Victoria"), (14, "Linny's"),
        (19, "Dreyfus"), (27, "aKin"), (30, "Mhel"), (32, "Casa Paco"), (35, "N.L. Ginzburg"),
        (37, "Sammarco"), (38, "DaNico"), (41, "Prime Seafood Palace"), (46, "Takja BBQ"),
        (52, "Sushi Masaki Saito"), (55, "Actinolite"), (62, "Sushi Yugen"), (82, "Enigma"),
        (85, "Don Alfonso 1890"), (86, "Bar Eugenie"), (89, "Giulietta"), (92, "DaiLo"),
        (94, "Sunnys Chinese")]
c100_new = [(6, "N.L. Ginzburg"), (7, "Sammarco")]
na50 = [(8, "Quetzal", "no"), (25, "Edulis", "yes"), (28, "Mhel", "no")]
la_liste = [("Alo", 95), ("Edulis", 94), ("20 Victoria", 81.5), ("Don Alfonso 1890", 78.5),
            ("Sushi Masaki Saito", 76), ("Osteria Giulia", 76), ("Quetzal", 76)]
opentable = ["aKin", "Alo", "Aloette", "Bar Isabel", "DaiLo", "DaNico", "Don Alfonso 1890",
             "Estiatorio Milos", "Giulietta", "Le Swan", "Lee", "Liliana", "Linny's",
             "Mamakas Taverna", "Mineral", "Pasta Privato", "Prime Seafood Palace", "Quetzal",
             "Richmond Station", "Scaramouche", "Seahorse", "Shinji", "Sorrel", "Sunnys Chinese",
             "Sushi Yugen", "Takja BBQ House", "The Chase", "The French Kitchen", "The Lunch Lady",
             "The Onda"]
foodism = ["DaNico", "Sushi Yugen", "Alo", "Don Alfonso 1890", "Sushi Kiwami", "Akin",
           "Radici Project", "Yan Dining Room", "Arbequina", "Henry's Restaurant", "Bar Prima",
           "The Chase", "Lyla", "Morrellina's", "Louf", "Belle Isle", "Bernhardt's",
           "The Lunch Lady of Saigon", "Hawker", "The Berczy Tavern", "Ricky + Olivia",
           "Stefano's Diner", "MSSM"]


def write(fname, rows):
    with open(OUT / fname, "w", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLS})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    write("michelin_2026.csv", [dict(list="michelin", name=n, distinction=d, year=2026, city=c,
                                     new_entry=ne, source_url=MICH) for n, d, c, ne in michelin])
    write("c100_2026.csv",
          [dict(list="c100", name=n, rank=r, year=2026, city="Toronto", source_url=C100) for r, n in c100]
          + [dict(list="c100_new", name=n, rank=r, year=2026, city="Toronto", new_entry="yes",
                  source_url=C100N) for r, n in c100_new])
    write("na50_2026.csv", [dict(list="na50", name=n, rank=r, year=2026, city="Toronto", new_entry=ne,
                                 source_url=NA50) for r, n, ne in na50])
    write("la_liste_2025.csv", [dict(list="la_liste", name=n, score=s, year=2025, city="Toronto",
                                     source_url=LALI) for n, s in la_liste])
    write("opentable_2026.csv", [dict(list="opentable", name=n, year=2026, city="Toronto", source_url=OT)
                                 for n in opentable])
    write("foodism_2026.csv", [dict(list="foodism", name=n, rank=i + 1, year=2026, city="Toronto",
                                    source_url=FOOD) for i, n in enumerate(foodism)])
    print("critic CSVs written to", OUT)


if __name__ == "__main__":
    main()
