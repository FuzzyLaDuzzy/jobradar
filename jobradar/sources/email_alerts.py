"""Job alerts by email: the alerts LinkedIn and Indeed send to the person's Gmail, read with an app password.

Their sites forbid programs reading them, but they send the jobs by email on purpose: JobRadar reads only
those emails (read-only, nothing marked as read) and never opens a LinkedIn or Indeed page.

  LinkedIn  jobalerts-noreply@linkedin.com, X-LinkedIn-Template "email_job_alert_*": several jobs, each a block
            of title, company and place, and a ".../jobs/view/<id>" link
  Indeed    donotreply@match.indeed.com: one job a "may match your profile" email, with salary, type and
            work model, and a description preview in its HTML; no job id (the links go through a redirect)
"""

from __future__ import annotations

import hashlib
import html
import re
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

from ..models import Job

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
    return after[1].split("Saber mais", 1)[0].strip() if len(after) == 2 else ""


def parse_indeed(msg: EmailMessage) -> list[Job]:
    """The job of an Indeed "may match your profile" email."""
    lines = [ln.strip() for ln in _text(msg).splitlines()]
    subject_title = str(msg.get("Subject", "")).split(" @ ")[0].strip()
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
    if not (title and company and url):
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
