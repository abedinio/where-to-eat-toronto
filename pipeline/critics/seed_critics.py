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

# Canada's 50 Best Bars 2026 (Canada's 100 Best, April 2026). #50: CTV and BlogTO say Sweaty Betty's
# (En Primeur Club lists Sneaky Dee's); we follow the two news sources.
C50B = ("https://www.ctvnews.ca/toronto/photos/2026/04/30/canadas-best-50-bars-for-the-year-have-been-"
        "revealed-which-ones-in-your-city-made-the-cut-2/")
c50bars = [(2, "Bar Pompette", ""), (4, "Civil Liberties", ""), (5, "Library Bar", "Best Hotel Bar"),
           (6, "Cry Baby Gallery", ""), (8, "XXX", ""), (10, "Bar Raval", ""), (13, "Suite 115", ""),
           (14, "No Vacancy", "Best New Bar"), (16, "Civil Works", ""), (22, "Black Dice Cafe", ""),
           (25, "Doc's Green Door Lounge", ""), (27, "Gift Shop", ""), (28, "Bar Mordecai", ""),
           (31, "915 Dupont", ""), (38, "416 Snack Bar", ""), (39, "Simpl Things", ""),
           (42, "Prequel & Co. Apothecary", ""), (47, "Lonely Diner", ""), (48, "Mother", ""),
           (49, "Cocktail Bar", ""), (50, "Sweaty Betty's", "")]
# North America's 50 Best Bars 2026: 1-50 (22 Apr 2026) and 51-100 (31 Mar 2026)
NA50B = "https://www.theworlds50best.com/stories/News/north-americas-50-best-bars-2026-the-list.html"
NA50B2 = "https://www.the50.com/stories/News/north-americas-50-best-bars-2026-51-100-list.html"
na50bars = [(8, "Bar Pompette", "no"), (19, "Library Bar", "no"), (22, "Mother", "no"), (29, "Civil Works", "no"),
            (54, "Civil Liberties", "no"), (69, "Cry Baby Gallery", "no"), (74, "Suite 115", "yes"),
            (82, "No Vacancy", "yes"), (90, "Slice of Life", "no"), (94, "Bar Mordecai", "no")]
# Air Canada's Best New Restaurants (enRoute), Toronto entries of the Top 10
ACBN26 = ("https://streetsoftoronto.com/food/restaurants/toronto-just-got-snubbed-on-air-canadas-new-restaurant-"
          "list-only-one-lone-restaurant-made-the-cut/")
ACBN25 = ("https://www.aircanada.com/media/the-air-canada-best-new-restaurant-top-10-list-is-here-spotlighting-"
          "the-countrys-fresh-and-innovative-culinary-talent/")
acbn = [(10, "Bar Eugenie", "Best Design", 2026, ACBN26),
        (3, "aKin", "", 2025, ACBN25), (5, "Maven", "", 2025, ACBN25), (7, "Yan Dining Room", "", 2025, ACBN25)]
# MICHELIN Guide Toronto & Region 2026 special awards (City of Toronto only; LORE is in Collingwood)
MAW = "https://www.michelin.com/en/publications/products-and-services/the-michelin-guide-2026-toronto"
michelin_awards = [("156 ONEFIVESIX", "Exceptional Cocktails Award"), ("20 Victoria", "Sommelier Award"),
                   ("Golden Horseshoe Barbecue", "Young Chef Award"), ("Antylia", "Mindful Voices")]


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
    write("bars_2026.csv",
          [dict(list="c50bars", name=n, rank=r, distinction=d, year=2026, city="Toronto", source_url=C50B)
           for r, n, d in c50bars]
          + [dict(list="na50bars", name=n, rank=r, year=2026, city="Toronto", new_entry=ne,
                  source_url=NA50B if r <= 50 else NA50B2) for r, n, ne in na50bars])
    write("aircanada_best_new.csv", [dict(list="acbn", name=n, rank=r, distinction=d, year=y, city="Toronto",
                                          new_entry="yes", source_url=u) for r, n, d, y, u in acbn])
    write("michelin_awards_2026.csv", [dict(list="michelin_award", name=n, distinction=d, year=2026,
                                            city="Toronto", source_url=MAW) for n, d in michelin_awards])
    print("critic CSVs written to", OUT)


if __name__ == "__main__":
    main()
