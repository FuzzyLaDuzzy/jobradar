"""A source that stops being read keeps its jobs open for ever: after two days each one says since when nobody knows."""

from pathlib import Path

import pytest

from jobradar.bliss import snapshot
from jobradar.db import Database
from jobradar.models import Job

STATIC = Path(__file__).resolve().parent.parent / "jobradar" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
OLD, RECENT, NOW = "2026-11-15T21:00:00+00:00", "2026-12-26T09:00:00+00:00", "2026-12-27T21:00:00+00:00"


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.db")
    add(db, "workday:Accenture", "1")
    run(db, "workday:Accenture", OLD)
    run(db, "workday:Accenture", NOW, "error")
    run(db, "itjobs", NOW)
    return db


def add(db, source, id_, company="Accenture", title="DevOps Engineer"):
    db.upsert(Job(source=source, external_id=id_, company=company, title=title, location="Braga",
                  url=f"https://example.com/{source}/{id_}"), 50, [], {}, OLD)


def run(db, source, at, status="ok"):
    db.add_run(source=source, started_at=at, finished_at=at, status=status, fetched=1, kept=1, new=0, message="")


def since(db):
    return {j["uid"]: j["unconfirmed"] for j in db.all_jobs()}


def test_a_source_that_fails_for_days_says_since_when(db):
    assert since(db) == {"workday:Accenture:1": OLD}


def test_a_failure_of_a_day_or_so_says_nothing(db):
    # 58 days of searches: the passing failures lasted 1.3 days at most
    add(db, "iefp", "1", "IEFP", "Programador")
    run(db, "iefp", RECENT)
    run(db, "iefp", NOW, "error")
    assert since(db)["iefp:1"] is None


def test_the_computer_being_off_for_a_week_says_nothing(tmp_path):
    db = Database(tmp_path / "off.db")
    add(db, "itjobs", "1")
    run(db, "itjobs", OLD)
    # reading the replies ("See now") isn't a search, and neither is a search where nothing could be read
    run(db, "replies", NOW)
    run(db, "itjobs", NOW, "error")
    assert since(db) == {"itjobs:1": None}


def test_a_source_taken_out_of_the_config_counts_too(tmp_path):
    db = Database(tmp_path / "gone.db")
    add(db, "workday:Euronext", "1")
    run(db, "workday:Euronext", OLD)
    run(db, "itjobs", NOW)
    assert since(db) == {"workday:Euronext:1": OLD}


def test_jobs_no_search_reads_say_nothing(db):
    # added by hand, or found in your email: they never had a source to confirm them
    add(db, "manual", "1", "Bosch", "AI Engineer")
    assert since(db)["manual:1"] is None


def test_another_site_that_still_lists_it_confirms_it(db):
    add(db, "itjobs", "9")
    (card,) = db.all_jobs()
    assert card["source"] == "workday:Accenture" and card["unconfirmed"] is None
    db.mark_gone("itjobs", set())  # closed there: that says nothing about the company's own page
    (card,) = db.all_jobs()
    assert card["unconfirmed"] == OLD


def test_a_closed_job_is_closed(db):
    db.update("workday:Accenture:1", status="guardada")
    db.mark_gone("workday:Accenture", set())
    assert since(db) == {"workday:Accenture:1": None}


def test_the_card_and_the_triage_show_it():
    assert "v-else-if=\"j.unconfirmed && !inApplications(j)\"" in INDEX
    assert 'v-if="triageJob.unconfirmed"' in INDEX


def test_bliss_knows(db):
    cfg = {"search": {"locations": ["Braga"]}, "profile": {}}
    assert "nova (por confirmar desde 2026-11-15" in snapshot(db, cfg, "devops")
