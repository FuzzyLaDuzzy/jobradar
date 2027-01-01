from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import countries
from .filters import excluded_company
from .i18n import t
from .models import Job
from .sources import PARTIAL as ALERTS  # linkedin_alerts, indeed_alerts
from .text import company_key, normalize

STATUSES = ("nova", "guardada", "candidatei", "entrevista", "oferta", "rejeitada", "descartada")
# the statuses of a job you applied to: "Applications" tab, and the date you applied stays
APPLIED = ("candidatei", "entrevista", "oferta", "rejeitada")
_TRACKED = ("guardada",) + APPLIED  # listed even when they no longer pass the filters
# why you discarded a job (one tap, or nothing), and what the AI reads (decision_examples)
DISCARD_REASONS = {"anos": "asks for too many years of experience", "tipo": "wrong kind of work",
                   "empresa": "not this company", "salario": "the pay is too low", "local": "not in this place"}
# days without a good reading of a source before its jobs say so: in 58 days of searches, the passing failures lasted
# 1.3 days at most, and the browser checks (Accenture, Aptiv) up to weeks
UNREAD_DAYS = 2


# job boards and agencies that repost companies' jobs: the company's own posting is the one kept
AGGREGATORS = {"itjobs", "landingjobs", "netempregos", "sapo", "randstad", "sysmatch", "workable", "workinbraga", "smartrecruiters_search"} | ALERTS


_GENDER_RE = re.compile(r"\((?:[mfhxd]\s*/\s*)+[a-z]+\.?\)")  # (m/f), (f/m/x), (f/m/div.), (h/m)


# Companies that publish each other's jobs under one name (company_key without spaces): Sapo Emprego lists the
# Balanças Marques and SDILAB jobs under their group, Grupo JPM, which their own page names apart.
def _employer(name: str) -> str:
    return company_key(name).replace(" ", "")


_SAME_EMPLOYER = {_employer(company): _employer(group) for group, companies in
                  {"Grupo JPM": ["Balanças Marques", "SDILAB"]}.items() for company in companies}


def duplicate_key(job: dict) -> str | None:
    """Same company and same title = the same job on two sites (often the company's page and ITJobs).
    The company is compared without spaces ("iU Talent" is "IUTalent") and as its group (_SAME_EMPLOYER).
    The title is compared without "(m/f)", "Ref ...", punctuation, or the job's own place and "hybrid" at the end;
    other brackets count, so "Developer (Java)" and "Developer (Python)" stay two jobs."""
    company = _employer(job.get("company"))
    company = _SAME_EMPLOYER.get(company, company)
    title = _GENDER_RE.sub(" ", re.sub(r"\bref\b.*$", " ", normalize(job.get("title"))))
    words = re.findall(r"[a-z0-9+#]+", title)
    place = {"hybrid", "hibrido", *re.findall(r"[a-z0-9]+", normalize(job.get("location")))}
    while words and words[-1] in place:  # "Cybersecurity Specialist - Braga", "(Hybrid @ Braga)" in Braga
        words.pop()
    return f"{company}|{' '.join(words)}" if company and words else None


def _is_copy(a: dict, b: dict) -> bool:
    """Two postings with one duplicate_key are the same job on two sites. On one site they are two jobs (two teams),
    but an alert repeats a job under another number: "Braga", "Braga, Portugal" or "Braga e Região" on LinkedIn."""
    def city(job: dict) -> str:
        return normalize(job.get("location")).split(",")[0].removesuffix(" e regiao")
    return a["source"] != b["source"] or a["source"] in ALERTS and city(a) == city(b)


def merge_duplicates(jobs: list[dict], unread: dict[str, str] | None = None) -> list[dict]:
    """One card per job: the copy you acted on (status or notes), else an active one, else the company's
    own posting, else the best score. The copies from other sites go in `also_on` (source and link).
    unread (Database.unread_since): an open job that only those sources list gets `unconfirmed`, since when."""
    unread = unread or {}
    groups: dict[str, list[dict]] = {}
    for job in jobs:
        key = duplicate_key(job)
        if key:
            groups.setdefault(key, []).append(job)

    def rank(job: dict):
        return (job["status"] != "nova" or bool(job.get("notes")), job["active"],
                job["source"].split(":")[0] not in AGGREGATORS, job.get("score") or 0)

    primary = {key: max(group, key=rank) for key, group in groups.items()}
    merged = []
    for job in jobs:
        key = duplicate_key(job)
        card = primary.get(key)
        if card is not None and card is not job and _is_copy(card, job):
            continue  # a copy on another site: a link on the card
        others = sorted(groups.get(key, []), key=lambda j: not j["active"]) if card is job else []  # the open ones first
        job["also_on"] = [{"source": j["source"], "url": j["url"]} for i, j in enumerate(others) if j["source"] != job["source"]
                          and not any(o["source"] == j["source"] and _is_copy(o, j) for o in others[:i])]  # a repeated alert: one link
        open_on = [j["source"] for j in [job, *others] if j["active"]]
        job["unconfirmed"] = (max(unread[s] for s in open_on)
                              if job["active"] and all(s in unread for s in open_on) else None)
        # the same company posting the same job twice: the new one says you already applied to its twin
        twin = max((j for j in groups.get(key, []) if j is not job and j["status"] in APPLIED),
                   key=lambda j: j.get("applied_at") or "", default=None)
        job["applied_twin"] = ({"status": twin["status"], "applied_at": twin.get("applied_at") or ""}
                               if twin and job["status"] not in APPLIED else None)
        merged.append(job)
    return merged


def web_link(url: str | None) -> str:
    """Only http(s) links reach the page: a javascript: link from a feed would run when clicked."""
    url = (url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    uid TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    company TEXT,
    title TEXT,
    location TEXT,
    url TEXT,
    posted_at TEXT,
    description TEXT,
    contract TEXT,
    experience TEXT,
    work_model TEXT,
    logo TEXT,
    kw_score INTEGER DEFAULT 0,
    llm_score INTEGER,
    llm_reason TEXT,
    score INTEGER DEFAULT 0,
    reasons TEXT DEFAULT '[]',
    flags TEXT DEFAULT '{}',
    status TEXT DEFAULT 'nova',
    notes TEXT DEFAULT '',
    first_seen TEXT,
    last_seen TEXT,
    active INTEGER DEFAULT 1,
    matches INTEGER DEFAULT 1
);
-- the jobs the filters cut in the last search of each source, with the reason (the ✂ tab)
CREATE TABLE IF NOT EXISTS cut (
    uid TEXT PRIMARY KEY,
    source TEXT,
    company TEXT,
    title TEXT,
    location TEXT,
    url TEXT,
    posted_at TEXT,
    reason TEXT,
    seen TEXT
);
-- careers pages of companies without a job platform (watch.py): their last text and their last change
CREATE TABLE IF NOT EXISTS watched_pages (
    url TEXT PRIMARY KEY,
    name TEXT,
    lines TEXT,
    checked_at TEXT,
    changed_at TEXT,
    added TEXT,
    relevant INTEGER DEFAULT 0,
    error TEXT DEFAULT ''
);
-- the emails about your applications (replies.py): id and thread are Gmail's. sure: it joined the conversation of
-- job_uid; otherwise it waits for you. ignored: you left it out (kept without its text, so it doesn't come back)
CREATE TABLE IF NOT EXISTS replies (
    id TEXT PRIMARY KEY,
    thread TEXT,
    job_uid TEXT,
    sure INTEGER DEFAULT 0,
    ignored INTEGER DEFAULT 0,
    seen INTEGER DEFAULT 0,
    direction TEXT,
    sender TEXT,
    name TEXT,
    subject TEXT,
    text TEXT,
    kind TEXT,
    sent_at TEXT,
    found_at TEXT
);
-- the passages of the ads as vectors (search.py), by the hash of the model and the text
CREATE TABLE IF NOT EXISTS embeddings (
    hash TEXT PRIMARY KEY,
    vector BLOB
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    started_at TEXT,
    finished_at TEXT,
    fetched INTEGER DEFAULT 0,
    kept INTEGER DEFAULT 0,
    new INTEGER DEFAULT 0,
    status TEXT,
    message TEXT
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str = "jobradar.db"):
        self.path = str(path)
        self._lock = threading.Lock()
        # no statement cache: two requests running the same SELECT at once would share one prepared statement, and
        # one could get the other's job, or none
        self.conn = sqlite3.connect(self.path, check_same_thread=False, cached_statements=0)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(jobs)")}
        for name, kind in (("matches", "INTEGER DEFAULT 1"), ("logo", "TEXT"), ("applied_at", "TEXT"), ("saved_at", "TEXT"),
                           ("interviewed_at", "TEXT"), ("discard_reason", "TEXT")):
            if name not in columns:  # databases created by older versions
                self.conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {kind}")
                if name == "saved_at":  # the real date is unknown: the ones saved by then count from now
                    self.conn.execute("UPDATE jobs SET saved_at = ? WHERE status = 'guardada'", (_now(),))
                elif name == "interviewed_at":
                    self.conn.execute("UPDATE jobs SET interviewed_at = ? WHERE status IN ('entrevista', 'oferta')", (_now(),))
        self.conn.commit()

    # --- jobs -------------------------------------------------------------
    def upsert(self, job: Job, kw_score: int, reasons: list[str], flags: dict, now: str) -> bool:
        """Insert or refresh a job. Keeps status/notes/LLM score. Returns True if new."""
        with self._lock:
            row = self.conn.execute(
                "SELECT llm_score FROM jobs WHERE uid = ?", (job.uid,)
            ).fetchone()
            fields = dict(
                source=job.source,
                external_id=job.external_id,
                company=job.company,
                title=job.title,
                location=job.location,
                url=web_link(job.url),
                posted_at=job.posted_at,
                description=job.description,
                contract=job.contract,
                experience=job.experience,
                work_model=job.work_model,
                logo=web_link(job.logo),
                kw_score=kw_score,
                reasons=json.dumps(reasons, ensure_ascii=False),
                flags=json.dumps(flags),
                last_seen=now,
                active=1,
                matches=1,
            )
            if row is None:
                fields.update(uid=job.uid, first_seen=now, score=kw_score, status="nova")
                cols = ", ".join(fields)
                marks = ", ".join("?" for _ in fields)
                self.conn.execute(
                    f"INSERT INTO jobs ({cols}) VALUES ({marks})", tuple(fields.values())
                )
            else:
                from .scoring import combine

                fields["score"] = combine(kw_score, row["llm_score"])
                sets = ", ".join(f"{k} = ?" for k in fields)
                self.conn.execute(
                    f"UPDATE jobs SET {sets} WHERE uid = ?", (*fields.values(), job.uid)
                )
            self.conn.commit()
            return row is None

    def carry_over(self, source: str, new_uids: set[str]) -> int:
        """A job reposted under a new id: if the old one is gone from the same source, your status, notes and
        application date move to the new one, so a job you applied to doesn't come back as new. Two postings
        that are both still published stay two jobs, as in merge_duplicates."""
        if not new_uids:
            return 0
        with self._lock:
            old = [dict(r) for r in self.conn.execute(
                "SELECT uid, company, title, location, status, notes, applied_at, saved_at, interviewed_at, discard_reason FROM jobs "
                "WHERE source = ? AND active = 0 AND (status != 'nova' OR notes != '') ORDER BY last_seen DESC",
                (source,))]
            moved = 0
            for uid in new_uids:
                new = self.conn.execute("SELECT company, title, location, flags FROM jobs WHERE uid = ?", (uid,)).fetchone()
                key = duplicate_key(dict(new)) if new else None
                match = next((o for o in old if key and duplicate_key(o) == key), None)
                if match is None:
                    continue
                old.remove(match)
                flags = json.loads(new["flags"] or "{}") | {"reposted": True}
                self.conn.execute("UPDATE jobs SET status = ?, notes = ?, applied_at = ?, saved_at = ?, interviewed_at = ?, "
                                  "discard_reason = ?, flags = ? WHERE uid = ?",
                                  (match["status"], match["notes"], match["applied_at"], match["saved_at"],
                                   match["interviewed_at"], match["discard_reason"], json.dumps(flags), uid))
                # the old copy is closed and out of the list: everything you had on it is on the new one now
                self.conn.execute("UPDATE jobs SET status = 'nova', notes = '', applied_at = NULL, saved_at = NULL, "
                                  "interviewed_at = NULL, discard_reason = NULL, matches = 0 WHERE uid = ?", (match["uid"],))
                self.conn.execute("UPDATE replies SET job_uid = ? WHERE job_uid = ?", (uid, match["uid"]))
                moved += 1
            self.conn.commit()
        return moved

    def mark_gone(self, source: str, seen_uids: set[str], keep_tracked: bool = False) -> int:
        """Jobs from `source` that no longer appear are marked inactive (closed). keep_tracked: a source that lists
        only some open jobs (the alerts by email): the ones you saved or applied to stay."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT uid, status FROM jobs WHERE source = ? AND active = 1", (source,)
            ).fetchall()
            gone = [r["uid"] for r in rows
                    if r["uid"] not in seen_uids and not (keep_tracked and r["status"] in _TRACKED)]
            self.conn.executemany("UPDATE jobs SET active = 0 WHERE uid = ?", [(u,) for u in gone])
            self.conn.commit()
            return len(gone)

    def mark_unmatched(self, source: str, fetched: set[str], kept: set[str]) -> int:
        """Jobs still published but that no longer pass the filters (e.g. after
        changing the locations) are hidden instead of lingering in the list."""
        dropped = [(uid,) for uid in fetched - kept]
        with self._lock:
            self.conn.executemany(
                "UPDATE jobs SET matches = 0 WHERE uid = ? AND source = ?",
                [(uid, source) for (uid,) in dropped],
            )
            self.conn.commit()
        return len(dropped)

    def set_llm(self, uid: str, llm_score: int, reason: str) -> None:
        from .scoring import combine

        with self._lock:
            row = self.conn.execute("SELECT kw_score FROM jobs WHERE uid = ?", (uid,)).fetchone()
            if row is None:
                return
            self.conn.execute(
                "UPDATE jobs SET llm_score = ?, llm_reason = ?, score = ? WHERE uid = ?",
                (llm_score, reason, combine(row["kw_score"], llm_score), uid),
            )
            self.conn.commit()

    def new_since(self, since: str, min_score: int = 0) -> list[dict]:
        """Jobs first seen at or after `since` (a refresh's start) that pass the filters, best first."""
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE first_seen >= ? AND score >= ? AND matches = 1 AND active = 1 ORDER BY score DESC",
            (since, min_score),
        ).fetchall()
        return merge_duplicates([_row_to_dict(r) for r in rows if r["source"] != "email"])  # you applied there long ago

    def unscored(self, limit: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM jobs WHERE llm_score IS NULL AND active = 1 AND status != 'descartada' "
            "AND source != 'email' "  # what your emails say never goes to the AI
            "ORDER BY kw_score DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def update(self, uid: str, status: str | None = None, notes: str | None = None, title: str | None = None,
               applied_at: str | None = None, reason: str | None = None) -> dict | None:
        """reason: why it was discarded, one of DISCARD_REASONS; "" takes it back."""
        if status is not None and status not in STATUSES:
            raise ValueError(f"Estado inválido: {status}")
        if reason and reason not in DISCARD_REASONS:
            raise ValueError(f"Motivo inválido: {reason}")
        with self._lock:
            if status is not None:
                self.conn.execute("UPDATE jobs SET status = ? WHERE uid = ?", (status, uid))
            if status in APPLIED:  # the first click is the date you applied; interview, offer... keep it
                self.conn.execute("UPDATE jobs SET applied_at = COALESCE(applied_at, ?) WHERE uid = ?",
                                  (applied_at or _now(), uid))
            elif status in ("nova", "guardada"):  # un-applied; a later rejection (descartada) keeps the date
                self.conn.execute("UPDATE jobs SET applied_at = NULL WHERE uid = ?", (uid,))
            if status in ("entrevista", "oferta"):  # a rejection later on keeps it: 📈 counts how far each one got
                self.conn.execute("UPDATE jobs SET interviewed_at = COALESCE(interviewed_at, ?) WHERE uid = ?", (_now(), uid))
            elif status in ("nova", "guardada", "candidatei"):
                self.conn.execute("UPDATE jobs SET interviewed_at = NULL WHERE uid = ?", (uid,))
            if status == "guardada":
                self.conn.execute("UPDATE jobs SET saved_at = COALESCE(saved_at, ?) WHERE uid = ?", (_now(), uid))
            elif status == "nova":
                self.conn.execute("UPDATE jobs SET saved_at = NULL WHERE uid = ?", (uid,))
            if status not in (None, "descartada"):
                self.conn.execute("UPDATE jobs SET discard_reason = NULL WHERE uid = ?", (uid,))
            if reason is not None:
                self.conn.execute("UPDATE jobs SET discard_reason = ? WHERE uid = ? AND status = 'descartada'",
                                  (reason or None, uid))
            if notes is not None:
                self.conn.execute("UPDATE jobs SET notes = ? WHERE uid = ?", (notes, uid))
            if title is not None:
                self.conn.execute("UPDATE jobs SET title = ? WHERE uid = ?", (title, uid))
            self.conn.commit()
        return self.get(uid)

    def backup(self, folder: Path | str, keep: int = 7) -> Path:
        """Today's copy of the database (your states and notes exist nowhere else), keeping the last `keep` days.

        SQLite's backup API copies a consistent snapshot even while the app is writing."""
        folder = Path(folder)
        folder.mkdir(exist_ok=True)
        target = folder / f"jobradar-{date.today().isoformat()}.db"
        copy = sqlite3.connect(target)
        try:
            with self._lock:
                self.conn.backup(copy)
        finally:
            copy.close()
        for old in sorted(folder.glob("jobradar-*.db"))[:-keep]:
            old.unlink()
        return target

    def get(self, uid: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE uid = ?", (uid,)).fetchone()
        return _row_to_dict(row) if row else None

    def _listed(self) -> list[dict]:
        """Jobs that pass the current filters, plus any you saved or applied to."""
        rows = self.conn.execute(
            f"SELECT * FROM jobs WHERE matches = 1 OR status IN ({', '.join(repr(s) for s in _TRACKED)}) "
            "ORDER BY score DESC, posted_at DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def all_jobs(self, search: dict | None = None) -> list[dict]:
        """The jobs to list. A Portuguese job board's ones leave the lists in another country (the source is
        switched off there) unless saved or applied to, and come back with Portugal: nothing changes in the base.
        The same for the companies excluded in `search` (the config's): they leave without waiting for a search."""
        off = countries.off_sources(countries.current)
        names = (search or {}).get("exclude_companies") or []
        return merge_duplicates([j for j in self._listed() if j["status"] in _TRACKED or (
            j["source"].split(":")[0] not in off and not excluded_company(j["company"], names))], self.unread_since())

    def copies(self, uid: str) -> list[str]:
        """The other copies of a job (see _is_copy), so a status or note reaches all."""
        job = self.get(uid)
        key = duplicate_key(job) if job else None
        return [j["uid"] for j in self._listed()
                if key and j["uid"] != uid and duplicate_key(j) == key and _is_copy(j, job)]

    def decision_examples(self, limit: int = 8) -> dict:
        """Your latest choices, for the AI score: jobs you applied to or saved, and jobs you discarded: first the
        ones that say why, with the reason ahead of the title (decisions_text cuts a long line at the end)."""
        def line(job: sqlite3.Row) -> str:
            why = DISCARD_REASONS.get(job["discard_reason"])
            return (f"[{why}] " if why else "") + job["title"] + (f" ({job['company']})" if job["company"] else "")

        def titles(statuses: tuple[str, ...]) -> list[str]:
            marks = ", ".join("?" for _ in statuses)
            rows = self.conn.execute(
                f"SELECT title, company, discard_reason FROM jobs WHERE status IN ({marks}) AND source != 'email' "
                "ORDER BY discard_reason IS NULL, COALESCE(applied_at, last_seen) DESC LIMIT ?", (*statuses, limit)).fetchall()
            return [line(r) for r in rows]

        return {"liked": titles(_TRACKED), "disliked": titles(("descartada",))}

    def acted_on(self) -> list[dict]:
        """The jobs you did something with: applied, saved, discarded, or wrote notes about (the CSV export)."""
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE status != 'nova' OR notes != '' "
            "ORDER BY applied_at IS NULL, applied_at DESC, status, score DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # --- cut by the filters -------------------------------------------------
    def replace_cut(self, source: str, cut: list[tuple[Job, str]], now: str) -> None:
        """What one source's search cut, and why: replaces that source's earlier list."""
        with self._lock:
            self.conn.execute("DELETE FROM cut WHERE source = ?", (source,))
            self.conn.executemany(
                "INSERT OR REPLACE INTO cut (uid, source, company, title, location, url, posted_at, reason, seen) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(job.uid, source, job.company, job.title, job.location, web_link(job.url), job.posted_at, reason, now)
                 for job, reason in cut])
            self.conn.commit()

    # --- watched pages --------------------------------------------------------------------------------------

    def watched_pages(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM watched_pages ORDER BY name COLLATE NOCASE").fetchall()
        return [dict(r, lines=json.loads(r["lines"] or "[]"), added=json.loads(r["added"] or "[]"),
                     relevant=bool(r["relevant"])) for r in rows]

    def pages_changed_since(self, since: str) -> list[str]:
        """The watched pages with a change that matters at or after `since` (a refresh's start)."""
        rows = self.conn.execute("SELECT name FROM watched_pages WHERE relevant = 1 AND changed_at >= ? "
                                 "ORDER BY name COLLATE NOCASE", (since,)).fetchall()
        return [r["name"] for r in rows]

    def add_watched(self, name: str, url: str) -> dict:
        """The page, added unless it's watched already (the same address with or without a final "/")."""
        with self._lock:
            row = self.conn.execute("SELECT url FROM watched_pages WHERE rtrim(url, '/') = rtrim(?, '/')",
                                    (url,)).fetchone()
            if row is None:
                self.conn.execute("INSERT INTO watched_pages (url, name) VALUES (?, ?)", (url, name))
                self.conn.commit()
            url = row["url"] if row else url
        page = next(p for p in self.watched_pages() if p["url"] == url)
        page["created"] = row is None  # False: it was watched already
        return page

    def remove_watched(self, url: str) -> bool:
        with self._lock:
            gone = self.conn.execute("DELETE FROM watched_pages WHERE url = ?", (url,)).rowcount
            self.conn.commit()
        return bool(gone)

    def save_page(self, url: str, *, checked_at: str, error: str = "", lines: list[str] | None = None,
                  added: list[str] | None = None, relevant: bool | None = None, changed_at: str | None = None) -> None:
        """Only the fields given change; error="" clears the last error."""
        fields = {"checked_at": checked_at, "error": error, "changed_at": changed_at, "relevant": relevant,
                  "lines": None if lines is None else json.dumps(lines, ensure_ascii=False),
                  "added": None if added is None else json.dumps(added, ensure_ascii=False)}
        fields = {k: (int(v) if isinstance(v, bool) else v) for k, v in fields.items() if v is not None}
        with self._lock:
            self.conn.execute(f"UPDATE watched_pages SET {', '.join(f'{k} = ?' for k in fields)} WHERE url = ?",
                              [*fields.values(), url])
            self.conn.commit()

    def cut_jobs(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM cut ORDER BY reason LIKE 'fora da área%', title").fetchall()
        return [dict(r) for r in rows]

    # --- replies to your applications (replies.py) -------------------------
    def replies(self) -> list[dict]:
        """The emails kept, oldest first, without the ones you left out."""
        rows = self.conn.execute("SELECT * FROM replies WHERE ignored = 0 ORDER BY sent_at, id").fetchall()
        return [dict(r, sure=bool(r["sure"]), seen=bool(r["seen"])) for r in rows]

    def reply_ids(self) -> set[str]:
        return {r["id"] for r in self.conn.execute("SELECT id FROM replies")}


    def add_reply(self, mail: dict) -> bool:
        """True if it's new (the scheduled search and the app may read the same email at once)."""
        mail = {**mail, "found_at": _now()}
        with self._lock:
            added = self.conn.execute(f"INSERT OR IGNORE INTO replies ({', '.join(mail)}) "
                                      f"VALUES ({', '.join('?' for _ in mail)})", tuple(mail.values())).rowcount
            self.conn.commit()
        return bool(added)

    def set_reply(self, reply_id: str, job_uid: str | None = None, kind: str | None = None,
                  ignored: bool = False) -> bool:
        """What you corrected in an email. job_uid: that job's conversation, with the unsure emails of its thread.
        ignored: out of the lists, and its text out of the base."""
        with self._lock:
            row = self.conn.execute("SELECT thread FROM replies WHERE id = ?", (reply_id,)).fetchone()
            if row is None:
                return False
            if job_uid is not None:
                self.conn.execute("UPDATE replies SET job_uid = ?, sure = 1 WHERE id = ? OR (thread = ? AND sure = 0)",
                                  (job_uid, reply_id, row["thread"]))
            if kind is not None:
                self.conn.execute("UPDATE replies SET kind = ? WHERE id = ?", (kind, reply_id))
            if ignored:
                self.conn.execute("UPDATE replies SET ignored = 1, text = '', subject = '' WHERE id = ?", (reply_id,))
            # an application only those emails told of leaves with the last of them
            self.conn.execute("UPDATE jobs SET status = 'descartada' WHERE source = 'email' AND uid NOT IN "
                              "(SELECT job_uid FROM replies WHERE sure = 1 AND ignored = 0)")
            self.conn.commit()
        return True

    def see_replies(self, job_uid: str) -> None:
        with self._lock:
            self.conn.execute("UPDATE replies SET seen = 1 WHERE job_uid = ? AND sure = 1", (job_uid,))
            self.conn.commit()

    # --- runs -------------------------------------------------------------
    def vectors(self) -> dict[str, bytes]:
        return {r["hash"]: r["vector"] for r in self.conn.execute("SELECT hash, vector FROM embeddings").fetchall()}

    def save_vectors(self, vectors: dict[str, bytes]) -> None:
        with self._lock:
            self.conn.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?)", vectors.items())
            self.conn.commit()

    def forget_vectors(self, hashes: set[str]) -> None:
        with self._lock:
            self.conn.executemany("DELETE FROM embeddings WHERE hash = ?", [(h,) for h in hashes])
            self.conn.commit()

    def last_run(self, source: str, ok: bool = False) -> dict | None:
        """The last run of one source (ok: the last that went well)."""
        row = self.conn.execute(f"SELECT * FROM runs WHERE source = ? {'AND status = ?' if ok else ''} "
                                "ORDER BY id DESC LIMIT 1", (source, "ok") if ok else (source,)).fetchone()
        return dict(row) if row else None

    def add_run(self, **run) -> None:
        with self._lock:
            cols = ", ".join(run)
            marks = ", ".join("?" for _ in run)
            self.conn.execute(f"INSERT INTO runs ({cols}) VALUES ({marks})", tuple(run.values()))
            self.conn.commit()

    def unread_since(self) -> dict[str, str]:
        """The sources the searches stopped reading (an error every time, or taken out of the config) and their last
        good reading: nobody knows if their jobs are still open. It counts back from the last search that read
        something and not from today, so a week with the computer off says nothing."""
        read = {r["source"]: r["at"] for r in self.conn.execute(
            "SELECT source, MAX(finished_at) AS at FROM runs WHERE status = 'ok' AND source != 'replies' GROUP BY source")}
        if not read:
            return {}
        limit = datetime.fromisoformat(max(read.values())) - timedelta(days=UNREAD_DAYS)
        return {source: at for source, at in read.items() if datetime.fromisoformat(at) < limit}

    def source_health(self, sources: set[str] | None = None, window: int = 3) -> list[dict]:
        """Sources that look broken, from their last `window` searches: an error every time, nothing read after
        having read jobs before, or nothing read ever. A site that changes its pages fails like this, quietly.
        `sources`: the ones still in the config (the others' old runs don't count)."""
        runs: dict[str, list[sqlite3.Row]] = {}
        for row in self.conn.execute("SELECT source, status, fetched, message FROM runs ORDER BY id DESC"):
            runs.setdefault(row["source"], []).append(row)
        problems = []
        for source, history in sorted(runs.items()):
            last = history[:window]
            if (sources is not None and source not in sources) or len(last) < window:
                continue
            before = max((r["fetched"] or 0 for r in history[window:]), default=0)
            if all(r["status"] == "error" for r in last):
                problems.append({"source": source, "kind": "error", "runs": window, "message": last[0]["message"] or ""})
            elif all(r["status"] == "ok" and not r["fetched"] for r in last):
                problems.append({"source": source, "kind": "empty" if before else "never",
                                 "runs": window if before else len(history), "before": before})
        return problems

    def last_runs(self, sources: set[str] | None = None) -> list[dict]:
        """The last search of each source. `sources`: the ones still in the config (a source taken out stops showing)."""
        rows = self.conn.execute(
            "SELECT * FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY source) "
            "ORDER BY source"
        ).fetchall()
        return [dict(r) for r in rows if sources is None or r["source"] in sources]


def _row_to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["reasons"] = json.loads(data.get("reasons") or "[]")
    data["flags"] = json.loads(data.get("flags") or "{}")
    data["active"] = bool(data.get("active"))
    data["untitled"] = data.get("source") == "email" and not data.get("title")
    if data["untitled"]:
        data["title"] = t("(o email não diz a vaga)")
    return data
