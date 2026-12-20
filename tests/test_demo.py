"""The live demo (demo/): the interface with demo.js answering its requests in the browser. What it does in a
browser was checked in headless Edge; these keep the build working and the demo in step with the interface."""

import importlib.util
import re
from pathlib import Path

import pytest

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
