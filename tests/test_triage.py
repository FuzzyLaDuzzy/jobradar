"""⚡ The triage of the saved jobs: the open ones one at a time, the closed ones out of the list together."""

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from jobradar.db import Database
from jobradar.models import Job

STATIC = Path(__file__).resolve().parent.parent / "jobradar" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")
NOW = "2026-12-15T10:00:00+00:00"

JOBS = [{"uid": "low", "status": "guardada", "active": True, "score": 30, "company": "Acme"},
        {"uid": "best", "status": "guardada", "active": True, "score": 60, "company": "Acme"},
        {"uid": "gone", "status": "guardada", "active": False, "score": 90, "company": "Acme"},
        {"uid": "gone2", "status": "guardada", "active": False, "score": 10, "company": "Acme"},
        {"uid": "new", "status": "nova", "active": True, "score": 50, "company": "Acme"},
        {"uid": "sent", "status": "candidatei", "active": False, "score": 50, "company": "Acme"}]


def page(steps, fails=()):
    """Runs `steps` on the page's own methods (app.js, in Node), with a server that answers every change.
    `vm.calls`: the changes sent; `vm.cheers`: the statuses that got a burst of colour."""
    if not shutil.which("node"):
        pytest.skip("needs Node")
    before = """let options; const app = { component: () => app, mount() {} };
        globalThis.window = globalThis;
        globalThis.Vue = { createApp: (o) => ((options = options || o), app) };
        globalThis.document = { documentElement: { dataset: {} } };\n"""
    after = """
        { const vm = { ...options.methods, jobs: JOBS, showInactive: false, showWeak: false, showOld: false, tab: "guardada",
          triage: {}, calls: [], cheers: [], toast: "", toastAction: null, $refs: {}, $nextTick() {},
          t: (s, v = {}) => s.replace(/\\{(\\w+)\\}/g, (_, k) => v[k]),
          cheer(job, status) { this.cheers.push(status); }, flashCard() {},
          showToast(message, undo = null) { this.toast = message; this.toastAction = undo; },
          async api(url, { body }) {
            const uid = url.split("/").pop();
            if (FAILS.includes(uid)) throw new Error("no");
            this.calls.push([uid, JSON.parse(body).status]);
            return {};
          } };
        for (const [name, get] of Object.entries(options.computed)) Object.defineProperty(vm, name, { get });
        const status = (uid) => vm.jobs.find((j) => j.uid === uid).status;
        const tick = () => new Promise((r) => setTimeout(r, 0));
        (async () => {
          const out = await (async () => { STEPS })();
          process.stdout.write(JSON.stringify(out), () => process.exit(0));
        })().catch((e) => { console.error(e); process.exit(1); }); }"""
    after = after.replace("JOBS", json.dumps(JOBS)).replace("FAILS", json.dumps(list(fails))).replace("STEPS", steps)
    done = subprocess.run(["node", "-"], input=before + APP_JS + after, capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_open_ones_are_triaged_best_first_and_the_closed_ones_stay_apart():
    got = page("return [vm.savedOpen, vm.savedClosed, vm.triageJobs].map((l) => l.map((j) => j.uid));")
    assert got == [["best", "low"], ["gone", "gone2"], ["new"]]


def test_keeping_a_saved_job_changes_nothing():
    # setStatus with the status a job already has takes it back to New
    got = page("""vm.openTriage(vm.savedOpen); vm.decide("guardada"); await tick();
        return { calls: vm.calls, status: status("best"), next: vm.triageJob.uid, tally: vm.triageTally };""")
    assert got["calls"] == [] and got["status"] == "guardada" and got["next"] == "low"
    assert got["tally"]["saved"] == 1


@pytest.mark.parametrize("choice", ["descartada", "candidatei"])
def test_undo_puts_a_saved_job_back_in_saved(choice):
    got = page(f"""vm.openTriage(vm.savedOpen); vm.decide("{choice}"); await tick();
        const then = status("best"); vm.undoTriage(); await tick();
        return {{ then, now: status("best"), calls: vm.calls, job: vm.triageJob.uid }};""")
    assert got == {"then": choice, "now": "guardada", "calls": [["best", choice], ["best", "guardada"]], "job": "best"}


def test_undo_after_keeping_or_skipping_only_goes_back():
    got = page("""vm.openTriage(vm.savedOpen); vm.decide("guardada"); vm.decide(null); vm.undoTriage(); vm.undoTriage();
        await tick(); return { calls: vm.calls, job: vm.triageJob.uid };""")
    assert got == {"calls": [], "job": "best"}


def test_undo_still_puts_a_new_job_back_in_new():
    got = page("""vm.openTriage(vm.triageJobs); vm.decide("guardada"); await tick(); vm.undoTriage(); await tick();
        return [status("new"), vm.calls];""")
    assert got == ["nova", [["new", "guardada"], ["new", "nova"]]]


def test_the_closed_ones_leave_saved_together_and_can_come_back():
    got = page("""await vm.clearClosed(); const left = vm.jobs.map((j) => j.status), toast = vm.toast;
        await vm.toastAction(); return { left, toast, back: vm.jobs.map((j) => j.status), cheers: vm.cheers };""")
    assert got["left"] == ["guardada", "guardada", "nova", "nova", "nova", "candidatei"]
    assert got["toast"].startswith("2 vagas saíram das Guardadas")
    assert got["back"] == [j["status"] for j in JOBS]
    assert "guardada" not in got["cheers"]  # putting them back isn't news


def test_a_closed_one_the_server_refused_stays_and_the_message_says_so():
    got = page("""await vm.clearClosed(); return [status("gone"), status("gone2"), vm.toast];""", fails=["gone"])
    assert got[:2] == ["guardada", "nova"] and "Não foi possível guardar" in got[2]


def test_a_closed_job_that_comes_back_is_new_and_the_ai_never_learns_you_disliked_it(tmp_path):
    # why the closed ones go back to New instead of Discarded: a reposted job keeps the old one's status, and the
    # last discarded jobs are the AI's examples of what you don't want
    def job(id_):
        return Job(source="workable", external_id=id_, company="Uphold", title="Software Developer", location="Braga",
                   url=f"https://jobs.workable.com/view/{id_}")
    db = Database(tmp_path / "test.db")
    db.upsert(job("1"), 50, [], {}, NOW)
    db.update("workable:1", status="guardada")
    db.mark_gone("workable", set())
    db.update("workable:1", status="nova")
    assert db.decision_examples()["disliked"] == []
    db.upsert(job("2"), 50, [], {}, NOW)
    assert db.carry_over("workable", {"workable:2"}) == 0
    assert db.get("workable:2")["status"] == "nova"


def test_jobs_read_at_the_same_time_each_get_their_own_answer(tmp_path):
    # taking the closed ones out sends every change at once. On one connection, two threads running the same SELECT
    # shared its prepared statement: one answer in five was another job, or "no such job"
    db = Database(tmp_path / "test.db")
    uids = [f"workable:{n}" for n in range(20)]
    for uid in uids:
        db.upsert(Job(source="workable", external_id=uid.split(":")[1], company="Uphold", title=f"Developer {uid}",
                      location="Braga", url="https://jobs.workable.com"), 50, [], {}, NOW)
    asked = uids * 100
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(db.get, asked))
    assert [job and job["uid"] for job in got] == asked


def test_the_page_offers_both_in_saved():
    assert '@click="openTriage(savedOpen)"' in INDEX and '@click="openTriage(triageJobs)"' in INDEX
    assert '@click="clearClosed"' in INDEX
    assert '@click="openTriage"' not in INDEX  # it would hand the click event over as the list of jobs
