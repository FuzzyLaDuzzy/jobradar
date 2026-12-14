import httpx

from jobradar.db import Database
from jobradar import discover
from jobradar.discover import run, slugs
from jobradar.models import Job


def test_slugs_drop_legal_suffixes():
    assert slugs("Balanças Marques, S.A.") == ["balancasmarques", "balancas-marques"]
    assert slugs("Uphold") == ["uphold"]


def test_discover_finds_boards_of_companies_in_the_area(tmp_path, make_client):
    db = Database(tmp_path / "t.db")
    for i, (company, location) in enumerate([("Uphold", "Braga"), ("Lisbon Co", "Lisboa"), ("Bosch Group", "Braga")]):
        db.upsert(Job(source="itjobs", external_id=str(i), company=company, title="Developer",
                      location=location, url="u"), 10, [], {}, "2026-11-01")
    cfg = {"search": {"locations": ["braga"]}, "sources": {"smartrecruiters": [{"company": "BoschGroup"}]}}
    hosts = []

    def handler(request):
        hosts.append(str(request.url))
        if str(request.url) == "https://uphold.bamboohr.com/careers/list":
            return httpx.Response(200, json={"result": [{"id": "882", "location": {"city": "Braga"}}]})
        if str(request.url) == "https://f3m.jobs.personio.de/xml":  # Personio answers XML
            return httpx.Response(200, text="<workzag-jobs><position><office>Braga</office></position></workzag-jobs>")
        return httpx.Response(404)

    lines = []
    found = run(cfg, db, make_client(handler), extra=["F3M"], pause=0, out=lines.append)
    assert found == [("F3M", "personio", "f3m", 1, "braga"), ("Uphold", "bamboohr", "uphold", 1, "braga")]
    assert "bamboohr:\n    - name: Uphold\n      site: uphold" in "\n".join(lines)
    # outside the area, or already a source: not probed
    assert not any("lisbon" in h or "bosch" in h for h in hosts)
    assert any("f3m" in h for h in hosts)  # names given on the command line are probed too


def test_factorial_companies_can_be_found_and_followed():
    from jobradar import discover
    url, count, headers = discover.PROBES["factorial"]
    assert url.format(slug="peekhealth") == "https://peekhealth.factorialhr.pt/" and headers == {"Accept": "text/html"}
    page = ("<li class='job-offer-item w-full' data-job-postings-url='https://x.factorialhr.pt/job_posting/dev-1'>"
            "<span class='md:w-3/6'> <div >Dev </div></span></li>")
    assert count(type("R", (), {"text": page})()) == 1
    assert discover.entry("factorial", "Peek Health", "peekhealth") == {"company": "peekhealth", "name": "Peek Health"}



def test_discover_finds_a_factorial_site_asking_for_html():
    # Factorial answers a request for JSON with a 404: discover must ask for the page
    import httpx
    from jobradar import discover
    page = ("<li class='job-offer-item' data-job-postings-url='https://peekhealth.factorialhr.pt/job_posting/backend-developer-1'>"
            "<span class='md:w-3/6'> <div >Backend Developer </div></span></li>"
            "<li class='job-offer-item' data-job-postings-url='https://peekhealth.factorialhr.pt/job_posting/candidatura-espontanea-2'>"
            "<span class='md:w-3/6'> <div >Candidatura espontânea </div></span></li>")

    def handler(request):
        if request.url.host == "peekhealth.factorialhr.pt" and "text/html" in request.headers.get("accept", ""):
            return httpx.Response(200, text=page)
        return httpx.Response(404, json={})

    with httpx.Client(transport=httpx.MockTransport(handler), headers={"Accept": "application/json"}) as c:
        found = discover.probe(c, "Peek Health", pause=0)
    assert [(kind, slug, jobs) for _, kind, slug, jobs, _ in found] == [("factorial", "peekhealth", 1)]  # not the open application


def test_following_a_smartrecruiters_company_does_not_pin_portugal():
    assert discover.entry("smartrecruiters", "Bosch", "BoschGroup") == {"company": "BoschGroup"}


def test_company_suffixes_of_other_countries_are_left_out():
    for name in ("Acme GmbH", "Acme SL", "Acme SAS", "Acme BV", "Acme Srl", "Acme Oy"):
        assert discover.slugs(name) == ["acme"], name
