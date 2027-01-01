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
    assert ask("0").json() == {"field": "max_years", "values": [0], "before": 2, "changed": True}  # its Undo
    assert ask("16").status_code == 400 and ask("dois").status_code == 400
    assert client.post("/api/filters", json={"action": "remove", "field": "max_years", "word": "2"}).status_code == 400
