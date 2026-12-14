"""JobRadar outside Portugal: the country in `search`, what it changes, and the sources it switches off."""
import yaml

from jobradar import config as config_mod, countries

PORTUGAL_CITIES = ["porto", "lisboa", "lisbon", "braga", "aveiro", "coimbra", "leiria", "setubal", "faro", "viseu",
                   "evora", "guimaraes", "braganca", "vila real", "viana do castelo", "castelo branco", "covilha",
                   "santarem", "beja", "portalegre", "funchal", "ponta delgada",
                   "maia", "matosinhos", "gaia", "oeiras", "sintra", "amadora", "cascais", "almada"]
PT_ONLY = {"itjobs", "landingjobs", "netempregos", "sapo", "randstad", "sysmatch", "eurotux", "balancasmarques",
           "workinbraga", "iefp"}


def test_country_defaults_to_portugal_and_is_read_without_case_or_spaces():
    assert countries.code_of({}) == "pt"
    assert countries.code_of({"country": None}) == "pt"
    assert countries.code_of({"country": " ES "}) == "es"


def test_portugal_keeps_todays_cities_and_other_countries_see_every_city():
    assert countries.other_places("pt") == PORTUGAL_CITIES
    abroad = set(countries.other_places("es"))
    assert {"berlin", "paris", "barcelona", "madrid", "braga", "dublin"} <= abroad


def test_country_words_are_names_never_short_codes():
    assert countries.words("pt") == ["portugal", "pt"]
    assert countries.words("es") == ["spain", "espana"]
    assert countries.words("xx") == []
    for code in countries.COUNTRIES:
        if code != "pt":
            assert all(len(word) > 2 for word in countries.words(code)), code


def test_salary_months_by_country():
    assert countries.salary_months("pt") == 14
    assert countries.salary_months("de") == 12


def test_portuguese_sources_are_off_outside_portugal():
    assert countries.off_sources("pt") == set()
    assert countries.off_sources("es") == PT_ONLY


def test_country_choices_in_the_app_language_with_portugal_first():
    assert countries.choices("pt")[0] == {"code": "pt", "name": "Portugal"}
    assert {"code": "es", "name": "Espanha"} in countries.choices("pt")
    assert {"code": "es", "name": "Spain"} in countries.choices("en")
    assert len(countries.choices("en")) == 11


def test_the_config_refuses_a_country_not_in_the_table(cfg):
    cfg["search"]["country"] = "uk"
    assert any("search.country" in error for error in config_mod.validate(cfg))
    cfg["search"]["country"] = "es"
    assert not any("search.country" in error for error in config_mod.validate(cfg))


def test_loading_the_config_sets_the_current_country(tmp_path, cfg):
    cfg["search"]["country"] = "es"
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    config_mod.load(path)
    assert countries.current == "es"


def test_the_example_config_is_in_portugal(cfg):
    assert cfg["search"]["country"] == "pt"
