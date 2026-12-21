"""Less noise in the list: jobs with a low score wait behind a line, an excluded company leaves at once, and a
saved job doesn't vanish when it closes."""

import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from jobradar.app import create_app
from jobradar.db import Database
from jobradar.filters import quick_reject
from jobradar.models import Job
from jobradar.scoring import WEAK

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-15T10:00:00+00:00"


def job(id_, company, title="Software Developer", source="workable"):
    return Job(source=source, external_id=id_, company=company, title=title, location="Braga",
               url=f"https://jobs.workable.com/view/{id_}")


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


@pytest.fixture
def client(tmp_path, db):
    config_path = tmp_path / "config.yaml"
    shutil.copy(ROOT / "config.example.yaml", config_path)
    return TestClient(create_app(config_path=config_path, db_path=db.path,
                                 refresh_kwargs={"fetchers": {}, "client": SimpleNamespace()}))


def companies(client):
    return sorted(j["company"] for j in client.get("/api/jobs").json())


def exclude(client, action, word):
    assert client.post("/api/filters", json={"action": action, "field": "exclude_companies", "word": word}).status_code == 200


# --- excluded companies ---

def test_an_excluded_company_is_matched_by_whole_words():
    search = {"exclude_companies": ["side", "balanças marques"]}
    assert quick_reject(job("1", "Side"), search) == "empresa excluída (side)"
    assert quick_reject(job("2", "BALANCAS MARQUES, Lda"), search).startswith("empresa excluída")
    assert not (quick_reject(job("3", "Riverside Software"), search) or "").startswith("empresa")


def test_an_excluded_company_leaves_the_list_at_once_and_undo_brings_it_back(client, db):
    for j in (job("1", "Mindrift"), job("2", "Mindrift", "Data Annotator"), job("3", "Uphold")):
        db.upsert(j, 50, [], {}, NOW)
    db.update("workable:2", status="guardada")
    exclude(client, "add", "mindrift")
    assert companies(client) == ["Mindrift", "Uphold"]  # the one you saved stays
    exclude(client, "remove", "mindrift")
    assert companies(client) == ["Mindrift", "Mindrift", "Uphold"]


def test_an_invalid_config_still_lists_the_jobs(client, db, tmp_path):
    db.upsert(job("1", "Uphold"), 50, [], {}, NOW)
    (tmp_path / "config.yaml").write_text("search: [", encoding="utf-8")
    assert companies(client) == ["Uphold"]


# --- jobs with a low score ---

def test_jobs_say_whether_their_score_is_low(client, db):
    db.upsert(job("1", "Low"), WEAK - 1, [], {}, NOW)
    db.upsert(job("2", "Enough"), WEAK, [], {}, NOW)
    assert {j["company"]: j["weak"] for j in client.get("/api/jobs").json()} == {"Low": True, "Enough": False}


def test_the_notification_can_leave_the_low_scores_out(db):
    db.upsert(job("1", "Low"), WEAK - 1, [], {}, NOW)
    db.upsert(job("2", "Enough"), WEAK, [], {}, NOW)
    assert [j["company"] for j in db.new_since(NOW, min_score=WEAK)] == ["Enough"]


# --- saved jobs ---

def test_a_saved_job_keeps_the_date_it_was_saved(db):
    db.upsert(job("1", "Uphold"), 50, [], {}, NOW)
    assert db.get("workable:1")["saved_at"] is None
    saved = db.update("workable:1", status="guardada")["saved_at"]
    assert saved
    assert db.update("workable:1", notes="call them")["saved_at"] == saved
    assert db.update("workable:1", status="nova")["saved_at"] is None


def test_a_reposted_job_keeps_the_date_it_was_saved(db):
    db.upsert(job("1", "Uphold"), 50, [], {}, NOW)
    saved = db.update("workable:1", status="guardada")["saved_at"]
    db.mark_gone("workable", set())
    db.upsert(job("2", "Uphold"), 50, [], {}, NOW)
    db.carry_over("workable", {"workable:2"})
    assert db.get("workable:2")["saved_at"] == saved and db.get("workable:1")["saved_at"] is None


def test_jobs_saved_before_the_date_existed_count_from_the_update(tmp_path):
    path = tmp_path / "old.db"
    old = Database(path)
    for id_, status in (("1", "guardada"), ("2", "nova")):
        old.upsert(job(id_, f"C{id_}"), 50, [], {}, NOW)
        old.update(f"workable:{id_}", status=status)
    old.conn.close()
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE jobs DROP COLUMN saved_at")
    conn.close()
    again = Database(path)
    first = again.get("workable:1")["saved_at"]
    assert first and again.get("workable:2")["saved_at"] is None
    again.conn.close()
    assert Database(path).get("workable:1")["saved_at"] == first  # only the first time


# --- the page ---

STATIC = ROOT / "jobradar" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")


def test_the_page_hides_low_scores_behind_a_line():
    assert 'v-if="weakCount"' in INDEX and "showWeak = !showWeak" in INDEX
    # searching, or a minimum of your own, looks through every job
    assert 'this.tab === "nova" && !this.query && !this.minScore' in APP_JS
    assert "&& !this.hidden(j))" in APP_JS  # the triage goes through the same jobs


def test_the_page_hides_new_jobs_nobody_decided_on_for_two_weeks():
    # 31 of the 40 applications with a date (21/12/2026) came within 14 days; the 9 later ones were all of jobs
    # seen in the app's first four days
    assert "const OLD_DAYS = 14;" in APP_JS
    assert 'v-if="oldCount"' in INDEX and "showOld = !showOld" in INDEX
    # a job that is weak and old waits behind the weak line only
    assert "j.weak ? !this.showWeak : this.isOld(j) && !this.showOld" in APP_JS
    assert "!weakCount && !oldCount" in INDEX  # "no jobs with these filters" only when nothing waits behind a line


def test_the_page_can_stop_showing_a_company_and_undo_it():
    assert INDEX.count("hideCompany(") == 2  # the card and the triage
    assert 'field: "exclude_companies", word' in APP_JS and "toastAction" in INDEX
    # IEFP doesn't name the company: excluding "entidade não divulgada" would hide every internship there
    assert INDEX.count('v-if="canHide(') == 2 and '!job.source.startsWith("iefp")' in APP_JS


def test_the_page_keeps_saved_jobs_that_closed_and_reminds_you():
    assert '[...APPLIED, "guardada"].includes(j.status)' in APP_JS
    assert 'v-if="savedDays(j)"' in INDEX


def test_the_new_texts_are_in_english_too():
    for text in ("1 vaga com pouco encaixe escondida", "{n} vagas com pouco encaixe escondidas", "Mostrar", "Esconder",
                 "1 vaga por decidir há mais de 2 semanas escondida", "{n} vagas por decidir há mais de 2 semanas escondidas",
                 "1 vaga por decidir há mais de 2 semanas na lista", "{n} vagas por decidir há mais de 2 semanas na lista",
                 "🚫 Não mostrar esta empresa", "As vagas da {company} deixam de aparecer.",
                 "Guardada há {n} dias: escrever a candidatura"):
        assert f'"{text}":' in APP_JS, text
