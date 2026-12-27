"""📈 The statistics of your applications: how far they got, how long an answer takes, who answers."""

import json
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from jobradar.db import Database
from jobradar.models import Job

ROOT = Path(__file__).resolve().parent.parent
APP_JS = (ROOT / "jobradar" / "static" / "app.js").read_text(encoding="utf-8")
NOW = "2026-12-15T10:00:00+00:00"
UID = "workable:1"


def job(id_):
    return Job(source="workable", external_id=id_, company="Uphold", title="Software Developer", location="Braga",
               url=f"https://jobs.workable.com/view/{id_}")


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.db")
    db.upsert(job("1"), 50, [], {}, NOW)
    return db


# --- an interview isn't forgotten ---

def test_a_rejection_keeps_the_date_of_the_interview(db):
    assert db.update(UID, status="candidatei")["interviewed_at"] is None
    first = db.update(UID, status="entrevista")["interviewed_at"]
    assert first
    assert db.update(UID, status="oferta")["interviewed_at"] == first
    assert db.update(UID, status="rejeitada")["interviewed_at"] == first
    assert db.update(UID, notes="they called")["interviewed_at"] == first


def test_an_offer_counts_as_an_interview(db):
    assert db.update(UID, status="oferta")["interviewed_at"]


@pytest.mark.parametrize("status", ["candidatei", "guardada", "nova"])
def test_an_interview_marked_by_mistake_can_be_undone(db, status):
    db.update(UID, status="entrevista")
    assert db.update(UID, status=status)["interviewed_at"] is None


def test_a_reposted_job_keeps_the_interview(db):
    first = db.update(UID, status="entrevista")["interviewed_at"]
    db.mark_gone("workable", set())
    db.upsert(job("2"), 50, [], {}, NOW)
    db.carry_over("workable", {"workable:2"})
    assert db.get("workable:2")["interviewed_at"] == first and db.get(UID)["interviewed_at"] is None


def test_interviews_marked_before_the_date_existed_count_too(tmp_path):
    path = tmp_path / "old.db"
    old = Database(path)
    for id_, status in (("1", "entrevista"), ("2", "oferta"), ("3", "rejeitada")):
        old.upsert(job(id_), 50, [], {}, NOW)
        old.update(f"workable:{id_}", status=status)
    old.conn.execute("ALTER TABLE jobs DROP COLUMN interviewed_at")
    old.conn.commit()
    old.conn.close()
    again = Database(path)
    first = again.get("workable:1")["interviewed_at"]
    assert first and again.get("workable:2")["interviewed_at"] and again.get("workable:3")["interviewed_at"] is None
    again.conn.close()
    assert Database(path).get("workable:1")["interviewed_at"] == first  # only the first time


# --- the numbers (applicationStats in app.js, run by Node) ---

def stats(jobs, conversations=(), now="2026-12-27T12:00:00Z"):
    if not shutil.which("node"):
        pytest.skip("needs Node")
    page = """const app = { component: () => app, mount() {} };
        globalThis.window = globalThis;
        globalThis.Vue = { createApp: () => app };
        globalThis.document = { documentElement: { dataset: {} } };\n"""
    ask = f"applicationStats({json.dumps(jobs)}, {json.dumps(list(conversations))}, Date.parse({json.dumps(now)}))"
    done = subprocess.run(["node", "-"], input=f"{page}{APP_JS}\nprocess.stdout.write(JSON.stringify({ask}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def sent(uid, status="candidatei", applied_at="2026-12-20T12:00:00+00:00", source="itjobs", **more):
    return {"uid": uid, "status": status, "applied_at": applied_at, "source": source, **more}


def talk(uid, *mails, outcome="recebida"):
    return {"job": {"uid": uid}, "outcome": outcome,
            "mails": [{"direction": "out" if kind == "eu" else "in", "kind": "" if kind == "eu" else kind, "sent_at": f"{day}T12:00:00+00:00"}
                      for kind, day in mails]}


def test_only_applications_count():
    got = stats([sent("a"), sent("b", "guardada", None), sent("c", "nova", None), sent("d", "descartada")])
    assert got["sent"] == 1


def test_nothing_sent():
    got = stats([])
    assert (got["sent"], got["replied"], got["days"], got["weeks"], got["sources"]) == (0, 0, None, [], [])


def test_an_interview_counts_after_the_rejection():
    got = stats([sent("a", "rejeitada"), sent("b", "rejeitada", interviewed_at="2026-12-22T12:00:00+00:00"),
                 sent("c", "entrevista"), sent("d", "oferta"), sent("e", "rejeitada")],
                [talk("a", ("recebida", "2026-12-20"), ("entrevista", "2026-12-21"), ("rejeicao", "2026-12-23"), outcome="rejeicao")])
    assert (got["sent"], got["replied"], got["interviews"], got["offers"], got["rejected"]) == (5, 5, 4, 1, 3)


def test_we_got_it_is_not_an_answer():
    got = stats([sent("a"), sent("b"), sent("c")],
                [talk("a", ("recebida", "2026-12-20"), ("vista", "2026-12-21"), ("outra", "2026-12-21"), ("eu", "2026-12-22")),
                 talk("b", ("recebida", "2026-12-20"), ("pedido", "2026-12-21"), outcome="pedido")])
    assert got["replied"] == 1


def test_where_they_stand_now_adds_up():
    got = stats([sent("waiting"), sent("silent", applied_at="2026-11-01T12:00:00+00:00"),
                 sent("revived", applied_at="2026-11-01T12:00:00+00:00"), sent("asked"), sent("interview", "entrevista"),
                 sent("no", "rejeitada"), sent("undated", applied_at=None)],
                [talk("revived", ("recebida", "2026-12-20")), talk("asked", ("pedido", "2026-12-21"), outcome="pedido")])
    now = {k: got[k] for k in ("rejected", "waiting", "silent", "yours", "undated")}
    assert now == {"rejected": 1, "waiting": 2, "silent": 1, "yours": 2, "undated": 1}
    assert sum(now.values()) == got["sent"]


def test_the_time_to_an_answer_starts_at_the_first_sign_of_the_application():
    # b was marked in the app after the company had already answered: its first email says when it was sent
    got = stats([sent("a", "rejeitada", "2026-12-01T12:00:00+00:00"), sent("b", "rejeitada", "2026-12-20T12:00:00+00:00"),
                 sent("c", "rejeitada", "2026-12-01T12:00:00+00:00")],
                [talk("a", ("rejeicao", "2026-12-04")), talk("b", ("recebida", "2026-12-01"), ("rejeicao", "2026-12-06")),
                 talk("c", ("rejeicao", "2026-12-21"))])
    assert got["days"] == 5


def test_an_answer_with_no_known_start_has_no_time():
    got = stats([sent("a", "rejeitada", None)], [talk("a", ("rejeicao", "2026-12-04"))])
    assert got["days"] is None and got["replied"] == 1


def test_sent_by_week_with_the_empty_weeks():
    got = stats([sent("a", applied_at="2026-12-07T12:00:00+00:00"), sent("b", applied_at="2026-12-13T12:00:00+00:00"),
                 sent("c", applied_at="2026-12-23T12:00:00+00:00")])  # Monday, that Sunday, and this week
    assert [w["sent"] for w in got["weeks"]] == [2, 0, 1]


def test_only_the_last_weeks_show():
    got = stats([sent("a", applied_at="2025-01-07T12:00:00+00:00"), sent("b", applied_at="2026-12-23T12:00:00+00:00")])
    assert len(got["weeks"]) == 16 and got["weeks"][-1]["sent"] == 1


def test_who_answers():
    jobs = [sent(f"i{n}") for n in range(3)] + [sent(f"b{n}", "rejeitada", source="smartrecruiters:BoschGroup") for n in range(2)]
    jobs += [sent("s", source="sapo"), sent("k", "rejeitada", source="bamboohr:uphold"), sent("e", "rejeitada", source="email")]
    got = stats(jobs)
    assert got["sources"] == [{"source": "itjobs", "sent": 3, "replied": 0},
                              {"source": "smartrecruiters:BoschGroup", "sent": 2, "replied": 2},
                              {"source": "", "sent": 2, "replied": 1}]  # the sites with one application each
    assert got["byEmail"] == 1


def test_the_page_opens_the_statistics():
    page = (ROOT / "jobradar" / "static" / "index.html").read_text(encoding="utf-8")
    assert '@click="statsOpen = true"' in page and 'v-if="statsOpen"' in page
    assert "this.statsOpen" in APP_JS[APP_JS.index("anyModal() {"):][:300]  # the rest of the page waits behind it


def test_a_rejection_you_have_not_accepted_yet_counts_like_in_the_replies():
    got = stats([sent("a")], [talk("a", ("recebida", "2026-12-20"), ("rejeicao", "2026-12-22"), outcome="rejeicao")])
    assert (got["rejected"], got["yours"], got["replied"]) == (1, 0, 1)
