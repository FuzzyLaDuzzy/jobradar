"""Factorial career sites (an HR platform many Portuguese and Spanish companies use: Peek Health, Forte Store),
from their HTML, which robots.txt allows:
  GET https://{company}.factorialhr.pt/          (or the entry's `url`, for a site on another domain: the cards
                                                  carry the link, the city and whether the job is remote)
  GET .../job_posting/{slug}-{id}                (detail: a list under the title (contract, hours, "Híbrido
                                                  (Braga, Portugal)", department), then the text up to the
                                                  application button)
Both need `Accept: text/html`: asked for JSON, Factorial answers 404.
Factorial shows no date, so the age filter can't apply (like the IEFP).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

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
_WORKPLACE_RE = re.compile(r"^(hibrido|hybrid|presencial|on-?site|remoto|remote)\b")
_HIDDEN_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.S | re.I)
WORK_MODELS = {"hibrido": "hybrid", "hybrid": "hybrid", "presencial": "on-site", "onsite": "on-site",
               "on-site": "on-site", "remoto": "remote", "remote": "remote"}
COUNTRIES = {"portugal", "espanha", "espana", "spain"}


@dataclass
class Card:
    """A job from the list, with what its card says that stays out of the job until its page is read: the city
    (a card may name only a parish, "Merelim São Pedro", that the zone check doesn't know is in Braga) and
    whether it's remote (a remote job with no place yet looks "outside the zone" to the quick filter)."""

    job: Job
    city: str
    remote: bool


def _attr(card: str, name: str) -> str:
    match = re.search(_ATTR_RE.format(name=name), card)
    return html.unescape(match.group(1)) if match else ""


def parse_list(page: str, company: str, name: str = "", base: str = "") -> list[Card]:
    logo = _LOGO_RE.search(page)
    name = name or (html.unescape(logo.group(1)).strip() if logo else company)
    cards = []
    for card in _CARD_RE.findall(page):
        title = _TITLE_RE.search(card)
        title = strip_html(title.group(1)).strip() if title else ""
        url = _attr(card, "data-job-postings-url")
        if not title or not url or "candidatura espontanea" in normalize(title) \
                or "spontaneous application" in normalize(title):
            continue  # an open application, not a job; or a card with nothing to open
        url = urljoin(base + "/", url)
        job_id = re.search(r"-(\d+)/?$", url)
        place = _attr(card, "data-location-key")
        cards.append(Card(
            Job(source=f"factorial:{company}",
                external_id=job_id.group(1) if job_id else url.rstrip("/").rsplit("/", 1)[-1],
                company=name, title=title, location="", url=url),
            place.split(":", 1)[1].title() if place.startswith("city:") else "",
            _attr(card, "data-is-remote") == "true",
        ))
    return cards


def _is_place(item: str, city: str) -> bool:
    """A place on its own, "Merelim São Pedro , Braga, Portugal": it has the card's city, or ends in a country.
    A department may have a comma too ("Research, Development")."""
    text = normalize(item)
    return "," in item and (bool(city) and normalize(city) in text or text.rsplit(",", 1)[-1].strip() in COUNTRIES)


def _fill_detail(client: httpx.Client, job: Job, city: str = "") -> None:
    resp = client.get(job.url, headers=HTML)
    resp.raise_for_status()
    page = resp.text
    start = page.find("class='styledText'")
    info = list(dict.fromkeys(strip_html(i).strip() for i in _INFO_RE.findall(page[:start if start > 0 else None])))
    for i, item in enumerate(info):
        # the place: "Híbrido (Braga, Portugal)", or alone; what comes before it is the contract and the hours
        workplace = _WORKPLACE_RE.match(normalize(item))
        if not workplace and not _is_place(item, city):
            continue
        if workplace:
            job.work_model = WORK_MODELS.get(workplace.group(1), "")
        inside = re.search(r"\((.*)\)", item) if workplace else None
        place = inside.group(1) if inside else ("" if workplace else item)
        job.location = re.sub(r"\s+,", ",", place).strip() or job.location
        job.contract = ", ".join(info[:i])
        break
    if start > 0:
        text = page[page.find(">", start) + 1:]
        # the text ends at the application button; without it, before the footer and the scripts
        apply = text.find("/apply/")
        ends = [text.rfind("<a", 0, apply)] if apply > 0 else [text.find(tag) for tag in ("<footer", "<script")]
        end = min((e for e in ends if e >= 0), default=len(text))
        job.description = strip_html(_HIDDEN_RE.sub(" ", text[:end]))


def fetch(client: httpx.Client, entry: dict, prefilter: Prefilter = None, max_details: int = 20) -> list[Job]:
    company = entry["company"]
    base = (entry.get("url") or f"https://{company}.factorialhr.pt").rstrip("/")
    resp = client.get(f"{base}/", headers=HTML)
    resp.raise_for_status()
    jobs = []
    read = 0
    for card in parse_list(resp.text, company, entry.get("name") or "", base):
        job = card.job
        wanted = prefilter is None or prefilter(job)  # by title: no page for the shop or the warehouse jobs
        # the links come from the company's page: only a job page on that site or on Factorial is opened, never
        # one pointing elsewhere (this computer, the home network, another site)
        host = (urlsplit(job.url).hostname or "").lower()
        own = urlsplit(job.url).scheme in ("http", "https") and (
            host == (urlsplit(base).hostname or "").lower() or host.endswith(".factorialhr.pt"))
        if wanted and own and read < max_details:
            read += 1
            try:
                _fill_detail(client, job, card.city)
            except httpx.HTTPError:
                pass  # keep the job with its list data only
        # the page's place, else the card's; but a kept job whose page wasn't read (above max_details, or it
        # failed) stays "to confirm": the card's city may be a parish that the zone check would cut
        if not job.location and not (wanted and not job.description):
            job.location = card.city
        job.work_model = job.work_model or ("remote" if card.remote else "")
        jobs.append(job)
    return jobs
