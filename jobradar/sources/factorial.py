"""Factorial career sites (an HR platform many Portuguese and Spanish companies use: Peek Health, Forte Store),
from their HTML, which robots.txt allows:
  GET https://{company}.factorialhr.pt/          (or the entry's `url`, for a site on another domain: the cards
                                                  carry the link, the city and whether the job is remote)
  GET .../job_posting/{slug}-{id}                (detail: a list under the title (contract, hours, "Híbrido
                                                  (Braga, Portugal)", department), then the text up to the
                                                  application button)
Factorial shows no date, so the age filter can't apply (like the IEFP).
"""

from __future__ import annotations

import html
import re

import httpx

from ..models import Job
from ..text import normalize, strip_html
from .base import Prefilter

HTML = {"Accept": "text/html"}  # the sources' client asks for JSON by default
_CARD_RE = re.compile(r"<li class='job-offer-item[^>]*>.*?</li>", re.S)
_ATTR_RE = r"{name}='([^']*)'"
_TITLE_RE = re.compile(r"<span class='md:w-3/6'>\s*<div[^>]*>(.*?)</div>", re.S)
_LOGO_RE = re.compile(r'class="topNav__logo" alt="([^"]+?)(?: logo)?"')
_INFO_RE = re.compile(r"<span class='inline-block align-middle mr-2 ml-2'>(.*?)</span>", re.S)
_WORKPLACE_RE = re.compile(r"^(hibrido|hybrid|presencial|on-?site|remoto|remote)\b\s*(?:\((.*)\))?")
WORK_MODELS = {"hibrido": "hybrid", "hybrid": "hybrid", "presencial": "on-site", "onsite": "on-site",
               "on-site": "on-site", "remoto": "remote", "remote": "remote"}


def _attr(card: str, name: str) -> str:
    match = re.search(_ATTR_RE.format(name=name), card)
    return html.unescape(match.group(1)) if match else ""


def parse_list(page: str, company: str, name: str = "") -> list[tuple[Job, str]]:
    """The jobs and the city on each card. The city stays out of the job until its page is read: a card may name
    only a parish ("Merelim São Pedro") that the zone check doesn't know is in Braga, and the page names the city."""
    logo = _LOGO_RE.search(page)
    name = name or (html.unescape(logo.group(1)).strip() if logo else company)
    jobs = []
    for card in _CARD_RE.findall(page):
        title = _TITLE_RE.search(card)
        title = html.unescape(title.group(1)).strip() if title else ""
        if not title or "candidatura espontanea" in normalize(title) or "spontaneous application" in normalize(title):
            continue  # an open application, not a job
        url = _attr(card, "data-job-postings-url")
        job_id = re.search(r"-(\d+)/?$", url)
        place = _attr(card, "data-location-key")
        jobs.append((Job(
            source=f"factorial:{company}",
            external_id=job_id.group(1) if job_id else url.rstrip("/").rsplit("/", 1)[-1],
            company=name,
            title=title,
            location="",
            url=url,
            work_model="remote" if _attr(card, "data-is-remote") == "true" else "",
        ), place.split(":", 1)[1].title() if place.startswith("city:") else ""))
    return jobs


def _fill_detail(client: httpx.Client, job: Job) -> None:
    resp = client.get(job.url, headers=HTML)
    resp.raise_for_status()
    page = resp.text
    start = page.find("class='styledText'")
    info = list(dict.fromkeys(html.unescape(i).strip() for i in _INFO_RE.findall(page[:start if start > 0 else None])))
    for i, item in enumerate(info):
        # the place: "Híbrido (Braga, Portugal)", or alone, "Merelim São Pedro , Braga, Portugal" (a list of
        # parts; a contract, the hours or a department never has commas). What comes before it is the contract
        # and the hours
        workplace = _WORKPLACE_RE.match(normalize(item))
        if not workplace and "," not in item:
            continue
        if workplace:
            job.work_model = WORK_MODELS.get(workplace.group(1), "")
        inside = re.search(r"\((.*)\)", item) if workplace else None
        place = inside.group(1) if inside else ("" if workplace else item)
        job.location = re.sub(r"\s+,", ",", place).strip() or job.location
        job.contract = ", ".join(info[:i])
        break
    if start > 0:
        apply = page.find("/apply/", start)
        end = page.rfind("<a", start, apply) if apply > 0 else -1
        job.description = strip_html(page[page.find(">", start) + 1:end if end > 0 else None])


def fetch(client: httpx.Client, entry: dict, prefilter: Prefilter = None, max_details: int = 20) -> list[Job]:
    company = entry["company"]
    base = (entry.get("url") or f"https://{company}.factorialhr.pt").rstrip("/")
    resp = client.get(f"{base}/", headers=HTML)
    resp.raise_for_status()
    jobs = []
    read = 0
    for job, city in parse_list(resp.text, company, entry.get("name") or ""):
        # by title: no page for the shop or the warehouse jobs
        if read < max_details and (prefilter is None or prefilter(job)):
            read += 1
            try:
                _fill_detail(client, job)
            except httpx.HTTPError:
                pass  # keep the job with its list data only
        job.location = job.location or city  # the page's place, else the card's
        jobs.append(job)
    return jobs
