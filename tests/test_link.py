"""+ Add job from a link: the schema.org JobPosting careers sites embed, else the page's title."""

import json
import socket

import httpx
import pytest

from jobradar import link

REAL_RESOLVE = link._resolve  # before the fixture below replaces it

POSTING = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Junior Backend Developer",
           "datePosted": "2026-10-28T09:00:00Z", "description": "&lt;p&gt;Python and SQL.&lt;/p&gt;",
           "hiringOrganization": {"@type": "Organization", "name": "Acme"},
           "jobLocation": [{"@type": "Place", "address": {"addressLocality": "Braga", "addressCountry": "PT"}}]}


@pytest.fixture(autouse=True)
def public_names(monkeypatch):
    """The made-up hosts below don't exist: every name gets a public address, unless a test says otherwise."""
    monkeypatch.setattr(link, "_resolve", lambda host: "93.184.215.14")


def page(*blocks, head=""):
    scripts = "".join(f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks)
    return f"<html><head>{head}{scripts}</head><body>…</body></html>"


def client(text, status=200):
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status, text=text)))


def test_reads_the_job_posting():
    job = link.read("https://careers.acme.pt/jobs/42", client(page({"@type": "Organization"}, POSTING)))
    assert job == {"title": "Junior Backend Developer", "company": "Acme", "location": "Braga, PT",
                   "posted_at": "2026-10-28", "description": "Python and SQL.", "url": "https://careers.acme.pt/jobs/42"}


def test_posting_inside_a_graph():
    data = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, POSTING | {"jobLocationType": "TELECOMMUTE"}]}
    assert link.read("https://x.pt/1", client(page(data)))["location"] == "Braga, PT, Remote"


def test_asks_for_a_web_page_not_json():
    # the app's client asks the APIs for JSON; a careers site then answers 406 or 404 (ITSector, Bizneo, 19/11/2026)
    def handler(request):
        if "text/html" not in request.headers.get("accept", ""):
            return httpx.Response(406)
        return httpx.Response(200, text=page(POSTING))
    with httpx.Client(transport=httpx.MockTransport(handler), headers={"Accept": "application/json"}) as c:
        assert link.read("https://x.pt/9", c)["title"] == "Junior Backend Developer"


def test_page_without_a_posting_uses_its_title():
    head = '<meta property="og:title" content="Data Engineer · Acme"><meta name="description" content="Join us in Braga">'
    job = link.read("https://x.pt/2", client(page(head=head)))
    assert (job["title"], job["description"], job["company"]) == ("Data Engineer · Acme", "Join us in Braga", "")


@pytest.mark.parametrize("url", ["https://www.linkedin.com/jobs/view/1", "https://pt.indeed.com/viewjob?jk=1"])
def test_sites_that_forbid_it_are_not_opened(url):
    seen = []
    with pytest.raises(link.LinkError, match="à mão"):
        link.read(url, httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200))))
    assert seen == []


def test_errors():
    with pytest.raises(link.LinkError, match="abrir"):
        link.read("https://x.pt/404", client("", status=404))
    with pytest.raises(link.LinkError, match="Não encontrei"):
        link.read("https://x.pt/empty", client("<html><body>nada</body></html>"))


def test_local_and_private_addresses_are_not_opened(monkeypatch):
    monkeypatch.undo()  # the real check: these are IPs, nothing to look up
    seen = []
    any_page = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200, text="x")))
    for url in ("http://127.0.0.1:8000/api/keys", "http://192.168.1.1/", "http://169.254.169.254/latest/meta-data/"):
        with pytest.raises(link.LinkError, match="local ou privado"):
            link.read(url, any_page)
    assert seen == []


def test_an_address_that_isnt_one_is_refused_cleanly():
    for url in ("https://example.com:99999/", "http://[x/"):
        with pytest.raises(link.LinkError):
            link._address(url)


def test_a_name_that_doesnt_resolve_is_not_called_local(monkeypatch):
    # offline, or a typo: not "a local or private address"
    monkeypatch.setattr(link, "_resolve", REAL_RESOLVE)
    def no_dns(*args, **kwargs):
        raise socket.gaierror("no such name")
    monkeypatch.setattr(link.socket, "getaddrinfo", no_dns)
    with pytest.raises(link.LinkError, match="encontrar"):
        link._address("https://nao-existe.example/")


def test_every_redirect_hop_is_checked(monkeypatch):
    monkeypatch.setattr(link, "_resolve", lambda host: None if host == "intranet.local" else "93.184.215.14")
    hops = []

    def handler(request):
        hops.append(request.headers["host"])
        return httpx.Response(302, headers={"location": "http://intranet.local/admin"})

    with pytest.raises(link.LinkError, match="local ou privado"):
        link.read("https://short.link/abc", httpx.Client(transport=httpx.MockTransport(handler)))
    assert hops == ["short.link"]  # the private address is never asked for


def test_a_redirect_to_a_public_page_is_followed():
    def handler(request):
        if request.url.path == "/abc":
            return httpx.Response(301, headers={"location": "https://careers.acme.pt/jobs/42"})
        return httpx.Response(200, text=page(POSTING))

    job = link.read("https://short.link/abc", httpx.Client(transport=httpx.MockTransport(handler)))
    assert (job["title"], job["url"]) == ("Junior Backend Developer", "https://careers.acme.pt/jobs/42")


def test_a_page_too_big_stops_being_read(monkeypatch):
    monkeypatch.setattr(link, "MAX_BYTES", 1000)
    with pytest.raises(link.LinkError, match="grande demais"):  # said up front
        link.read("https://x.pt/big", httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, headers={"content-length": "5000"}, content=b"x" * 10))))
    with pytest.raises(link.LinkError, match="grande demais"):  # or only found out while reading
        link.read("https://x.pt/big", httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, content=iter([b"x" * 600, b"x" * 600])))))


def test_the_request_goes_to_the_address_that_was_checked():
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers["host"], request.extensions.get("sni_hostname")))
        return httpx.Response(200, text=page(POSTING))

    job = link.read("https://careers.acme.pt:8443/jobs/42", httpx.Client(transport=httpx.MockTransport(handler)))
    # no second lookup in between (DNS rebinding): the IP, with the site's name for the server and the certificate
    assert seen == [("93.184.215.14", "careers.acme.pt:8443", "careers.acme.pt")]
    assert job["url"] == "https://careers.acme.pt:8443/jobs/42"


def test_a_browser_check_is_a_clear_error_not_a_crash():
    # the sources' client turns a bot-check page into a BrowserCheck naming "this source" and the address it
    # connected to (an IP here): for a link or a watched page, a plain message instead (it was a 500 on + Add job)
    from jobradar.sources.base import make_client

    def handler(request):
        return httpx.Response(403, headers={"cf-mitigated": "challenge"}, text="Just a moment...")

    with make_client(transport=httpx.MockTransport(handler)) as c, pytest.raises(link.LinkError) as err:
        link.read("https://x.pt/jobs/1", c)
    assert "verificação de browser" in str(err.value) and "93.184" not in str(err.value) and "fonte" not in str(err.value)


def test_an_address_with_a_user_and_password_is_refused():
    with pytest.raises(link.LinkError):
        link._address("https://ana:segredo@x.pt/careers")
