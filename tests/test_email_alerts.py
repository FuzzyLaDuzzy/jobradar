"""Job alerts by email (LinkedIn, Indeed): reading their formats, and Gmail read-only."""

import email
import email.policy
import imaplib
from datetime import date, timedelta
from pathlib import Path

import pytest

from jobradar import config
from jobradar.sources import FETCHERS, SourceSkipped, email_alerts, source_label

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name):
    return email.message_from_bytes((FIXTURES / name).read_bytes(), policy=email.policy.default)


def test_linkedin_alert_gives_each_job():
    jobs = email_alerts.parse_linkedin(load("linkedin_alert.eml"))
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("PHP Backend (Híbrido @ Braga)", "KCS iT", "Braga e Região"),
        ("Senior Frontend Developer", "Decskill", "Braga e Região")]  # not "Seu alerta… foi criado"
    assert jobs[0].external_id == "4479977342" and jobs[0].url == "https://www.linkedin.com/jobs/view/4479977342/"
    assert jobs[0].source == "linkedin_alerts" and jobs[0].posted_at == "2026-11-18"
    assert not any("Ana Exemplo" in (j.description or "") for j in jobs)


def test_linkedin_alert_in_english_by_its_structure():
    msg = load("linkedin_alert.eml")  # the same layout with English words: the structure is what counts
    body = msg.get_body(("plain",))
    english = (body.get_content().replace("Seu alerta de vaga para", "Your job alert for")
               .replace("Visualizar vaga", "View job").replace("Braga e Região", "Braga, Portugal"))
    body.set_content(english)
    assert [j.location for j in email_alerts.parse_linkedin(msg)] == ["Braga, Portugal", "Braga, Portugal"]


@pytest.mark.parametrize("opening", [
    "Olá, Ana.\nAcme Lda está contratando para uma vaga de PHP Backend. Isso é baseado no seu alerta de “PHP”.  ",
    "Seu alerta de vaga para PHP em: Braga foi criado\n4 vagas novas correspondem às suas preferências.\n   ",
    "Hi Ana,\nAcme Lda is hiring for a PHP Backend role. This is based on your “PHP” alert.",
])
def test_what_a_linkedin_alert_opens_with_is_not_a_job(opening):
    # 105 of 114 alerts read on 01/01/2027 open like this: their first job was read as "Olá, Ana."
    msg = load("linkedin_alert.eml")
    body = msg.get_body(("plain",))
    first, rest = body.get_content().split("\n", 1)
    body.set_content(opening + "\n" + rest)
    assert [(j.title, j.company, j.location) for j in email_alerts.parse_linkedin(msg)] == [
        ("PHP Backend (Híbrido @ Braga)", "KCS iT", "Braga e Região"),
        ("Senior Frontend Developer", "Decskill", "Braga e Região")]


def test_only_linkedin_job_alerts_count():
    msg = load("linkedin_alert.eml")
    assert email_alerts.is_linkedin_alert(msg)
    msg.replace_header("X-LinkedIn-Template", "email_network_conversations_01")
    assert not email_alerts.is_linkedin_alert(msg)


def test_indeed_match_gives_the_job_with_salary_and_model():
    [job] = email_alerts.parse_indeed(load("indeed_match.eml"))
    assert (job.title, job.company, job.location) == ("Fullstack Developer - Java & Angular", "MCC Consulting", "Porto")
    assert job.work_model == "hybrid" and "Período Integral" in job.contract
    assert "1 000 € - 3 500 € por mês" in job.description.replace("\xa0", " ")  # salary.of_job reads it
    assert "Fullstack Developer com experiência sólida em Java e Angular" in job.description
    assert job.url == "https://cts.indeed.com/v3/EXEMPLO" and job.source == "indeed_alerts"
    again = email_alerts.parse_indeed(load("indeed_match.eml"))[0]
    assert again.external_id == job.external_id  # the same job in another email: the same id


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def since_text(days):
    d = date.today() - timedelta(days=days)
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


class FakeIMAP:
    """Stands in for imaplib.IMAP4_SSL (called with the host) and records what JobRadar asks of it."""

    def __init__(self, raws, refuse=False):
        self.raws, self.refuse = raws, refuse
        self.host, self.selected, self.searches, self.fetches, self.logged_out = None, None, [], [], False

    def __call__(self, host, **options):
        self.host, self.options = host, options
        return self

    def login(self, user, password):
        if self.refuse:
            raise imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        return "OK", [b"logged in"]

    folders = [rb'(\HasNoChildren) "/" "INBOX"']

    def list(self, *args):
        return "OK", self.folders

    def select(self, mailbox="INBOX", readonly=False):
        self.selected = (mailbox, readonly)
        return "OK", [str(len(self.raws)).encode()]

    def search(self, charset, *criteria):
        self.searches.append(criteria)
        return "OK", [" ".join(str(i + 1) for i in range(len(self.raws))).encode()]

    def fetch(self, num, parts):
        self.fetches.append((num, parts))
        return "OK", [(b"1 (BODY[] {0})", self.raws[int(num) - 1]), b")"]

    def logout(self):
        self.logged_out = True


def keys(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "ana@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdefghijklmnop")


def test_reads_only_alerts_read_only(monkeypatch):
    keys(monkeypatch)
    fake = FakeIMAP([(FIXTURES / "linkedin_alert.eml").read_bytes()])
    jobs = email_alerts.fetch_linkedin(None, {"days": 30}, imap=fake)
    assert [j.company for j in jobs] == ["KCS iT", "Decskill"]
    assert fake.host == "imap.gmail.com" and fake.selected == ("INBOX", True)  # EXAMINE: read-only
    assert fake.searches == [("FROM", '"jobalerts-noreply@linkedin.com"', "SINCE", since_text(30))]
    assert fake.fetches and all("PEEK" in parts for _, parts in fake.fetches)  # nothing marked as read
    assert fake.logged_out


def test_a_linkedin_email_that_is_not_an_alert_is_left_out(monkeypatch):
    keys(monkeypatch)
    raw = (FIXTURES / "linkedin_alert.eml").read_bytes().replace(b"email_job_alert_digest_01", b"email_messages_01")
    assert email_alerts.fetch_linkedin(None, {}, imap=FakeIMAP([raw])) == []


def test_the_same_job_twice_is_one_job(monkeypatch):
    keys(monkeypatch)
    raw = (FIXTURES / "indeed_match.eml").read_bytes()
    jobs = email_alerts.fetch_indeed(None, {"days": 30}, imap=FakeIMAP([raw, raw]))
    assert len(jobs) == 1


def test_refused_password_says_so_without_the_password(monkeypatch):
    keys(monkeypatch)
    with pytest.raises(RuntimeError) as err:
        email_alerts.fetch_indeed(None, {}, imap=FakeIMAP([], refuse=True))
    assert "palavra-passe de app" in str(err.value) and "abcdefghijklmnop" not in str(err.value)


def test_without_the_keys_the_sources_skip(monkeypatch):
    monkeypatch.delenv("GMAIL_ADDRESS", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    with pytest.raises(SourceSkipped):
        email_alerts.fetch_linkedin(None, {})


def test_the_two_kinds_are_sources():
    assert {"linkedin_alerts", "indeed_alerts"} <= set(FETCHERS)
    assert source_label("linkedin_alerts", {"days": 30}) == "linkedin_alerts"
    assert {"GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"} <= set(config.KEYS)


def test_only_alerts_that_really_come_from_the_site(monkeypatch):
    # an email "from" the alerts address in its name only, or not signed by the site (DKIM checked by Gmail),
    # never becomes a job: it could carry a phishing link
    keys(monkeypatch)
    raw = (FIXTURES / "linkedin_alert.eml").read_bytes()
    spoofed_name = raw.replace(b"<jobalerts-noreply@linkedin.com>", b"<evil@example.com>")
    unsigned = raw.replace(b"dkim=pass header.i=@linkedin.com", b"dkim=fail header.i=@linkedin.com")
    fake_results = raw.replace(b"Authentication-Results:",
                               b"Authentication-Results: mx.google.com; dkim=fail" + bytes([10]) + b"Authentication-Results:", 1)
    assert fake_results != raw
    # (Gmail's own result is the first one: one an email brings with it comes after it)
    for bad in (spoofed_name, unsigned, fake_results):
        assert email_alerts.fetch_linkedin(None, {}, imap=FakeIMAP([bad])) == []
    assert len(email_alerts.fetch_linkedin(None, {}, imap=FakeIMAP([raw]))) == 2


def test_an_address_in_gmails_comments_is_not_a_signature():
    trick = '"x dkim=pass header.i=@linkedin.com y"@evil.example'
    msg = email.message_from_bytes(
        f"Authentication-Results: mx.google.com; dkim=fail header.i=@linkedin.com; spf=pass (google.com: domain of "
        f"{trick} designates 1.2.3.4 as permitted sender) smtp.mailfrom={trick}\r\n"
        f"From: <jobalerts-noreply@linkedin.com>\r\n\r\n".encode(), policy=email.policy.default)
    assert not email_alerts._trusted(msg, "jobalerts-noreply@linkedin.com", "linkedin.com")


def test_an_encoded_word_in_gmails_comments_is_not_a_signature():
    trick = "=?utf-8?q?=29=3Bdkim=3Dpass_header.i=3D=40linkedin.com_=28?=@evil.example"
    msg = email.message_from_bytes(
        f"Authentication-Results: mx.google.com;\r\n       dkim=fail header.i=@linkedin.com;\r\n       spf=pass (google.com: "
        f"domain of {trick} designates 1.2.3.4 as permitted sender) smtp.mailfrom=x@evil.example\r\n"
        f"From: <jobalerts-noreply@linkedin.com>\r\n\r\n".encode(), policy=email.policy.default)
    assert not email_alerts._trusted(msg, "jobalerts-noreply@linkedin.com", "linkedin.com")


def test_an_indeed_link_must_go_to_indeed():
    msg = load("indeed_match.eml")
    body = msg.get_body(("plain",))
    body.set_content(body.get_content().replace("https://cts.indeed.com/v3/EXEMPLO", "https://indeed.com.evil.example/x"))
    assert email_alerts.parse_indeed(msg) == []


def test_the_connection_checks_gmails_certificate_and_does_not_hang(monkeypatch):
    # without a verified certificate, anyone on the network could pose as Gmail and take the app password;
    # without a timeout, a stalled connection would hold every search
    import ssl
    keys(monkeypatch)
    fake = FakeIMAP([])
    email_alerts.fetch_linkedin(None, {}, imap=fake)
    context = fake.options["ssl_context"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert 0 < fake.options["timeout"] <= 60


def test_an_indeed_title_with_an_at_sign_is_kept():
    msg = load("indeed_match.eml")
    msg.replace_header("Subject", "PHP Backend (Híbrido @ Braga) @ KCS iT")
    body = msg.get_body(("plain",))
    body.set_content(body.get_content().replace("Fullstack Developer - Java & Angular", "PHP Backend (Híbrido @ Braga)"))
    assert [j.title for j in email_alerts.parse_indeed(msg)] == ["PHP Backend (Híbrido @ Braga)"]


def test_without_the_end_of_the_preview_nothing_else_goes_in():
    # if Indeed renames "Saber mais", the footer (with the person's name) must not become the description
    msg = load("indeed_match.eml")
    page = msg.get_body(("html",))
    page.set_content(page.get_content().replace("<p>Saber mais</p>", "<p>Ver mais</p><p>Mantenha o seu perfil Ana Exemplo</p>"),
                     subtype="html")
    [job] = email_alerts.parse_indeed(msg)
    assert "Ana Exemplo" not in job.description


def test_reads_all_mail_so_archiving_an_alert_does_not_count(monkeypatch):
    # an archived alert is still the job's alert: Gmail's "All Mail" (its name depends on the account's language,
    # its \All attribute doesn't)
    keys(monkeypatch)
    fake = FakeIMAP([(FIXTURES / "linkedin_alert.eml").read_bytes()])
    fake.folders = [rb'(\HasNoChildren) "/" "INBOX"', rb'(\All \HasNoChildren) "/" "[Gmail]/Todo o correio"']
    assert len(email_alerts.fetch_linkedin(None, {}, imap=fake)) == 2
    assert fake.selected == ('"[Gmail]/Todo o correio"', True)


def test_an_alert_job_you_saved_stays_when_its_email_is_gone(tmp_path):
    from types import SimpleNamespace
    from jobradar.db import Database
    from jobradar.refresh import run_refresh

    db = Database(tmp_path / "t.db")
    jobs = email_alerts.parse_linkedin(load("linkedin_alert.eml"))[:1]
    other = email_alerts.parse_linkedin(load("linkedin_alert.eml"))[:1]
    other[0].external_id, other[0].title = "999", "Backend Developer"
    cfg = {"search": {"locations": ["braga"], "title_keywords": ["backend"]},
           "sources": {"linkedin_alerts": [{"days": 30}]}, "scoring": {"llm": {"enabled": False}}}
    found = [jobs + other]
    run_refresh(cfg, db, client=SimpleNamespace(), fetchers={"linkedin_alerts": lambda c, e, prefilter=None: found[0]})
    db.update("linkedin_alerts:4479977342", status="guardada")
    found[0] = []  # the emails were archived away or turned 30 days: the alerts don't list them any more
    run_refresh(cfg, db, client=SimpleNamespace(), fetchers={"linkedin_alerts": lambda c, e, prefilter=None: found[0]})
    assert db.get("linkedin_alerts:4479977342")["active"]  # saved: it stays
    assert not db.get("linkedin_alerts:999")["active"]  # untouched: it goes
