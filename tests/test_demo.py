"""The live demo (demo/): the interface with demo.js answering its requests in the browser. What it does in a
browser was checked in headless Edge; these keep the build working and the demo in step with the interface."""

import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from jobradar import profile

ROOT = Path(__file__).resolve().parents[1]
DEMO_JS = (ROOT / "demo" / "demo.js").read_text(encoding="utf-8")
APP_JS = (ROOT / "jobradar" / "static" / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "jobradar" / "static" / "index.html").read_text(encoding="utf-8")

spec = importlib.util.spec_from_file_location("demo_build", ROOT / "demo" / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_the_build_is_a_folder_of_plain_files(tmp_path):
    out = tmp_path / "jobradar-demo"
    build.build(out)
    page = (out / "index.html").read_text(encoding="utf-8")
    assert '"/static/' not in page and "manifest.json" not in page  # works from any folder; not installable
    # the demo answers before the app asks
    assert page.index("demo/fixtures.js") < page.index("demo/demo.js") < page.index("static/app.js")
    assert 'class="demo-bar"' in page and 'name="robots" content="noindex"' in page
    # a link to it on LinkedIn or in a chat shows a card: the image's address must be absolute
    assert 'property="og:image" content="https://' in page and 'property="og:description"' in page
    for name in ("static/app.js", "static/style.css", "static/vue.global.prod.js", "demo/demo.js", "demo/fixtures.js"):
        assert (out / name).is_file()
    build.build(out)  # again over its own folder


def test_the_build_never_empties_a_folder_it_did_not_make(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(SystemExit):
        build.build(tmp_path)
    assert (tmp_path / "keep.txt").read_text() == "mine"


def test_the_demo_answers_every_route_the_interface_calls():
    called = set(re.findall(r'"(/api/[a-z/.-]+?)/?["?]', APP_JS + INDEX)) | set(re.findall(r"`(/api/[a-z/.-]+?)[`?$]", APP_JS))
    called = {path for path in called if path != "/api/jobs/"}  # /api/jobs/${uid}...: below
    assert len(called) > 20
    missing = [path for path in sorted(called) if path not in DEMO_JS and not path.startswith("/api/bliss/voice")]
    assert not missing, f"the demo doesn't answer {missing}: add them to demo/demo.js"
    # a job's own routes: /api/jobs/<uid>/<kind>
    kinds = set(re.findall(r"/api/jobs/\$\{encodeURIComponent\([^)]*\)\}/([a-z/]+)", APP_JS))
    kinds |= {"message", "letter", "followup", "interview", "cv"}  # through ${kind}
    answered = re.search(r"\(message\|letter\|followup\|interview\|cv\|practice\|practice\\/answer\)", DEMO_JS)
    assert answered and kinds <= {"message", "letter", "followup", "interview", "cv", "practice", "practice/answer"}


def test_nothing_leaves_the_page():
    # every /api/ request is answered here; the only fetch that goes out is for anything else (none, today)
    assert "realFetch(input, init)" in DEMO_JS and DEMO_JS.count("realFetch(") == 1
    assert "XMLHttpRequest" not in DEMO_JS and "sendBeacon" not in DEMO_JS


def test_the_demo_has_a_weak_new_job():
    # so the New tab shows the "n jobs with a low score hidden · Show" line (scoring.WEAK)
    fixtures = (ROOT / "demo" / "fixtures.js").read_text(encoding="utf-8")
    scores = re.findall(r'^\s*\["[^"]*", "[^"]*", "[^"]*", "[^"]*", (\d+), "nova"', fixtures, re.M)
    assert any(int(score) < 20 for score in scores)


def ask_demo(script):
    """What the demo answers: demo.js run by Node, with the little it needs from a browser."""
    if not shutil.which("node"):
        pytest.skip("needs Node")
    page = """globalThis.window = globalThis; globalThis.location = { search: "?lang=pt", href: "http://demo/" };
        globalThis.document = { addEventListener() {}, querySelectorAll: () => [], readyState: "complete" };"""
    fixtures = (ROOT / "demo" / "fixtures.js").read_text(encoding="utf-8")
    ask = """const ask = async (method, path, body) =>
        (await fetch(path, { method, body: body && JSON.stringify(body) })).json();"""
    code = f"{page}\n{fixtures}\n{DEMO_JS}\n(async () => {{ {ask} {script} }})();"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_demo_profile_has_every_field_of_the_app():
    # a field the demo doesn't have shows up empty in 👤 Profile, and what you type there is lost
    example = yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))
    shown = ask_demo('console.log(JSON.stringify((await ask("GET", "/api/profile")).profile));')
    assert set(profile.from_config(example)) <= set(shown)


def test_the_demo_cuts_the_jobs_over_the_years_limit():
    got = ask_demo("""
        const look = async () => [(await ask("GET", "/api/jobs")).map((j) => [j.status, j.flags.years_required || 0]), await ask("GET", "/api/cut")];
        const search = async (max_years) => { await ask("PUT", "/api/profile", { max_years }); await ask("POST", "/api/refresh"); return look(); };
        const before = await look();
        const limited = await search(1);
        await ask("PUT", "/api/language", { language: "en" });
        const english = await ask("GET", "/api/cut");
        console.log(JSON.stringify({ before, limited, english, off: await search(0) }));""")
    (jobs, cut), (kept, cut_now), (after, cut_after) = got["before"], got["limited"], got["off"]
    over = [years for status, years in jobs if years > 1 and status in ("nova", "descartada")]
    assert over and len(cut_now) == len(cut) + len(over)
    assert not [years for status, years in kept if years > 1 and status in ("nova", "descartada")]
    assert {c["category"] for c in cut_now} >= {"título sénior", "anos de experiência"}  # in Portuguese too
    assert {c["reason"] for c in got["english"]} >= {"senior title (senior)", "years of experience (2)"}
    assert len(cut_after) == len(cut) and len(after) == len(jobs) + 3  # no limit: they're back (and 3 new ones)


def test_the_demo_writes_a_reply_and_keeps_it():
    got = ask_demo("""
        const out = [];
        for (const c of (await ask("GET", "/api/replies")).conversations) {
          const mail = c.mails.find((m) => m.id === c.answer);
          const { text } = await ask("POST", "/api/replies/write", { job_uid: c.job.uid, text: "" });
          out.push([mail.direction, text, (await ask("POST", "/api/replies/draft", { job_uid: c.job.uid, text })).to]);
        }
        console.log(JSON.stringify(out));""")
    assert {direction for direction, _, _ in got} == {"in", "out"}  # an answer, and a follow-up to your own email
    assert all(text and not text.startswith("Assunto") and "@" in to for _, text, to in got)


def test_the_demo_rewrites_a_reply_in_the_other_language():
    got = ask_demo("""
        const out = [];
        for (const c of (await ask("GET", "/api/replies")).conversations)
          for (const language of ["pt", "en"])
            out.push(await ask("POST", "/api/replies/write", { job_uid: c.job.uid, text: "", language }));
        console.log(JSON.stringify(out));""")
    assert [a["language"] for a in got] == ["pt", "en"] * (len(got) // 2)
    assert all(a["text"].startswith("Olá") == (a["language"] == "pt") for a in got), got


def test_the_demos_follow_up_reminds_them_of_your_answer():
    got = ask_demo("""
        const talk = (await ask("GET", "/api/replies")).conversations.find((c) => c.mails[c.mails.length - 1].direction === "out");
        const path = `/api/jobs/${encodeURIComponent(talk.job.uid)}/followup`;
        console.log(JSON.stringify([await ask("POST", path + "?language=pt"), await ask("POST", path + "?language=en")]));""")
    assert "Respondi ao vosso email" in got[0]["text"] and "I replied to your email" in got[1]["text"], got
    assert not any("Candidatei-me" in a["text"] or "I applied" in a["text"] for a in got)


def test_the_demo_remembers_an_interview_after_the_rejection():
    got = ask_demo("""
        const { uid } = (await ask("GET", "/api/jobs")).find((j) => j.status === "nova");
        const out = [];
        for (const status of ["entrevista", "rejeitada", "candidatei"]) out.push((await ask("PATCH", "/api/jobs/" + encodeURIComponent(uid), { status })).interviewed_at || null);
        console.log(JSON.stringify(out));""")
    assert got[0] and got == [got[0], got[0], None]
