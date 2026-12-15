"""JobRadar outside Portugal: the country in `search`, what it changes, and the sources it switches off."""
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from jobradar import config as config_mod, countries, sources
from jobradar.app import create_app
from jobradar.db import Database
from jobradar.models import Job
from jobradar.refresh import run_refresh

ROOT = Path(__file__).resolve().parent.parent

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


def test_a_search_abroad_does_not_read_the_portuguese_sources(tmp_path, cfg):
    cfg["search"].update(country="es", locations=["madrid"], locations_primary=["madrid"])
    read = []
    fetchers = {kind: (lambda kind: lambda c, e, prefilter=None: read.append(kind) or [])(kind)
                for kind in ("itjobs", "netempregos", "workable")}
    runs = run_refresh(cfg, Database(tmp_path / "t.db"), client=SimpleNamespace(), fetchers=fetchers, score=False)
    assert read == ["workable"]
    assert {r["source"] for r in runs} == {"workable"}


def test_the_sources_in_use_leave_out_the_ones_off_in_the_country(cfg):
    assert {"itjobs", "workable"} <= sources.labels_in_use(cfg)
    cfg["search"]["country"] = "es"
    in_use = sources.labels_in_use(cfg)
    assert "itjobs" not in in_use and "workable" in in_use


def stored(external_id, title, source):  # different titles: the same title would be merged as one job
    return Job(source=source, external_id=external_id, company="Acme", title=title, location="Braga",
               url="https://example.com")


def test_jobs_of_a_switched_off_source_leave_the_lists_and_come_back_with_portugal(tmp_path, monkeypatch):
    db = Database(tmp_path / "t.db")
    for j in (stored("1", "Backend Developer", "itjobs"), stored("2", "Frontend Developer", "itjobs"),
              stored("3", "Data Engineer", "workable")):
        db.upsert(j, 50, [], {}, "2026-12-14T09:00:00+00:00")
    db.update("itjobs:2", status="candidatei")
    monkeypatch.setattr(countries, "current", "es")
    assert {j["uid"] for j in db.all_jobs()} == {"itjobs:2", "workable:3"}
    monkeypatch.setattr(countries, "current", "pt")
    assert len(db.all_jobs()) == 3


@pytest.fixture
def client_es(tmp_path):
    config_path = tmp_path / "config.yaml"
    shutil.copy(ROOT / "config.example.yaml", config_path)
    config_mod.update({("search", "country"): "es"}, config_path)
    app = create_app(config_path=config_path, db_path=tmp_path / "test.db",
                     refresh_kwargs={"fetchers": {}, "client": SimpleNamespace()})
    return TestClient(app)


def test_the_countries_endpoint_says_which_sources_are_off(client_es):
    data = client_es.get("/api/countries").json()
    assert data["current"] == "es"
    assert {"code": "es", "name": "Espanha"} in data["countries"]
    assert "itjobs" in data["off"] and "workable" not in data["off"]


STATIC = ROOT / "jobradar" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")


def test_the_profile_has_a_country_that_empties_the_zone_when_changed_by_hand():
    assert 'v-model="profile.country"' in INDEX
    assert '@change="profile.locations = []"' in INDEX   # @change, not a watcher: the CV sets both at once


def test_the_welcome_screen_starts_with_the_country_and_hides_itjobs_abroad():
    assert 'v-model="welcomeCountry"' in INDEX
    assert 'g.key !== "ITJOBS_API_KEY"' in APP_JS


def test_the_sources_window_says_which_sources_are_off():
    assert "Só para Portugal: desligadas enquanto o país for {country} ({sources})." in INDEX


def test_bliss_applies_and_shows_the_country():
    assert '["positions", "locations", "roles", "levels", "allow_remote", "country"]' in APP_JS
    assert "País: {value}" in APP_JS


def test_the_welcome_screen_waits_for_the_country_and_never_leaves_it_behind():
    assert 'Promise.all([this.api("/api/keys"), ready])' in APP_JS  # the country is known before it is shown
    assert "if (this.welcomeCountry !== this.country) this.openProfile();" in APP_JS  # saved only there


def test_a_country_from_the_cv_without_a_city_empties_the_zone():
    assert "if (this.profile.country !== before && !(profile.locations || []).length) this.profile.locations = [];" in APP_JS


def test_saving_the_settings_reloads_the_country():
    start = APP_JS.index("async saveConfig()")
    assert "this.loadCountries()" in APP_JS[start:APP_JS.index("\n    },", start)]
