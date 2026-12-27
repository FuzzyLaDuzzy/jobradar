"""Fetch every configured source, filter, score and store the results."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable

import httpx

from . import countries, gemini, replies, scoring, search, watch
from .db import Database
from .filters import evaluate, quick_reject
from .models import Job
from .sources import FETCHERS, PARTIAL, SourceSkipped, make_client, source_label, with_area

log = logging.getLogger("jobradar")
FETCH_THREADS = 8  # platforms read at the same time


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fetch_all(cfg: dict, client, fetchers: dict[str, Callable], prefilter, on_progress=None) -> list[tuple]:
    """(kind, entry, started, finished, jobs or the exception) for every source, in the config's order.
    The platforms are read at the same time, but the sources of one platform still one after the other:
    no site gets more requests at once than before (Lever's 1 a second, say)."""
    search = cfg.get("search") or {}
    off = countries.off_sources(countries.code_of(search))  # Portugal's job boards, in another country
    groups = [(kind, fetchers[kind], entries or []) for kind, entries in (cfg.get("sources") or {}).items()
              if kind in fetchers and kind not in off]
    # on_progress({"sources": [...], "done": [...]}): at the start and as each source is read (the progress bar)
    labels = [source_label(kind, entry) for kind, _, entries in groups for entry in entries]
    done: list[str] = []
    lock = threading.Lock()
    if on_progress:
        on_progress({"sources": labels, "done": []})

    def read(group):
        kind, fetch, entries = group
        results = []
        for entry in entries:
            started = _now()
            try:
                jobs = fetch(client, with_area(kind, entry, search, cfg.get("sources")), prefilter=prefilter)
            except Exception as exc:  # judged with the others, below
                jobs = exc
            results.append((kind, entry, started, _now(), jobs))
            with lock:
                done.append(source_label(kind, entry))
                if on_progress:
                    on_progress({"sources": labels, "done": list(done)})
        return results

    with ThreadPoolExecutor(max_workers=FETCH_THREADS) as pool:
        return [result for group in pool.map(read, groups) for result in group]


def run_refresh(
    cfg: dict,
    db: Database,
    client: httpx.Client | None = None,
    fetchers: dict[str, Callable] | None = None,
    llm_client=None,
    score: bool = True,
    on_progress=None,
) -> list[dict]:
    """score=False: leave the AI scoring to the caller (the app does it after answering: score_new).
    on_progress: called with the sources and the ones read so far, as they finish (_fetch_all)."""
    fetchers = fetchers or FETCHERS
    search = cfg.get("search") or {}
    own_client = client is None
    client = client or make_client()
    summaries: list[dict] = []

    def prefilter(job: Job) -> bool:
        return quick_reject(job, search) is None

    # the watched pages are read after the sources: one more step in the progress bar, done only once they're read
    watching = ["watch"] if on_progress and db.watched_pages() else []
    last: dict = {"sources": [], "done": []}

    def progress(state: dict) -> None:
        last.update(state)
        on_progress({"sources": state["sources"] + watching, "done": list(state["done"])})

    try:
        for kind, entry, started, finished, jobs in _fetch_all(cfg, client, fetchers, prefilter,
                                                                 progress if on_progress else None):
            label = source_label(kind, entry)
            summary = dict(source=label, started_at=started, fetched=0, kept=0, new=0)
            if isinstance(jobs, SourceSkipped):
                summary.update(status="skipped", message=str(jobs))
            elif isinstance(jobs, (RuntimeError, httpx.HTTPError)):  # API said no, network down
                log.warning("Fonte %s falhou: %s", label, jobs)
                summary.update(status="error", message=str(jobs))
            elif isinstance(jobs, Exception):  # unexpected: API format changed, bug...
                log.error("Fonte %s falhou", label, exc_info=jobs)
                summary.update(status="error", message=f"{type(jobs).__name__}: {jobs}")
            else:
                now = _now()
                for job in jobs:  # sources without logos use the one in config.yaml
                    job.logo = job.logo or entry.get("logo", "")
                summary["fetched"] = len(jobs)
                kept: set[str] = set()
                new: set[str] = set()
                cut: list[tuple[Job, str]] = []  # shown in the ✂ tab, to catch good jobs cut by mistake
                for job in jobs:
                    keep, reason, flags = evaluate(job, search)
                    if not keep:
                        cut.append((job, reason or ""))
                        continue
                    kw, reasons = scoring.keyword_score(job, cfg, flags)
                    kept.add(job.uid)
                    if db.upsert(job, kw, reasons, flags, now):
                        new.add(job.uid)
                summary["kept"] = len(kept)
                fetched = {j.uid for j in jobs}
                db.mark_gone(label, fetched, keep_tracked=kind in PARTIAL)
                # a repost of a job you acted on isn't new: it keeps your status (after mark_gone: the old one is gone)
                summary["new"] = len(new) - db.carry_over(label, new)
                db.mark_unmatched(label, fetched, kept)
                db.replace_cut(label, cut, now)
                summary.update(status="ok", message="")
            summary["finished_at"] = finished
            db.add_run(**summary)
            summaries.append(summary)
        try:  # the careers pages being watched (watch.py), with the same client, before it closes
            watch.check_pages(db, cfg, client, _now())
        except Exception:  # never let them break a search
            log.exception("Falhou a leitura das páginas vigiadas")
        try:  # the replies to your applications, when Gmail is connected (replies.py)
            replies.check(db)
        except SourceSkipped:
            pass
        except RuntimeError as exc:  # already in the 📬 tab
            log.warning("As respostas ficam para a próxima procura: %s", exc)
        except Exception:
            log.exception("Falhou a leitura das respostas")
        if watching:
            on_progress({"sources": last["sources"] + watching, "done": list(last["done"]) + watching})
    finally:
        if own_client:
            client.close()

    if score and (scoring.llm_available(cfg) or llm_client is not None):
        score_new(cfg, db, llm_client)
    return summaries


def score_new(cfg: dict, db: Database, llm_client=None) -> None:
    """The AI's score for the jobs that don't have one yet (up to max_jobs_per_refresh), and then what Bliss needs
    to search the ads by meaning."""
    limit = int(((cfg.get("scoring") or {}).get("llm") or {}).get("max_jobs_per_refresh", 40))
    examples = db.decision_examples()  # your choices so far: jobs like the ones you applied to score higher
    for row in db.unscored(limit):
        job = Job(
            source=row["source"],
            external_id=row["external_id"],
            company=row["company"],
            title=row["title"],
            location=row["location"],
            url=row["url"],
            description=row["description"] or "",
            contract=row["contract"] or "",
            experience=row["experience"] or "",
            work_model=row["work_model"] or "",
        )
        try:
            result = scoring.llm_score(job, cfg, llm_client, examples)
        except gemini.GeminiError as exc:  # busy or over the free quota: the rest wait for the next search
            log.warning("A avaliação da IA fica para a próxima procura: %s", exc)
            break
        except Exception:  # never let the LLM break a refresh
            log.exception("LLM scoring failed for %s", row["uid"])
            break
        if result:
            db.set_llm(row["uid"], *result)
    try:
        search.index(db, cfg, llm_client)
    except Exception:  # Bliss still searches by the words
        log.exception("A preparação da pesquisa por significado falhou")
