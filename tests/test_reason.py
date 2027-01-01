"""Why you discarded a job: one tap, for the AI and for the filter it suggests."""

import json
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from jobradar import scoring
from jobradar.app import create_app
from jobradar.db import DISCARD_REASONS, Database
from jobradar.models import Job

ROOT = Path(__file__).resolve().parent.parent
APP_JS = (ROOT / "jobradar" / "static" / "app.js").read_text(encoding="utf-8")
NOW = "2027-01-01T10:00:00+00:00"


def job(id_, source="workable", title="SAP Consultant"):
    return Job(source=source, external_id=id_, company="Gamma", title=title, location="Braga", url=f"https://x.test/{id_}")


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.db")
    db.upsert(job("1"), 50, [], {}, NOW)
    return db


@pytest.fixture
def config(tmp_path):
    shutil.copy(ROOT / "config.example.yaml", tmp_path / "config.yaml")
    return tmp_path / "config.yaml"


@pytest.fixture
def client(config, tmp_path):
    return TestClient(create_app(config_path=config, db_path=tmp_path / "test.db"))


def test_the_reason_stays_while_the_job_is_discarded(db):
    assert db.update("workable:1", status="descartada")["discard_reason"] is None  # it can be left unsaid
    assert db.update("workable:1", reason="tipo")["discard_reason"] == "tipo"
    assert db.update("workable:1", notes="x")["discard_reason"] == "tipo"
    assert db.update("workable:1", reason="")["discard_reason"] is None
    db.update("workable:1", reason="anos")
    assert db.update("workable:1", status="nova")["discard_reason"] is None  # taken back: no reason left behind


def test_only_a_discarded_job_has_a_reason(db):
    assert db.update("workable:1", reason="tipo")["discard_reason"] is None
    with pytest.raises(ValueError):
        db.update("workable:1", status="descartada", reason="porque sim")


def test_a_reposted_job_keeps_the_reason(db):
    db.update("workable:1", status="descartada", reason="empresa")
    db.mark_gone("workable", set())
    db.upsert(job("2"), 50, [], {}, NOW)
    db.carry_over("workable", {"workable:2"})
    assert db.get("workable:2")["discard_reason"] == "empresa" and db.get("workable:1")["discard_reason"] is None


def test_an_older_database_gets_the_column(tmp_path):
    path = tmp_path / "old.db"
    Database(path).upsert(job("1"), 50, [], {}, NOW)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE jobs DROP COLUMN discard_reason")
    conn.commit()
    conn.close()
    assert Database(path).update("workable:1", status="descartada", reason="local")["discard_reason"] == "local"


def test_the_ai_reads_the_reason_and_never_loses_it_to_a_long_title(db):
    db.upsert(job("2", title="Developer"), 50, [], {}, "2027-01-02T10:00:00+00:00")
    db.upsert(job("3", title="Consultant " * 20), 50, [], {}, NOW)
    db.update("workable:2", status="descartada")
    db.update("workable:3", status="descartada", reason="anos")
    disliked = db.decision_examples()["disliked"]
    assert disliked[0].startswith("[asks for too many years of experience] Consultant")  # the ones that say why go first
    assert disliked[1] == "Developer (Gamma)"
    assert "- [asks for too many years of experience] Consultant" in scoring.decisions_text({"disliked": disliked})


def test_the_reason_reaches_every_copy_of_the_job(client):
    db = client.app.state.db
    db.upsert(job("1", source="itjobs"), 50, [], {}, NOW)
    db.upsert(job("1", source="workable"), 50, [], {}, NOW)
    assert client.patch("/api/jobs/itjobs:1", json={"status": "descartada", "reason": "salario"}).json()["discard_reason"] == "salario"
    assert db.get("workable:1")["discard_reason"] == "salario"
    assert client.patch("/api/jobs/itjobs:1", json={"reason": "porque sim"}).status_code == 400


def test_the_limit_of_years_from_a_discarded_job(client, config):
    ask = lambda word: client.post("/api/filters", json={"action": "add", "field": "max_years", "word": word})  # noqa: E731
    assert ask("2").json() == {"field": "max_years", "values": [2], "before": 0, "changed": True}
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["search"]["max_years"] == 2
    assert ask("2").json()["changed"] is False
    assert ask("4").json() == {"field": "max_years", "values": [2], "before": 2, "changed": False}  # it only gets tighter
    assert ask("0").status_code == 400 and ask("16").status_code == 400 and ask("dois").status_code == 400
    undo = client.post("/api/filters", json={"action": "remove", "field": "max_years", "word": "0"}).json()
    assert undo == {"field": "max_years", "values": [0], "before": 2, "changed": True}


# --- the filter a reason suggests (discardTip in app.js, run by Node) ---

def tip(reason, job, *others):
    if not shutil.which("node"):
        pytest.skip("needs Node")
    page = """const app = { component: () => app, mount() {} };
        globalThis.window = globalThis;
        globalThis.Vue = { createApp: () => app };
        globalThis.document = { documentElement: { dataset: {} } };\n"""
    jobs = [{"uid": str(i), "status": "nova", "active": True, "company": "Gamma", "location": "Braga, Portugal",
             "flags": {}, **j} for i, j in enumerate([job, *others])]
    ask = f"(() => {{ const jobs = {json.dumps(jobs)}; return discardTip(jobs[0], {json.dumps(reason)}, jobs); }})()"
    done = subprocess.run(["node", "-"], input=f"{page}{APP_JS}\nprocess.stdout.write(JSON.stringify({ask}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def asks(years, **more):
    return {"title": "Developer", "flags": {"years_required": years}, **more}


def test_too_many_years_suggests_a_limit_just_below():
    got = tip("anos", asks(5), asks(5), asks(7), asks(4), asks(8, status="candidatei"), asks(9, active=False))
    assert got == {"field": "max_years", "years": 5, "words": [{"word": "4", "others": 2}]}
    assert tip("anos", asks(1)) is None  # a limit of 0 would mean no limit
    assert tip("anos", {"title": "Developer"}) is None  # the ad doesn't say


def test_the_kind_of_work_suggests_words_of_the_title_you_never_wanted():
    job = {"title": "Junior SAP FI/CO Developer (m/f) - Braga"}
    got = tip("tipo", job, {"title": "Backend Developer", "status": "candidatei"}, {"title": "Consultor SAP"}, {"title": "SAPO Editor"})
    assert got == {"field": "exclude_title_keywords",
                   "words": [{"word": "sap", "others": 1}, {"word": "fi", "others": 0}, {"word": "co", "others": 0}]}
    assert tip("tipo", {"title": "Developer"}, {"title": "Web Developer", "status": "guardada"}) is None


def test_a_company_suggests_hiding_it_and_the_rest_only_teach_the_ai():
    job = {"title": "Developer"}
    assert tip("empresa", job, {"title": "QA"}, {"title": "QA", "company": "Delta"}) == {
        "field": "exclude_companies", "words": [{"word": "Gamma", "others": 1}]}
    assert tip("salario", job) is None and tip("local", job) is None
    assert set(DISCARD_REASONS) == {"anos", "tipo", "empresa", "salario", "local"}


def test_the_page_offers_every_reason_the_database_takes():
    block = APP_JS[APP_JS.index("const REASONS = "):]
    assert all(f'"{key}"' in block[:block.index("];")] for key in DISCARD_REASONS)
