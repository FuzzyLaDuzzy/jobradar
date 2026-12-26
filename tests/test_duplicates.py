"""The same job on two sites (the company's page and ITJobs, say) is one card, and its status reaches both."""

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from jobradar.app import create_app
from jobradar.db import Database, duplicate_key
from jobradar.models import Job

ROOT = Path(__file__).resolve().parents[1]
NOW = "2026-11-02T10:00:00+00:00"


def job(source, external_id, title, company="Eurotux", location="Braga", score=50):
    return Job(source=source, external_id=external_id, company=company, title=title, location=location,
               url=f"https://example.com/{source}/{external_id}"), score


def test_same_company_and_title_is_the_same_job():
    key = lambda title, company="Eurotux, S.A.", location="Braga": duplicate_key(
        {"title": title, "company": company, "location": location})
    assert key("Cybersecurity Specialist") == key("Cybersecurity Specialist (M/F) - Braga")
    assert key("Cybersecurity Specialist") == key("CYBERSECURITY SPECIALIST (Ref 004-2026)", company="EUROTUX")
    assert key("Java Developer") == key("JAVA Developer (HYBRID @Braga)") == key("Java Developer - Híbrido")
    assert key("Java Developer (Hybrid @ Porto)") != key("Java Developer")  # another city, another job
    assert key("Hybrid Cloud Engineer") != key("Cloud Engineer")  # only at the end
    assert key("Developer (Java)") != key("Developer (Python)")  # other brackets count
    assert key("DevOps Engineer") != key("DevOps Engineer", company="Accenture")  # other company, other job
    assert duplicate_key({"title": "Dev", "company": ""}) is None  # no company: never merged


def test_one_card_with_the_other_sites(tmp_path):
    db = Database(tmp_path / "t.db")
    for j, score in [job("itjobs", "1", "Cybersecurity Specialist", score=70),
                     job("eurotux", "cyber", "Cybersecurity Specialist", score=60),
                     job("itjobs", "2", "DevOps Engineer", company="KCS IT")]:
        db.upsert(j, score, [], {}, NOW)
    jobs = db.all_jobs()
    assert len(jobs) == 2
    cyber = next(j for j in jobs if j["title"] == "Cybersecurity Specialist")
    # the company's own posting is the card, even with a lower score; ITJobs is a link on it
    assert cyber["source"] == "eurotux"
    assert cyber["also_on"] == [{"source": "itjobs", "url": "https://example.com/itjobs/1"}]


def test_same_title_twice_in_one_source_is_two_jobs(tmp_path):
    db = Database(tmp_path / "t.db")
    for j, score in [job("smartrecruiters:BoschGroup", "1", "Data Analyst (f/m/div.)", company="Bosch Group"),
                     job("smartrecruiters:BoschGroup", "2", "Data Analyst (f/m/div.)", company="Bosch Group")]:
        db.upsert(j, score, [], {}, NOW)
    db.update("smartrecruiters:BoschGroup:1", status="candidatei")
    jobs = db.all_jobs()
    assert len(jobs) == 2 and all(j["also_on"] == [] for j in jobs)  # two teams, two postings
    assert db.copies("smartrecruiters:BoschGroup:1") == []  # applying to one doesn't touch the other


def test_a_new_posting_like_one_you_applied_to_says_so(tmp_path):
    # Accenture, 01/12/2026: two "Java Developer - Braga" (two openings), rejected on one, the other still new
    db = Database(tmp_path / "t.db")
    for j, score in [job("workday:Accenture", "R1", "Java Developer - Braga", company="Accenture"),
                     job("workday:Accenture", "R2", "Java Developer - Braga", company="Accenture"),
                     job("workday:Accenture", "R3", "Python Developer - Braga", company="Accenture")]:
        db.upsert(j, score, [], {}, NOW)
    db.update("workday:Accenture:R1", status="rejeitada")
    by = {j["uid"]: j for j in db.all_jobs()}
    assert len(by) == 3  # still two jobs
    applied_at = by["workday:Accenture:R1"]["applied_at"]
    assert applied_at and by["workday:Accenture:R2"]["applied_twin"] == {"status": "rejeitada", "applied_at": applied_at}
    assert by["workday:Accenture:R1"]["applied_twin"] is None  # the one you applied to
    assert by["workday:Accenture:R3"]["applied_twin"] is None  # another title


def test_status_and_notes_reach_every_copy(tmp_path):
    config_path = tmp_path / "config.yaml"
    shutil.copy(ROOT / "config.example.yaml", config_path)
    client = TestClient(create_app(config_path=config_path, db_path=tmp_path / "t.db"))
    db = client.app.state.db
    for j, score in [job("itjobs", "1", "Cybersecurity Specialist"), job("eurotux", "cyber", "Cybersecurity Specialist")]:
        db.upsert(j, score, [], {}, NOW)

    client.patch("/api/jobs/itjobs:1", json={"status": "candidatei", "notes": "Enviei o CV"})
    copy = db.get("eurotux:cyber")
    assert copy["status"] == "candidatei" and copy["notes"] == "Enviei o CV" and copy["applied_at"]
    # the card is now the one you acted on, and it is still a single card
    [card] = client.get("/api/jobs").json()
    assert card["status"] == "candidatei" and len(card["also_on"]) == 1


def test_a_company_written_together_or_apart_is_one_company():
    """Net-Empregos writes "iU Talent", Sapo "IUTalent"; the title's dash may be a hyphen or an en dash."""
    key = lambda title, company: duplicate_key({"title": title, "company": company, "location": "Braga"})
    assert key("AI Engineer – Agentic Development (M/F) - Braga", "IUTalent") == key(
        "AI Engineer - Agentic Development (M/F) - Braga", "iU Talent")


def test_a_group_and_its_companies_are_one_employer():
    """Sapo lists the Balanças Marques and SDILAB jobs under their group, Grupo JPM."""
    key = lambda company: duplicate_key({"title": "Agentic Development Engineer", "company": company,
                                         "location": "Braga"})
    assert key("Grupo JPM") == key("SDILAB") == key("Balanças Marques")
    assert key("Grupo JPM") != key("Bosch")


def test_an_alert_that_repeats_a_job_is_one_card(tmp_path):
    # LinkedIn, 16/12/2026: one job under several numbers, written "Braga", "Braga e Região" or "Braga, Portugal"
    db = Database(tmp_path / "t.db")
    for j, score in [job("linkedin_alerts", "1", "Data Engineer | Braga (m/f/d)"),
                     job("linkedin_alerts", "2", "Data Engineer | Braga (m/f/d)", location="Braga e Região"),
                     job("linkedin_alerts", "3", "Data Engineer", location="Braga, Portugal"),
                     job("linkedin_alerts", "4", "Data Engineer", location="Porto, Portugal")]:
        db.upsert(j, score, [], {}, NOW)
    assert sorted(j["location"].split()[0].strip(",") for j in db.all_jobs()) == ["Braga", "Porto"]  # another city, another job
    assert sorted(db.copies("linkedin_alerts:1")) == ["linkedin_alerts:2", "linkedin_alerts:3"]  # discard one, discard all


def test_the_company_page_is_the_card_not_the_alert(tmp_path):
    # an alert brings no description, so its score says little: Deloitte's own page is the one to read
    db = Database(tmp_path / "t.db")
    for j, score in [job("linkedin_alerts", "1", "AI Consultant", company="Deloitte", score=54),
                     job("linkedin_alerts", "2", "AI Consultant", company="Deloitte", score=54),
                     job("successfactors:Deloitte", "9", "AI Consultant", company="Deloitte", score=48)]:
        db.upsert(j, score, [], {}, NOW)
    db.mark_gone("linkedin_alerts", {"linkedin_alerts:2"})
    [card] = db.all_jobs()
    assert card["source"] == "successfactors:Deloitte"
    assert [o["url"] for o in card["also_on"]] == ["https://example.com/linkedin_alerts/2"]  # one link, the open one
