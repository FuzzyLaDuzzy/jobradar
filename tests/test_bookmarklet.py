"""📌 "Save to JobRadar": the bookmark that sends a job from LinkedIn, Indeed or any site to + Add job. What it does
in a browser was checked on sample pages; these keep the rules it relies on from slipping."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "jobradar" / "static" / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "jobradar" / "static" / "index.html").read_text(encoding="utf-8")
BOOKMARK = APP_JS[APP_JS.index("function saveToJobRadar("):APP_JS.index("\n}\n", APP_JS.index("function saveToJobRadar("))]


def test_the_bookmark_reads_the_page_without_running_it():
    # the posting's HTML is read by a DOMParser document, which runs nothing and loads nothing (no innerHTML)
    assert "DOMParser" in BOOKMARK and "innerHTML" not in BOOKMARK
    # schema.org JobPosting first, then the page, and what you selected wins as the description
    assert "JobPosting" in BOOKMARK and "getSelection" in BOOKMARK


def test_the_job_travels_in_the_fragment_never_sent_to_a_server():
    assert re.search(r'origin \+ "/#add=" \+ encodeURIComponent\(packed\)', BOOKMARK)
    assert "fetch(" not in BOOKMARK and "XMLHttpRequest" not in BOOKMARK  # it only opens JobRadar


def test_a_job_from_another_site_only_fills_the_form():
    receive = APP_JS[APP_JS.index("    addFromHash() {"):APP_JS.index("\n    },", APP_JS.index("    addFromHash() {"))]
    assert "this.addOpen = true" in receive and "/api/jobs" not in receive  # saved only with Add
    assert "^https?:" in receive  # a javascript: or data: link never gets into the form
    assert "history.replaceState" in receive  # a reload doesn't open it again
    assert 'addEventListener("hashchange"' in APP_JS  # also into a JobRadar already open


def test_the_page_offers_the_bookmark_to_drag():
    assert ':href="bookmarklet"' in INDEX and 'class="bookmarklet-help"' in INDEX and "newJob.from" in INDEX
