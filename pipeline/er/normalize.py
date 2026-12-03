"""Name / address / phone normalisation used by entity resolution and critic linkage."""
import math
import re

from unidecode import unidecode

STOP = {"restaurant", "restaurants", "resto", "inc", "ltd", "limited", "corp", "the", "toronto",
        "co", "company", "and", "cafe", "bar", "kitchen", "eatery", "ristorante"}
# words kept in names when stripping would leave nothing
_PUNCT = re.compile(r"[^a-z0-9 ]+")
_SPACE = re.compile(r"\s+")


def norm_name(s, strip_generic=True):
    """lowercase, transliterate accents, & -> and, drop punctuation and generic words."""
    if not isinstance(s, str):
        return ""
    s = unidecode(s).lower().replace("&", " and ").replace("+", " and ").replace("'", "")
    s = _SPACE.sub(" ", _PUNCT.sub(" ", s)).strip()
    if not strip_generic:
        return s
    toks = [t for t in s.split() if t not in STOP]
    return " ".join(toks) if toks else s


def phone10(s):
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return None
    d = re.sub(r"\D", "", str(s))
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else None


_ADDR = re.compile(r"^\s*(?:unit\s*\S+\s*[-,]?\s*)?(\d+)[a-z]?(?:\s*-\s*\d+[a-z]?)?\s+(.*)$", re.I)
STREET_ABBR = {"street": "st", "avenue": "ave", "av": "ave", "road": "rd", "boulevard": "blvd",
               "drive": "dr", "crescent": "cres", "court": "crt", "place": "pl", "square": "sq",
               "east": "e", "west": "w", "north": "n", "south": "s", "lane": "ln", "parkway": "pkwy",
               "circle": "cir", "terrace": "terr", "trail": "trl", "highway": "hwy", "gardens": "gdns"}


def split_address(s):
    """'1871 O'Connor Dr None M4A 1X1' -> ('1871', 'oconnor dr')"""
    if not isinstance(s, str):
        return None, None
    s = unidecode(s).lower().replace("'", "")
    s = re.sub(r"\b[a-z]\d[a-z]\s?\d[a-z]\d\b", " ", s)       # postal code
    s = re.sub(r"\bnone\b|,.*$|#.*$|\bunit\b.*$|\bsuite\b.*$", " ", s)
    m = _ADDR.match(s)
    if not m:
        return None, None
    num, street = m.group(1), m.group(2)
    toks = [STREET_ABBR.get(t, t) for t in _PUNCT.sub(" ", street).split()]
    return num, " ".join(toks[:4]).strip()


def domain(url):
    if not isinstance(url, str) or not url:
        return None
    m = re.search(r"(?:https?://)?(?:www\.)?([^/:?#]+)", url.lower())
    return m.group(1) if m else None


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
