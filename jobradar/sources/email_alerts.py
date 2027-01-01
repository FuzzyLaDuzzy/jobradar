"""Job alerts by email: the alerts LinkedIn and Indeed send to the person's Gmail, read with an app password.

Their sites forbid programs reading them, but they send the jobs by email on purpose: JobRadar reads only
those emails (read-only, nothing marked as read) and never opens a LinkedIn or Indeed page.

  LinkedIn  jobalerts-noreply@linkedin.com, X-LinkedIn-Template "email_job_alert_*": several jobs, each a block
            of title, company and place, and a ".../jobs/view/<id>" link
  Indeed    donotreply@match.indeed.com: one job a "may match your profile" email, with salary, type and
            work model, and a description preview in its HTML; no job id (the links go through a redirect)
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import html
import imaplib
import os
import re
import ssl
from contextlib import contextmanager
from datetime import date, timedelta
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import certifi

from ..i18n import t
from ..models import Job
from .base import SourceSkipped

LINKEDIN = "jobalerts-noreply@linkedin.com"
INDEED = "donotreply@match.indeed.com"

_LINKEDIN_JOB = re.compile(r"https://www\.linkedin\.com/(?:comm/)?jobs/view/(\d+)")
_SEPARATOR = re.compile(r"^\s*-{5,}\s*$")
_ALERT_LINE = re.compile(r"alerta de vaga|job alert", re.I)  # "Seu alerta de vaga para … foi criado"
_WORK_MODELS = {"híbrido": "hybrid", "hibrido": "hybrid", "remoto": "remote", "presencial": "onsite"}


def _date(msg: EmailMessage) -> str | None:
    try:
        return parsedate_to_datetime(msg["Date"]).date().isoformat()
    except (TypeError, ValueError):
        return None


def _text(msg: EmailMessage) -> str:
    part = msg.get_body(("plain",))
    return part.get_content() if part else ""


def gmail_results(msg: EmailMessage) -> str:
    """Gmail's own Authentication-Results, "" when it isn't the first one (any an email brings with it comes after).
    As Gmail wrote it, not decoded (an address written as an encoded word, =?utf-8?q?...?=, would become brackets),
    and without its quoted strings and comments: they repeat the envelope sender, which anyone chooses. "" when a
    bracket or a quote is left over."""
    results = [str(value) for name, value in msg.raw_items() if name.lower() == "authentication-results"]
    first = re.sub(r"\r?\n(?=[ \t])", "", results[0]).strip() if results else ""
    if not first.startswith("mx.google.com"):
        return ""
    first = re.sub(r'"(?:[^"\\]|\\.)*"', "", first)
    while (shorter := re.sub(r"\([^()]*\)", "", first)) != first:
        first = shorter
    return "" if re.search(r'[()"]', first) else first


def _trusted(msg: EmailMessage, sender: str, domain: str) -> bool:
    """Sent by the site itself: exactly its address (not just in the name), and signed by its domain, as Gmail
    checked (DKIM)."""
    addresses = getattr(msg["From"], "addresses", ()) if msg["From"] else ()
    if len(addresses) != 1 or addresses[0].addr_spec.lower() != sender:
        return False
    signers = (s.lower() for s in re.findall(r"dkim=pass\s+header\.i=@([\w.-]+)", gmail_results(msg)))
    return any(s == domain or s.endswith("." + domain) for s in signers)


def is_linkedin_alert(msg: EmailMessage) -> bool:
    """A job alert, not LinkedIn's other emails (messages, invitations, news)."""
    return str(msg.get("X-LinkedIn-Template", "")).startswith("email_job_alert")


def parse_linkedin(msg: EmailMessage) -> list[Job]:
    """Each job of a LinkedIn job alert: its plain text has one block per job, split by lines of dashes."""
    jobs, block = [], []
    for line in _text(msg).splitlines() + ["-----"]:
        if not _SEPARATOR.match(line):
            block.append(line)
            continue
        text = "\n".join(block)
        block = []
        found = _LINKEDIN_JOB.search(text)
        if not found:
            continue
        lines = [ln.strip() for ln in text[:found.start()].splitlines()]
        useful = [ln for ln in lines if ln and not _ALERT_LINE.search(ln)]
        # the first block may open with sentences ("Olá, Ana.", "X está contratando para…", "4 vagas novas…"): they
        # end in a full stop or a comma, which a title doesn't
        while not jobs and len(useful) > 3 and useful[0].endswith((".", ",")):
            useful.pop(0)
        if len(useful) < 3:
            continue
        title, company, location = useful[:3]  # what follows (the "is hiring", "apply" lines) isn't data
        job_id = found.group(1)
        jobs.append(Job(source="linkedin_alerts", external_id=job_id, company=company, title=title,
                        location=location, url=f"https://www.linkedin.com/jobs/view/{job_id}/",
                        posted_at=_date(msg)))
    return jobs


def _preview(msg: EmailMessage) -> str:
    """The description preview of an Indeed email, from its HTML."""
    part = msg.get_body(("html",))
    if not part:
        return ""
    page = re.sub(r"<style.*?</style>", " ", part.get_content(), flags=re.S)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    after = text.split("Pré-visualização da descrição da oferta", 1)
    rest = after[1].split("Saber mais", 1) if len(after) == 2 else []
    # only between the two marks: without the end one, what follows (the footer, with the person's name) stays out
    return rest[0].strip() if len(rest) == 2 else ""


def parse_indeed(msg: EmailMessage) -> list[Job]:
    """The job of an Indeed "may match your profile" email."""
    lines = [ln.strip() for ln in _text(msg).splitlines()]
    subject_title = str(msg.get("Subject", "")).rsplit(" @ ", 1)[0].strip()  # "<title> @ <company>"
    # the job's own lines: the first line that is the subject's title (after the greeting that also names it)
    try:
        start = next(i for i, ln in enumerate(lines) if ln == subject_title)
    except StopIteration:
        return []
    title, company, location = (lines[start:start + 3] + ["", "", ""])[:3]
    fields = {}
    for ln in lines[start + 3:]:
        if ":" in ln and not ln.startswith("http"):
            key, value = ln.split(":", 1)
            fields.setdefault(key.strip(), value.strip())
    url = re.search(r"https?://\S+", fields.get("Ver oferta", "") or "")
    host = (urlsplit(url.group(0)).hostname or "") if url else ""
    # the link must go to Indeed: a job never points somewhere else
    if not (title and company and url) or not (host == "indeed.com" or host.endswith(".indeed.com")):
        return []
    salary = fields.get("Salário", "")
    model = fields.get("Ambiente de trabalho", "")
    work_model = next((v for k, v in _WORK_MODELS.items() if k in model.lower()), "")
    description = "\n".join(x for x in (f"Salário: {salary}" if salary else "", _preview(msg)) if x)
    # no job id in the email: the same title, company and place in another email is the same job
    uid = hashlib.sha1(f"{title}|{company}|{location}".lower().encode()).hexdigest()[:16]
    return [Job(source="indeed_alerts", external_id=uid, company=company, title=title, location=location,
                url=url.group(0), posted_at=_date(msg), description=description,
                contract=fields.get("Tipo de oferta", ""), work_model=work_model)]


# --- reading Gmail: read-only, only the alert senders, the last `days` days ---------------------------------

HOST = "imap.gmail.com"
TIMEOUT = 30  # seconds: a stalled connection mustn't hold the whole search
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _imap_date(day: date) -> str:
    """An IMAP date ("18-Nov-2026"), the same whatever the system's language."""
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"


def folder(box, attribute: str) -> str | None:
    """Gmail's folder with this attribute (\\All, \\Drafts): its name depends on the account's language
    ("[Gmail]/Todo o correio"), the attribute doesn't."""
    try:
        _, folders = box.list()
    except (imaplib.IMAP4.error, AttributeError):
        return None
    for line in folders or []:
        text = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
        if attribute in text.split(")", 1)[0]:
            name = text.rsplit(' "/" ', 1)[-1].strip()
            return name if name.startswith('"') else f'"{name}"'
    return None


def credentials() -> tuple[str, str]:
    address, password = os.environ.get("GMAIL_ADDRESS", ""), os.environ.get("GMAIL_APP_PASSWORD", "")
    if not (address and password):
        raise SourceSkipped(t("Falta GMAIL_ADDRESS/GMAIL_APP_PASSWORD no .env (liga o Gmail no ⚙ → Chaves)."))
    return address, password


@contextmanager
def mailbox(imap=None):
    """Gmail's "All Mail", opened read-only (EXAMINE): nothing can be marked as read, moved or deleted.
    SourceSkipped without the keys; RuntimeError, with a message for the page, when Gmail can't be reached."""
    imap = imap or imaplib.IMAP4_SSL
    address, password = credentials()
    # imaplib doesn't check the server's certificate on its own: without this, anyone on the network could pose
    # as Gmail and take the app password (certifi's list of authorities: the same one httpx uses, on Android too)
    context = ssl.create_default_context(cafile=certifi.where())
    try:
        box = imap(HOST, ssl_context=context, timeout=TIMEOUT)
    except OSError as exc:
        raise RuntimeError(t("Sem ligação ao Gmail.")) from exc
    try:
        try:
            box.login(address, password)
        except imaplib.IMAP4.error:
            # Google's answer isn't passed on: the message says what to do, and never shows the password
            raise RuntimeError(t("O Gmail recusou a palavra-passe de app: confirma-a no ⚙ → Chaves (precisa da "
                                 "verificação em dois passos).")) from None
        box.select(folder(box, r"\All") or "INBOX", readonly=True)  # All Mail: an archived email still counts
        yield box
    except OSError as exc:
        raise RuntimeError(t("Sem ligação ao Gmail.")) from exc
    finally:
        try:
            box.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def messages(sender: str, days: int, imap=None) -> list[EmailMessage]:
    """The emails from `sender` in the last `days` days, each read with BODY.PEEK (it stays unread)."""
    with mailbox(imap) as box:
        since = _imap_date(date.today() - timedelta(days=days))
        _, found = box.search(None, "FROM", f'"{sender}"', "SINCE", since)
        out = []
        for num in (found[0] or b"").split():
            _, data = box.fetch(num, "(BODY.PEEK[])")
            raw = next((part[1] for part in data if isinstance(part, tuple)), None)
            if raw:
                out.append(email.message_from_bytes(raw, policy=email.policy.default))
        return out


def _once(jobs: list[Job]) -> list[Job]:
    """The same job in several emails: the first one."""
    seen, out = set(), []
    for job in jobs:
        if job.external_id not in seen:
            seen.add(job.external_id)
            out.append(job)
    return out


# Each search reads the same window (30 days by default): refresh marks a source's jobs that don't come back
# as no longer published, so an alert's jobs leave the list once its email is older than that.
def fetch_linkedin(client, entry: dict, prefilter=None, imap=imaplib.IMAP4_SSL) -> list[Job]:
    found = messages(LINKEDIN, int(entry.get("days", 30)), imap)
    alerts = [msg for msg in found if _trusted(msg, LINKEDIN, "linkedin.com") and is_linkedin_alert(msg)]
    return _once([job for msg in alerts for job in parse_linkedin(msg)])


def fetch_indeed(client, entry: dict, prefilter=None, imap=imaplib.IMAP4_SSL) -> list[Job]:
    found = messages(INDEED, int(entry.get("days", 30)), imap)
    return _once([job for msg in found if _trusted(msg, INDEED, "indeed.com") for job in parse_indeed(msg)])
