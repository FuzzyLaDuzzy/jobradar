"""The countries JobRadar searches in (`search.country`, Portugal when it's missing): the words that name each one
in a job's location, its main cities, and the sources that only work in one country.

`current` is the country of the config loaded last (config.load / save_text call `use`), like i18n.language:
the job list and the salary on each job read it without the config at hand.
"""
from __future__ import annotations

COUNTRIES: dict[str, dict] = {
    # Main Portuguese cities only: a job naming a smaller town stays "unknown". Whichever of them is in the
    # chosen area counts as in it ("guarda" is left out: in Portuguese it is also a common verb).
    "pt": {"pt": "Portugal", "en": "Portugal", "words": ["portugal", "pt"],
           "cities": ["porto", "lisboa", "lisbon", "braga", "aveiro", "coimbra", "leiria", "setubal", "faro", "viseu",
                      "evora", "guimaraes", "braganca", "vila real", "viana do castelo", "castelo branco", "covilha",
                      "santarem", "beja", "portalegre", "funchal", "ponta delgada",
                      "maia", "matosinhos", "gaia", "oeiras", "sintra", "amadora", "cascais", "almada"]},
    # Elsewhere the words are names only, never codes: "de", "it", "at" and "be" are common words
    # ("Comunidad de Madrid" is not Germany). No city that is also a common word ("Nice").
    "es": {"pt": "Espanha", "en": "Spain", "words": ["spain", "espana"],
           "cities": ["madrid", "barcelona", "valencia", "sevilla", "seville", "zaragoza", "malaga", "bilbao",
                      "alicante", "murcia", "valladolid", "vigo", "granada", "a coruna"]},
    "fr": {"pt": "França", "en": "France", "words": ["france"],
           "cities": ["paris", "lyon", "marseille", "toulouse", "nantes", "strasbourg", "montpellier", "bordeaux",
                      "lille", "rennes", "grenoble", "sophia antipolis"]},
    "de": {"pt": "Alemanha", "en": "Germany", "words": ["germany", "deutschland"],
           "cities": ["berlin", "munich", "munchen", "hamburg", "frankfurt", "cologne", "koln", "stuttgart",
                      "dusseldorf", "leipzig", "dresden", "nuremberg", "nurnberg", "hanover", "hannover", "karlsruhe"]},
    "it": {"pt": "Itália", "en": "Italy", "words": ["italy", "italia"],
           "cities": ["milan", "milano", "rome", "roma", "turin", "torino", "naples", "napoli", "bologna", "florence",
                      "firenze", "genoa", "genova", "padua", "padova", "verona"]},
    "nl": {"pt": "Países Baixos", "en": "Netherlands", "words": ["netherlands", "nederland", "holland"],
           "cities": ["amsterdam", "rotterdam", "the hague", "den haag", "utrecht", "eindhoven", "groningen", "delft",
                      "leiden"]},
    "be": {"pt": "Bélgica", "en": "Belgium", "words": ["belgium", "belgique", "belgie"],
           "cities": ["brussels", "bruxelles", "brussel", "antwerp", "antwerpen", "ghent", "liege", "leuven",
                      "mechelen"]},
    "ie": {"pt": "Irlanda", "en": "Ireland", "words": ["ireland"],
           "cities": ["dublin", "cork", "galway", "limerick", "waterford"]},
    "at": {"pt": "Áustria", "en": "Austria", "words": ["austria", "osterreich"],
           "cities": ["vienna", "wien", "graz", "linz", "salzburg", "innsbruck"]},
    "lu": {"pt": "Luxemburgo", "en": "Luxembourg", "words": ["luxembourg", "luxemburg"],
           "cities": ["luxembourg", "esch-sur-alzette"]},
    "fi": {"pt": "Finlândia", "en": "Finland", "words": ["finland", "suomi"],
           "cities": ["helsinki", "espoo", "tampere", "turku", "oulu"]},
}
# A remote job open to "Europe", "EU", "EMEA" or a CET time zone counts as in your country
EUROPE_WORDS = ["europe", "europa", "eu", "emea", "cet"]
# Sources that only have jobs in one country: switched off elsewhere (the others work anywhere)
ONLY_IN = {kind: "pt" for kind in ("itjobs", "landingjobs", "netempregos", "sapo", "randstad", "sysmatch", "eurotux",
                                   "balancasmarques", "workinbraga", "iefp")}

current = "pt"


def code_of(search: dict) -> str:
    return str(search.get("country") or "pt").strip().lower()


def use(cfg: dict) -> None:
    global current
    current = code_of(cfg.get("search") or {})


def words(code: str) -> list[str]:
    return list((COUNTRIES.get(code) or {}).get("words") or [])


def other_places(code: str) -> list[str]:
    """The cities a job can name to be somewhere else: in Portugal the Portuguese ones, as always;
    elsewhere every city of every country."""
    if code == "pt":
        return list(COUNTRIES["pt"]["cities"])
    return list(dict.fromkeys(city for country in COUNTRIES.values() for city in country["cities"]))


def salary_months(code: str) -> int:
    return 14 if code == "pt" else 12


def off_sources(code: str) -> set[str]:
    return {kind for kind, country in ONLY_IN.items() if country != code}


def choices(language: str) -> list[dict]:
    return [{"code": code, "name": names["en" if language == "en" else "pt"]} for code, names in COUNTRIES.items()]
