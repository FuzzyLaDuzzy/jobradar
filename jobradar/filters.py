"""Decide which jobs to keep. Two stages:

* quick_reject: uses only list data (title, company, location), so sources can
  skip the extra request for the description of jobs we will drop anyway.
* evaluate: the full check, run after descriptions are loaded.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from . import countries, levels
from .i18n import t
from .models import Job
from .text import contains_term, matched_terms, normalize

_MULTI_LOCATION = re.compile(r"^\d+\s+(locations|localizacoes|locais)$")
_REMOTE_WORDS = ["remote", "remoto", "teletrabalho"]
# Places outside the chosen area, in the title or in the text when a job has no location field:
# countries.other_places (the Portuguese cities in Portugal, every city of the table elsewhere).
# A title that sends the job abroad: "Relocate to Greece", "Work Remotely from Greece", "based in Athens"
_ELSEWHERE_RE = re.compile(r"\b(?:relocat\w*|based in|work(?:ing)?(?: remotely)? from (?!home\b))")


def _title_elsewhere(title: str, search: dict) -> bool:
    """The title puts the job somewhere else ("Engineer - Lisbon Based"), whatever the location field says."""
    if matched_terms(title, search.get("locations") or []):
        return False  # "Porto or Braga": the area is one of the places
    return bool(matched_terms(title, countries.other_places(countries.code_of(search))) or _ELSEWHERE_RE.search(title))

# "3 years", "3+ years", "5 years+", "2-4 years", "1 ano": the first number
_YEARS = r"(?<!\d)(\d{1,2})\s*\+?\s*(?:(?:[-–]|to|a)\s*\d{1,2}\s*\+?\s*)?(?:years?|anos?)\b\s*\+?"
_YEARS_PATTERNS = [
    # "3+ years of experience", "2-4 years of professional experience", "3 anos de experiência"
    re.compile(_YEARS + r"\s*(?:[a-z\-]+\s+){0,6}?(?:experience|experiencia)"),
    # "experience: 2+ years", "experiência mínima de 3 anos"
    re.compile(r"(?:experience|experiencia)[^.\n]{0,40}?" + _YEARS),
    # "at least 5 years", "mínimo de 3 anos"; "more than" only in brackets, because companies say it of themselves
    re.compile(r"(?:at least|minimum(?: of)?|minimo(?: de)?|pelo menos|\((?:for )?more than|\(mais de)\s+" + _YEARS
               + r"(?!\s*(?:old|of age|de idade))"),
    # "Mid-level (6+ years)"
    re.compile(r"\((\d{1,2})\s*\+\s*(?:years|anos)\)"),
]


def location_status(job: Job, search: dict) -> bool | None:
    """True = in an accepted area, False = outside, None = unknown."""
    if _title_elsewhere(normalize(job.title), search):
        return False
    loc = normalize(job.location).strip()
    if not loc or _MULTI_LOCATION.match(loc):
        # ITJobs sends remote jobs with no location at all
        if job.work_model == "remote" and not search.get("allow_remote"):
            return False
        # ITJobs and Sysmatch often name the city only in the text
        text = normalize(f"{job.title}\n{job.description}")
        if matched_terms(text, search.get("locations") or []):
            return True
        if matched_terms(text, countries.other_places(countries.code_of(search))):
            return False
        return None
    if matched_terms(loc, search.get("locations") or []):
        return True
    if search.get("allow_remote"):
        is_remote = job.work_model == "remote" or bool(matched_terms(loc, _REMOTE_WORDS))
        code = countries.code_of(search)
        # ITJobs only has jobs in Portugal: its remote ones come with no location
        if is_remote and (matched_terms(loc, countries.words(code) + countries.EUROPE_WORDS)
                          or (job.source == "itjobs" and code == "pt")):
            return True
    return False


_SLASH_RE = re.compile(r"([a-z0-9#+]+)\s*/\s*([a-z0-9#+]+)")


def _one_of_two_levels(title: str, words: list[str]) -> str:
    """The normalised title without a skipped word that is one of two levels on offer: "Consultant / Senior
    Consultant", "Manager/Consultant". A slash away from the word ("S/4HANA", "CI/CD") or between two skipped
    words ("Senior/Lead") changes nothing."""
    def keep_the_other(match: re.Match) -> str:
        left, right = (bool(matched_terms(side, words)) for side in match.groups())
        return match.group(0) if left == right else match.group(2 if left else 1)
    return _SLASH_RE.sub(keep_the_other, title)


def excluded_company(company: str, names: list[str]) -> str | None:
    """The name in exclude_companies that this company has, as whole words: "side" isn't "Riverside"."""
    return next(iter(matched_terms(normalize(company), names)), None)


def quick_reject(job: Job, search: dict) -> str | None:
    name = excluded_company(job.company, search.get("exclude_companies") or [])
    if name:
        return f"empresa excluída ({name})"
    title = normalize(job.title)
    roles = search.get("roles") or []
    # the words of a role you're after ("Product Manager", "Tech Lead") don't count as a level
    level_title = levels.without_roles(title, roles)
    skipped = levels.skipped_title_words(search)
    hits = matched_terms(_one_of_two_levels(level_title, skipped), skipped)
    if hits:
        return f"título sénior ({hits[0]})"
    # with levels chosen: the title (or, when it names no level, the site's contract / level field)
    # names only other levels
    word = levels.other_level(level_title, normalize(" ".join([job.experience, job.contract])), search)
    if word:
        return f"outro nível ({word})"
    hits = matched_terms(title, search.get("exclude_keywords") or [])
    if hits:
        return f"excluída ({hits[0]})"
    kind_terms = search.get("title_keywords") or []
    if kind_terms and not matched_terms(title, kind_terms) and not levels.matched_roles(title, roles):
        return "fora da área"
    if location_status(job, search) is False:
        return "fora da zona"
    return None


def years_required(job: Job) -> int | None:
    """The first number of years in the ad: the ones of a single tool ("with 3+ years in Go") come after it.
    Read in 145 ads on 01/01/2027: where the first isn't the smallest (8), it was always the one the job asks for."""
    text = normalize(job.description)
    found = [(match.start(1), int(match.group(1))) for pattern in _YEARS_PATTERNS for match in pattern.finditer(text)]
    return min(((at, years) for at, years in found if 0 < years <= 15), default=(0, None))[1]


def evaluate(job: Job, search: dict, today: date | None = None) -> tuple[bool, str | None, dict]:
    """Return (keep, reason_if_dropped, flags)."""
    reason = quick_reject(job, search)
    if reason:
        return False, reason, {}

    meta = normalize(" ".join([job.contract, job.experience]))
    hits = matched_terms(meta, search.get("exclude_keywords") or [])
    if hits:
        return False, f"excluída ({hits[0]})", {}

    text = normalize(job.full_text())
    scam = [w for w in search.get("scam_keywords") or [] if contains_term(text, w)]
    if scam:
        return False, f"suspeita de burla ({scam[0]})", {}

    max_age = search.get("max_age_days")
    if max_age and job.posted_at:
        today = today or date.today()
        try:
            if date.fromisoformat(job.posted_at) < today - timedelta(days=int(max_age)):
                return False, "antiga", {}
        except ValueError:
            pass

    years = years_required(job)
    limit = int(search.get("max_years") or 0)  # 0: no limit
    if years and limit and years > limit:
        return False, f"anos de experiência ({years})", {}

    flags: dict = {}
    if location_status(job, search) is None:
        flags["location_unknown"] = True
    if years:
        flags["years_required"] = years
    return True, None, flags


def reason_label(reason: str) -> str:
    """A reason for cutting a job, in the app's language: "título sénior (lead)" -> "senior title (lead)"."""
    names = {"título sénior": t("título sénior"), "outro nível": t("outro nível"), "excluída": t("excluída"),
             "fora da área": t("fora da área"),
             "fora da zona": t("fora da zona"), "antiga": t("antiga"), "suspeita de burla": t("suspeita de burla"),
             "empresa excluída": t("empresa excluída"), "anos de experiência": t("anos de experiência")}
    name, _, rest = reason.partition(" (")
    return names.get(name, name) + (f" ({rest}" if rest else "")
