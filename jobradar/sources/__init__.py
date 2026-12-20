"""Source connectors. Each `fetch(client, entry, prefilter)` returns a list of Jobs."""

from . import (balancasmarques, bamboohr, breezy, email_alerts, eurotux, factorial, greenhouse, iefp, itjobs, landingjobs, lever, netempregos, randstad, recruitee, sapo, smartrecruiters,
               successfactors, sysmatch, teamtailor, workable, workday, workinbraga, zohorecruit)
from .. import countries, levels
from .base import SourceSkipped, make_client

FETCHERS = {
    "smartrecruiters": smartrecruiters.fetch,
    "smartrecruiters_search": smartrecruiters.search,
    "lever": lever.fetch,
    "workday": workday.fetch,
    "successfactors": successfactors.fetch,
    "bamboohr": bamboohr.fetch,
    "recruitee": recruitee.fetch,
    "zohorecruit": zohorecruit.fetch,
    "teamtailor": teamtailor.fetch,
    "factorial": factorial.fetch,
    "greenhouse": greenhouse.fetch,
    "breezy": breezy.fetch,
    "itjobs": itjobs.fetch,
    "landingjobs": landingjobs.fetch,
    "netempregos": netempregos.fetch,
    "sapo": sapo.fetch,
    "randstad": randstad.fetch,
    "sysmatch": sysmatch.fetch,
    "eurotux": eurotux.fetch,
    "balancasmarques": balancasmarques.fetch,
    "workable": workable.fetch,
    "workinbraga": workinbraga.fetch,
    "iefp": iefp.fetch,
    "linkedin_alerts": email_alerts.fetch_linkedin,
    "indeed_alerts": email_alerts.fetch_indeed,
}

# Sources that list only some of the open jobs (the alerts by email, the last 30 days): a job missing from them
# isn't closed, so refresh keeps the ones you saved or applied to.
PARTIAL = {"linkedin_alerts", "indeed_alerts"}

# Which config field names each entry (used in the source label).
LABEL_FIELD = {
    "smartrecruiters": "company",
    "smartrecruiters_search": None,
    "lever": "site",
    "workday": "name",
    "successfactors": "name",
    "bamboohr": "name",
    "recruitee": "company",
    "zohorecruit": "name",
    "teamtailor": "company",
    "factorial": "company",
    "greenhouse": "company",
    "breezy": "company",
    "itjobs": None,
    "landingjobs": None,
    "netempregos": None,
    "sapo": None,
    "randstad": None,
    "sysmatch": None,
    "eurotux": None,
    "balancasmarques": None,
    "workable": None,
    "workinbraga": None,
    "iefp": None,
    "linkedin_alerts": None,
    "indeed_alerts": None,
}

REQUIRED_FIELDS = {
    "smartrecruiters": ["company"],
    "smartrecruiters_search": [],
    "lever": ["site"],
    "workday": ["url"],
    "successfactors": ["name", "url"],
    "bamboohr": ["name", "site"],
    "recruitee": ["company"],
    "zohorecruit": ["name", "url"],
    "teamtailor": ["company"],
    "factorial": ["company"],
    "greenhouse": ["company"],
    "breezy": ["company"],
    "itjobs": [],
    "landingjobs": [],
    "netempregos": [],
    "sapo": [],
    "randstad": [],
    "sysmatch": [],
    "eurotux": [],
    "balancasmarques": [],
    "workable": [],
    "workinbraga": [],
    "iefp": [],
    "linkedin_alerts": [],
    "indeed_alerts": [],
}


def labels_in_use(cfg: dict) -> set[str]:
    """The sources of the config that work in its country (the Portuguese job boards only in Portugal)."""
    off = countries.off_sources(countries.code_of(cfg.get("search") or {}))
    return {source_label(kind, entry) for kind, entries in (cfg.get("sources") or {}).items()
            if kind not in off for entry in entries or []}


def with_area(kind: str, entry: dict, search: dict, sources: dict | None = None) -> dict:
    """The area is written once, in `search`: sources that search by place use it,
    unless the entry names its own (`search`, `location` or ITJobs `locations`).
    `sources` (the config's): the SmartRecruiters search leaves out the companies followed on their own."""
    places = search.get("locations_primary") or (search.get("locations") or [])[:1]
    defaults = {
        "workday": {"search": places},
        "successfactors": {"location": places},
        "workable": {"location": places},
        "iefp": {"location": places},
        # the companies followed on SmartRecruiters: their jobs in your country
        "smartrecruiters": {"country": countries.code_of(search)},
        # Sapo Emprego searches by district: the place names of the area that are districts
        "sapo": {"location_names": search.get("locations") or []},
        "smartrecruiters_search": {"keyword": places,
                                   "skip": [e.get("company", "") for e in (sources or {}).get("smartrecruiters") or []]},
        # ITJobs also searches the words of your levels and your roles, and reads every professional
        # internship while Internship is one of your levels
        "itjobs": {"location_names": search.get("locations") or [], "level_queries": levels.queries(search),
                   "professional_internships": "internship" in levels.chosen(search)},
    }
    return {**defaults.get(kind, {}), **entry}


def source_label(kind: str, entry: dict) -> str:
    field = LABEL_FIELD.get(kind)
    if field is None:
        return kind
    value = entry.get(field)
    if kind == "workday" and not value:
        value = workday.parse_board(entry["url"], entry.get("tenant"))[2]
    return f"{kind}:{value}"


__all__ = ["FETCHERS", "PARTIAL", "REQUIRED_FIELDS", "SourceSkipped", "make_client", "source_label", "with_area"]
