from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import logging
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config as config_mod
from . import bliss, countries, discover, gemini, i18n, levels, link, message, practice, profile, replies, salary, scoring, skills, watch
from .i18n import t
from .db import APPLIED, DISCARD_REASONS, STATUSES, Database
from .filters import reason_label
from .models import Job
from .text import normalize
from .refresh import run_refresh, score_new
from .sources import SourceSkipped, labels_in_use, make_client

STATIC = Path(__file__).parent / "static"
# The names JobRadar answers to. A site whose domain is pointed at 127.0.0.1 (DNS rebinding)
# arrives with its own name in the Host header and is turned away.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
TOKEN_COOKIE = "jobradar"


class JobUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None
    reason: str | None = None  # why it was discarded (db.DISCARD_REASONS); "": taken back


class NewJob(BaseModel):
    """A job found where JobRadar can't look (e.g. LinkedIn), added by hand."""

    title: str = Field(min_length=1, max_length=200)
    company: str = Field("", max_length=200)
    url: str = Field("", max_length=2000)
    location: str = Field("", max_length=200)
    notes: str = Field("", max_length=5000)
    # filled in by "Read from the link"
    description: str = Field("", max_length=20000)
    posted_at: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")

    @field_validator("title", "company", "url", "location", mode="before")
    @classmethod
    def _strip(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        # it ends up in an href: a javascript: or data: link would run when clicked
        if value and not value.lower().startswith(("http://", "https://")):
            raise ValueError(t("o link tem de começar por http:// ou https://"))
        return value


class LinkBody(BaseModel):
    url: str = Field(min_length=1, max_length=2000)

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        value = value.strip()
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError(t("o link tem de começar por http:// ou https://"))
        return value


def _salary(job: dict) -> dict | None:
    return salary.of_job(job, countries.salary_months(countries.current))


def _card(job: dict) -> dict:
    """A job as the page shows it. weak: a low score, so as a new job it waits behind a line."""
    return {**job, "salary": _salary(job), "weak": job["score"] < scoring.WEAK}


def _cell(value) -> str:
    """A spreadsheet cell: text that starts like a formula (=, +, -, @, or a tab or return before one) could run
    in Excel, so it gets a quote in front and stays text."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


class ConfigBody(BaseModel):
    yaml: str


class LanguageBody(BaseModel):
    language: str


class FilterBody(BaseModel):
    """One word more or less in a filter: from the ✂ tab, the change that would have kept a job ("stop cutting
    titles with lead", "add Lousado to the area", "look for Lead jobs too"); from Bliss, an exclusion ("stop
    showing me Randstad") and its Undo. max_years: the word is a limit of years,
    which "add" only makes tighter and "remove" puts back (0: none)."""

    action: Literal["remove", "add"]
    field: Literal["exclude_title_keywords", "exclude_keywords", "exclude_companies", "title_keywords", "locations",
                   "levels", "max_years"]
    word: str = Field(min_length=1, max_length=60)

    @field_validator("word")
    @classmethod
    def _one_line(cls, value: str) -> str:
        value = value.strip().lower()
        if not value or any(c in value for c in "\r\n"):
            raise ValueError(t("entrada inválida"))
        return value


class BlissMessage(BaseModel):
    role: Literal["user", "bliss"]
    text: str = Field(min_length=1, max_length=4000)


class BlissBody(BaseModel):
    """The conversation so far (the app sends the last ones) and, if any, the job it is about."""

    messages: list[BlissMessage] = Field(min_length=1, max_length=20)
    job: str | None = None
    auto: bool = False  # "⚡ Do it": what you ask for happens at once (with Undo), so Bliss's text says so


class VoiceBody(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


class PracticeBody(BaseModel):
    """🎤 Mock interview: the language to hold it in (none: the app's)."""

    language: Literal["pt", "en"] | None = None


class PracticeAnswer(BaseModel):
    """One answer of the mock interview, with the question it answers and what a good answer shows."""

    question: str = Field(min_length=1, max_length=400)
    about: str = Field("", max_length=300)
    answer: str = Field(min_length=1, max_length=3000)
    language: Literal["pt", "en"] | None = None


class AiBody(BaseModel):
    choice: str = Field(min_length=1, max_length=100)  # "gemini:<model>" or "anthropic"


class KeysBody(BaseModel):
    """Keys typed in the welcome screen; an empty field keeps the key already in .env."""

    ITJOBS_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GMAIL_ADDRESS: str = ""  # the job alerts by email (sources/email_alerts.py)
    GMAIL_APP_PASSWORD: str = ""

    @field_validator("GMAIL_ADDRESS", mode="before")
    @classmethod
    def _address(cls, value):
        value = value.strip() if isinstance(value, str) else value
        if value and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError(t("o endereço do Gmail não parece um email"))
        return value

    @field_validator("GMAIL_APP_PASSWORD", mode="before")
    @classmethod
    def _app_password(cls, value):
        # Google shows it in four groups ("abcd efgh ijkl mnop"): the spaces aren't part of it
        value = re.sub(r"\s", "", value) if isinstance(value, str) else value
        if value and not re.fullmatch(r"[A-Za-z]{16}", value):
            raise ValueError(t("a palavra-passe de app do Google tem 16 letras"))
        return value

    @field_validator("ITJOBS_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", mode="before")
    @classmethod
    def _plain(cls, value):
        value = value.strip() if isinstance(value, str) else value
        # each becomes one KEY=value line in .env: a space, quote or newline would break it
        if value and not re.fullmatch(r"[A-Za-z0-9_.\-]{8,300}", value):
            raise ValueError(t("a chave só pode ter letras, números, '-', '_' e '.'"))
        return value


MAX_CV_BYTES = 5 * 1024 * 1024
Level = Literal["internship", "junior", "mid", "senior", "lead"]  # levels.LEVELS (a test keeps them the same)
SHORT, LONG = 300, 5000


class ProfileBody(BaseModel):
    """The 👤 Profile screen (see profile.py for where each field goes in config.yaml)."""

    name: str = Field("", max_length=SHORT)
    signature: str = Field("", max_length=SHORT)
    summary: str = Field("", max_length=LONG)
    facts: str = Field("", max_length=LONG)
    skills: list[str] = Field(default_factory=list, max_length=200)
    focus: list[str] = Field(default_factory=list, max_length=200)
    education: list[str] = Field(default_factory=list, max_length=50)
    projects: list[str] = Field(default_factory=list, max_length=50)
    experience: list[str] = Field(default_factory=list, max_length=50)
    positions: list[str] = Field(default_factory=list, max_length=200)
    locations: list[str] = Field(default_factory=list, max_length=50)  # empty: config.validate says so
    allow_remote: bool = False
    max_years: int | None = Field(None, ge=0, le=15)  # 0: no limit; None: left as it is
    country: str | None = Field(None, max_length=8)  # None: left as it is
    roles: list[str] | None = Field(None, max_length=50)  # None: left as they are
    levels: list[Level] | None = None  # none or all of them: any level; None: left as they are

    @field_validator("skills", "focus", "education", "projects", "experience", "positions", "locations", "roles")
    @classmethod
    def _short_items(cls, items: list[str] | None) -> list[str] | None:
        if any(len(item) > SHORT for item in items or []):
            raise ValueError(t("cada item pode ter até {n} caracteres", n=SHORT))
        return items


class PageBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=2000)


class ReplyBody(BaseModel):
    """A correction to one email: whose it is, what it says, or that it isn't about an application."""

    job_uid: str | None = Field(None, max_length=300)
    kind: str | None = None
    ignored: bool = False


class TitleBody(BaseModel):
    """The job of an application whose emails never say which one it is."""

    job_uid: str = Field(max_length=300)
    title: str = Field(min_length=2, max_length=200)


class SeenBody(BaseModel):
    job_uid: str = Field(max_length=300)


class DraftBody(BaseModel):
    """Your reply to a company, for Gmail's drafts."""

    job_uid: str = Field(max_length=300)
    text: str = Field(max_length=20_000, pattern=r"\S")


class WriteBody(BaseModel):
    """What you had typed when you asked the AI to write the reply."""

    job_uid: str = Field(max_length=300)
    text: str = Field("", max_length=20_000)
    language: Literal["pt", "en"] | None = None  # by default, the email's
    rewrite: bool = False  # the "Rewrite in…" button: the same text in the other language


class CompanyBody(BaseModel):
    company: str = Field(min_length=1, max_length=200)


class SourceBody(BaseModel):
    """A company to follow, as discover.entry() made it: a platform and a few short fields."""

    kind: str
    entry: dict[str, str]

    @field_validator("entry")
    @classmethod
    def _plain(cls, entry: dict[str, str]) -> dict[str, str]:
        allowed = {"company", "name", "site", "country"}
        if not entry or set(entry) - allowed or any(not v.strip() or len(v) > 200 or "\n" in v for v in entry.values()):
            raise ValueError(t("entrada inválida"))
        return {k: v.strip() for k, v in entry.items()}


class CvBody(BaseModel):
    pdf: str = Field(max_length=MAX_CV_BYTES * 4 // 3 + 4)  # base64 of a PDF of up to 5 MB


def _same(given: str | None, token: str) -> bool:
    return hmac.compare_digest((given or "").encode(), token.encode())  # in constant time


def _claude_error(exc: Exception) -> None:
    """The Anthropic API's errors as messages for the page. Imported only with Claude: the phone app
    carries Gemini only, and importing anthropic there broke every AI button (error 500)."""
    import anthropic

    if isinstance(exc, anthropic.AuthenticationError):
        raise HTTPException(400, t("A ANTHROPIC_API_KEY foi recusada. Confirma a chave no .env.")) from exc
    if isinstance(exc, anthropic.RateLimitError):
        raise HTTPException(429, t("Demasiados pedidos à API da Anthropic. Tenta daqui a um minuto.")) from exc
    if isinstance(exc, anthropic.APIStatusError):
        raise HTTPException(502, t("A API da Anthropic respondeu com o erro {code}.", code=exc.status_code)) from exc
    if isinstance(exc, anthropic.APIConnectionError):
        raise HTTPException(502, t("Sem ligação à API da Anthropic.")) from exc


def key_status() -> dict[str, bool]:
    """Which keys are set: never their values."""
    return {key: bool(os.environ.get(key)) for key in config_mod.KEYS}


def create_app(
    config_path: Path | str = config_mod.DEFAULT_CONFIG,
    db_path: Path | str = "jobradar.db",
    refresh_kwargs: dict | None = None,
    llm_client=None,
    env_path: Path | str = ".env",
    allowed_hosts: list[str] | None = None,
    token: str | None = None,
) -> FastAPI:
    """token: on the phone (android/main.py), where any other app can reach 127.0.0.1. The API then
    answers only the app's own window, which opened /?k=<token> once and got the cookie."""
    app = FastAPI(title="JobRadar")
    app.state.opened = threading.Event()  # someone opened the page: the phone's loading screen is done
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts or ALLOWED_HOSTS)

    @app.middleware("http")
    async def same_site_only(request: Request, call_next):
        # Browsers send Origin with every request from another site that changes something:
        # such a page must not start a search, spend the AI quota or change the keys.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": t("Pedido recusado: vem de outro site.")}, status_code=403)
        if token and request.url.path.startswith("/api/") and not _same(request.cookies.get(TOKEN_COOKIE), token):
            return JSONResponse({"detail": t("Pedido recusado: vem de outra app.")}, status_code=403)
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            # ask again each time (a 304 when nothing changed): after an update, not last version's page
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    db = Database(db_path)
    refresh_lock = threading.Lock()
    scoring_lock = threading.Lock()
    app.state.scorer = None  # the thread scoring the new jobs with the AI, after a search (tests wait on it)
    app.state.progress = {"sources": [], "done": []}  # the search under way (refresh.run_refresh's on_progress)
    refresh_kwargs = refresh_kwargs or {}

    def score_later(cfg: dict) -> None:
        """The AI scores the new jobs after the search answers, one at a time as before: the list
        shows them at once with their keyword score, and the AI's score comes in afterwards."""
        if not scoring_lock.acquire(blocking=False):
            return  # it is already scoring; the rest are scored after the next search

        def work():
            try:
                score_new(cfg, db, refresh_kwargs.get("llm_client"))
            except Exception:  # never let the AI break the app
                logging.getLogger("jobradar").exception("A avaliação da IA falhou")
            finally:
                scoring_lock.release()

        app.state.scorer = threading.Thread(target=work, daemon=True)
        app.state.scorer.start()

    @app.get("/api/jobs")
    def list_jobs():
        try:
            search = config_mod.load(config_path).get("search")
        except config_mod.ConfigError:
            search = None
        return [_card(job) for job in db.all_jobs(search)]

    @app.get("/api/pages")
    def watched_pages():
        """The careers pages being watched (watch.py), without their text. hits: the new lines with your words."""
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError:
            cfg = {}
        words, search = watch.watch_words(cfg), cfg.get("search") or {}
        pages = db.watched_pages()
        for page in pages:
            del page["lines"]
            page["hits"] = [line for line in page["added"] if watch.is_relevant([line], words, search)]
        return pages

    @app.post("/api/pages")
    def watch_page(body: PageBody):
        """＋ Watch page: read for the first time at the next search."""
        try:
            link._address(body.url.strip())  # a web page on the internet, never this computer or the home network
        except link.LinkError as exc:
            raise HTTPException(400, str(exc)) from exc
        page = db.add_watched(body.name.strip(), body.url.strip())
        del page["lines"]  # the page's text: big, and only the search needs it
        return page

    @app.delete("/api/pages")
    def unwatch_page(url: str):
        if not db.remove_watched(url):
            raise HTTPException(404, t("Esta página não está a ser vigiada."))
        return {"ok": True}

    @app.get("/api/replies")
    def list_replies():
        """📬 The conversations with the companies you applied to (replies.py), and the applications to choose from."""
        applied = sorted((j for j in db.all_jobs() if j["status"] in APPLIED), key=lambda j: normalize(j["company"]))
        return {**replies.conversations(db), "connected": all(key_status()[k] for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD")),
                "jobs": [{k: j[k] for k in ("uid", "title", "company")} for j in applied]}

    @app.post("/api/replies/check")
    def check_replies():
        """Looks at Gmail now (each search does it too). It only reads: JobRadar never sends or changes an email."""
        try:
            return {"new": replies.check(db)}
        except SourceSkipped as exc:
            raise HTTPException(400, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.post("/api/replies/seen")
    def see_replies(body: SeenBody):
        db.see_replies(body.job_uid)
        return {"ok": True}

    @app.post("/api/replies/title")
    def name_application(body: TitleBody):
        job = db.get(body.job_uid)
        if job is None or job["source"] != "email":
            raise HTTPException(404, t("Vaga não encontrada"))
        db.update(job["uid"], title=body.title.strip())
        return {"ok": True}

    def email_to_answer(uid: str) -> tuple[list[dict], dict]:
        """An application's emails, and the one a reply answers."""
        mails = [m for m in db.replies() if m["sure"] and m["job_uid"] == uid]
        mail = replies.answerable(mails)
        if mail is None:
            raise HTTPException(404, t("Email não encontrado"))
        return mails, mail

    @app.post("/api/replies/draft")
    def keep_draft(body: DraftBody):
        """Leaves your reply in Gmail's drafts; you send it from there."""
        _, mail = email_to_answer(body.job_uid)
        try:
            return {"to": replies.draft(mail, body.text)}
        except SourceSkipped as exc:
            raise HTTPException(400, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.patch("/api/replies/{reply_id}")
    def correct_reply(reply_id: str, body: ReplyBody):
        if body.kind is not None and body.kind not in replies.KINDS:
            raise HTTPException(400, t("entrada inválida"))
        if body.job_uid is not None and db.get(body.job_uid) is None:
            raise HTTPException(404, t("Vaga não encontrada"))
        if not replies.correct(db, reply_id, body.job_uid, body.kind, body.ignored):
            raise HTTPException(404, t("Email não encontrado"))
        return {"ok": True}

    @app.post("/api/replies/write")
    def write_reply(body: WriteBody):
        """The AI's draft for the reply box, in the email's language. It reads that email and no other; when the last
        one is yours, it reads none and writes the follow-up."""
        mails, mail = email_to_answer(body.job_uid)
        # how it starts says it: a company's legal footer in English is often longer than its Portuguese message
        start = " ".join(mail["text"].split()[:25])
        language = body.language or bliss._language_of(start, bliss._language_of(mail["text"], i18n.language))
        if body.rewrite:
            found = ai_text(body.job_uid, lambda job, cfg, client: message.rewrite(cfg, client, body.text, language))
            return {**found, "language": language}
        if mail["direction"] == "in":
            found = ai_text(body.job_uid, lambda job, cfg, client: message.reply(job, cfg, client, mail, language, body.text))
            return {**found, "language": language}
        found = ai_text(body.job_uid, lambda job, cfg, client: message.follow_up(job, cfg, client, language, mails, body.text))
        # the conversation has its own subject
        return {"text": re.sub(r"\A\s*(?:Assunto|Subject):[^\n]*\n+", "", found["text"]), "language": language}

    @app.get("/api/cut")
    def cut_jobs():
        """The jobs the filters cut in the last search, and why (the ✂ tab)."""
        cut = db.cut_jobs()
        for job in cut:
            kind, _, word = job["reason"].partition(" (")
            job["kind"], job["word"] = kind, word.removesuffix(")")  # for the filter suggestion
            if kind == "outro nível":  # the level that would have kept it ("lead" -> look for Lead jobs too)
                job["level"] = levels.level_of(job["word"])
            job["category"] = reason_label(kind)
            job["reason"] = reason_label(job["reason"])
        return cut

    @app.post("/api/filters")
    def adjust_filter(body: FilterBody):
        """One word more or less in an exclusion list (exclude_title_keywords, exclude_keywords, exclude_companies),
        or one more in title_keywords / locations / levels. changed: false when the word was already there (or
        already gone), so an Undo takes back only what this request did."""
        excluding = body.field in ("exclude_title_keywords", "exclude_keywords", "exclude_companies")
        if body.action == "remove" and not excluding and body.field != "max_years":
            raise HTTPException(400, t("entrada inválida"))
        if body.field == "levels" and body.word not in levels.LEVELS:
            raise HTTPException(400, t("entrada inválida"))
        try:
            search = config_mod.load(config_path).get("search") or {}
            if body.field == "max_years":  # one number, not a list; `before` is what its Undo puts back
                old = int(search.get("max_years") or 0)
                limit = int(body.word) if body.word.isdecimal() else -1
                if not (0 if body.action == "remove" else 1) <= limit <= 15:
                    raise HTTPException(400, t("entrada inválida"))
                if body.action == "add" and old:
                    limit = min(limit, old)
                if limit != old:
                    config_mod.update({("search", "max_years"): limit}, config_path)
                return {"field": body.field, "values": [limit], "before": old, "changed": limit != old}
            before = list(search.get(body.field) or [])
            values = list(before)
            if body.field == "levels":  # one more level, next to the ones looked for now
                before = levels.chosen(search)
                values = levels.canonical([*before, body.word])
            elif body.action == "remove":
                values = [v for v in values if normalize(str(v)) != normalize(body.word)]
            elif not any(normalize(str(v)) == normalize(body.word) for v in values):
                values.append(body.word)
            changed = values != before
            if changed:
                config_mod.update({("search", body.field): values}, config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"field": body.field, "values": values, "changed": changed}

    @app.get("/api/export.csv")
    def export_csv():
        """Your applications and the jobs you saved, discarded or wrote notes about, for Excel (";", as in Portugal)."""
        names = {"nova": t("Nova"), "guardada": t("Guardada"), "candidatei": t("Candidatei"), "entrevista": t("Entrevista"),
                 "oferta": t("Oferta"), "rejeitada": t("Rejeitada"), "descartada": t("Descartada")}
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";")
        writer.writerow([t("Estado"), t("Empresa"), t("Vaga"), t("Localização"), t("Salário"), t("Fonte"), t("Link"),
                         t("Publicada"), t("Candidatei em"), t("Encaixe"), t("Notas")])
        for job in db.acted_on():
            pay = _salary(job)
            writer.writerow([_cell(v) for v in (
                names.get(job["status"], job["status"]), job["company"], job["title"], job["location"],
                pay["text"] if pay else "", job["source"], job["url"], job["posted_at"] or "",
                (job.get("applied_at") or "")[:10], job["score"], job["notes"])])
        name = t("jobradar-candidaturas.csv")
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",  # the BOM: Excel reads UTF-8
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/jobs/from-url")
    def job_from_url(body: LinkBody):
        """"+ Add job": reads the posting at a link to fill in the form (nothing is saved here)."""
        try:
            with make_client() as client:
                return link.read(body.url, client)
        except link.LinkError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/jobs", status_code=201)
    def add_job(body: NewJob):
        # same link, same job: adding it twice updates it instead of duplicating it
        key = body.url or uuid.uuid4().hex
        job = Job(source="manual", external_id=hashlib.sha1(key.encode()).hexdigest()[:12],
                  company=body.company, title=body.title, location=body.location, url=body.url,
                  description=body.description, posted_at=body.posted_at or None)
        try:
            kw, reasons = scoring.keyword_score(job, config_mod.load(config_path))
        except config_mod.ConfigError:
            kw, reasons = 0, []
        new = db.upsert(job, kw, reasons, {}, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return db.update(job.uid, status="guardada" if new else None, notes=body.notes or None)

    def with_ai(call):
        """Runs an AI helper with the config, once the config is valid and the provider's key is set."""
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        key_env = scoring.llm_settings(cfg)["key_env"]
        if not os.environ.get(key_env):
            where = "aistudio.google.com" if key_env == "GEMINI_API_KEY" else "console.anthropic.com"
            raise HTTPException(400, t("Falta {key} no .env (cria a chave em {where}).", key=key_env, where=where))
        try:
            return call(cfg)
        except (message.MessageError, gemini.GeminiError) as exc:
            raise HTTPException(502, str(exc)) from exc
        except Exception as exc:
            if scoring.llm_settings(cfg)["provider"] == "anthropic":
                _claude_error(exc)
            raise

    def ai_text(uid: str, generate) -> dict:
        """Runs one of the AI helpers (message.write or message.interview) for a job."""
        job = db.get(uid)
        if job is None:
            raise HTTPException(404, t("Vaga não encontrada"))
        return {"text": with_ai(lambda cfg: generate(job, cfg, llm_client))}

    @app.post("/api/discover")
    def discover_company(body: CompanyBody):
        """Looks for one company's careers site on the platforms with a public API (a few seconds)."""
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        name = body.company.strip()
        if discover._key(name) in discover.followed(cfg):
            return {"company": name, "followed": True, "found": []}
        search = cfg.get("search") or {}
        places = search.get("locations_primary") or search.get("locations") or []
        with make_client() as client:
            hits = discover.probe(client, name, pause=0.3, places=places)
        return {"company": name, "followed": False, "found": [
            {"platform": kind, "slug": slug, "jobs": jobs, "place": place.title() if place else None,
             "entry": discover.entry(kind, name, slug)}
            for _, kind, slug, jobs, place in hits]}

    @app.post("/api/sources")
    def follow_company(body: SourceBody):
        if body.kind not in discover.ENTRIES:
            raise HTTPException(400, t("A app ainda não lê esta plataforma."))
        try:
            config_mod.add_source(body.kind, body.entry, config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ok": True}

    @app.get("/api/market")
    def get_market():
        try:
            cfg = config_mod.load(config_path)  # the profile says which skills you have
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        return skills.market(db.all_jobs(cfg.get("search")), cfg.get("profile") or {})

    @app.get("/api/profile")
    def get_profile():
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        settings = scoring.llm_settings(cfg)
        # who reads the CV, shown on the screen before it is sent; "" = no AI key, fill it in by hand
        ai = {"gemini": "Gemini (Google)", "anthropic": "Claude (Anthropic)"}[settings["provider"]]
        return {"profile": profile.from_config(cfg), "example": profile.is_example(cfg),
                "ai": ai if os.environ.get(settings["key_env"]) else ""}

    @app.put("/api/profile")
    def put_profile(body: ProfileBody):
        try:
            cfg = config_mod.load(config_path)
            config_mod.update(profile.changes(profile.clean(body.model_dump()), cfg), config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_profile()

    @app.post("/api/profile/cv")
    def read_cv(body: CvBody):
        try:
            pdf = base64.b64decode(body.pdf, validate=True)
        except ValueError as exc:
            raise HTTPException(400, t("O ficheiro não é um PDF.")) from exc
        if not pdf.startswith(b"%PDF"):
            raise HTTPException(400, t("O ficheiro não é um PDF."))
        if len(pdf) > MAX_CV_BYTES:
            raise HTTPException(413, t("O CV tem mais de 5 MB."))
        # read only: the screen shows what the AI found and the person decides what to save
        return {"profile": with_ai(lambda cfg: profile.read_cv(pdf, cfg, llm_client))}

    @app.post("/api/jobs/{uid:path}/message")
    def job_message(uid: str, language: Literal["pt", "en"] | None = None):
        """language: the draft's "Rewrite in…" button; by default the message follows the posting."""
        return ai_text(uid, lambda job, cfg, client: message.write(job, cfg, client, language))

    @app.post("/api/jobs/{uid:path}/letter")
    def job_letter(uid: str, language: Literal["pt", "en"] | None = None):
        """A cover letter (Bliss writes it in the chat); the language works as in the message."""
        return ai_text(uid, lambda job, cfg, client: message.cover_letter(job, cfg, client, language))

    @app.post("/api/jobs/{uid:path}/followup")
    def job_follow_up(uid: str, language: Literal["pt", "en"] | None = None):
        """The follow-up email for an application waiting for a reply; the language works as in the message."""
        mails = [m for m in db.replies() if m["sure"] and m["job_uid"] == uid]
        return ai_text(uid, lambda job, cfg, client: message.follow_up(job, cfg, client, language, mails))

    @app.post("/api/jobs/{uid:path}/interview")
    def job_interview(uid: str):
        return ai_text(uid, message.interview)

    @app.post("/api/jobs/{uid:path}/cv")
    def job_cv(uid: str):
        return ai_text(uid, message.tailor)

    def practice_call(uid: str, call):
        job = db.get(uid)
        if job is None:
            raise HTTPException(404, t("Vaga não encontrada"))
        try:
            return with_ai(lambda cfg: call(job, cfg))
        except practice.PracticeError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.post("/api/jobs/{uid:path}/practice")
    def practice_start(uid: str, body: PracticeBody):
        """🎤 Mock interview: the questions for this job."""
        return {"questions": practice_call(uid, lambda job, cfg: practice.questions(job, cfg, llm_client, body.language))}

    @app.post("/api/jobs/{uid:path}/practice/answer")
    def practice_answer(uid: str, body: PracticeAnswer):
        """🎤 Mock interview: the feedback on one answer (a score from 1 to 5, what was good, what was missing, a
        stronger answer from the profile's facts)."""
        return practice_call(uid, lambda job, cfg: practice.feedback(job, body.question, body.about, body.answer, cfg,
                                                                    llm_client, body.language))

    @app.post("/api/bliss")
    def bliss_reply(body: BlissBody):
        """Bliss's answer: its text, the jobs it shows (whole, as in /api/jobs) and at most one proposed action."""
        answer = with_ai(lambda cfg: bliss.reply([m.model_dump() for m in body.messages], db, cfg, llm_client,
                                                 body.job, config_sources(), body.auto))
        jobs = {j["uid"]: j for j in db.all_jobs()}
        return {**answer, "jobs": [_card(jobs[uid]) for uid in answer["jobs"] if uid in jobs]}

    def voice_key() -> None:
        if not os.environ.get("GEMINI_API_KEY"):
            raise HTTPException(400, t("Falta {key} no .env (cria a chave em {where}).", key="GEMINI_API_KEY",
                                       where="aistudio.google.com"))

    def voice_error(exc: gemini.GeminiError) -> HTTPException:
        if exc.status == 429:  # the voice has its own small free quota, apart from the chat's
            return HTTPException(429, t("A voz atingiu o limite do plano gratuito do Gemini; tenta daqui a um minuto."))
        return HTTPException(502, str(exc))

    @app.post("/api/bliss/voice")
    def bliss_voice(body: VoiceBody):
        """One of Bliss's answers read aloud (a WAV, all at once). Always Gemini's voice: it needs GEMINI_API_KEY."""
        voice_key()
        try:
            audio = gemini.speak(body.text)
        except gemini.GeminiError as exc:
            raise voice_error(exc) from exc
        return Response(content=audio, media_type="audio/wav")

    @app.post("/api/bliss/voice/stream")
    def bliss_voice_stream(body: VoiceBody):
        """The same, as it is made: 16-bit mono PCM pieces (X-Sample-Rate says the rate), so the app starts
        playing after the first one instead of after the whole answer. Errors before the first piece are HTTP
        errors like /voice's (the app then tries /voice); a later one just ends the sound."""
        voice_key()
        pieces = gemini.speak_stream(body.text)
        try:
            rate, first = next(pieces)
        except StopIteration:
            raise HTTPException(502, t("O Gemini não devolveu som.")) from None
        except gemini.GeminiError as exc:
            raise voice_error(exc) from exc

        def rest():
            yield first
            try:
                for _, pcm in pieces:
                    yield pcm
            except gemini.GeminiError:
                logging.getLogger("jobradar").warning("A voz do Bliss parou a meio")

        return StreamingResponse(rest(), media_type=f"audio/L16;rate={rate};channels=1",
                                 headers={"X-Sample-Rate": str(rate), "Cache-Control": "no-store"})

    @app.patch("/api/jobs/{uid:path}")
    def update_job(uid: str, body: JobUpdate):
        if body.status is not None and body.status not in STATUSES:
            raise HTTPException(400, t("Estado inválido. Usa: {options}", options=", ".join(STATUSES)))
        if body.reason and body.reason not in DISCARD_REASONS:
            raise HTTPException(400, t("entrada inválida"))
        job = db.update(uid, status=body.status, notes=body.notes, reason=body.reason)
        if job is None:
            raise HTTPException(404, t("Vaga não encontrada"))
        for copy in db.copies(uid):  # the same job on another site shows as one card: keep them in step
            db.update(copy, status=body.status, notes=body.notes, reason=body.reason)
        return job

    @app.post("/api/refresh")
    def refresh():
        if not refresh_lock.acquire(blocking=False):
            raise HTTPException(409, t("Já há uma atualização a correr."))
        try:
            cfg = config_mod.load(config_path)
            runs = run_refresh(cfg, db, score=False, on_progress=lambda state: setattr(app.state, "progress", state),
                               **refresh_kwargs)
            if scoring.llm_available(cfg) or refresh_kwargs.get("llm_client") is not None:
                score_later(cfg)
            return {"runs": runs, "scoring": scoring_lock.locked()}
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        finally:
            refresh_lock.release()

    @app.get("/api/refresh/progress")
    def refresh_progress():
        """How far the search is: how many sources are read, and the ones still being read."""
        state = app.state.progress
        return {"running": refresh_lock.locked(), "total": len(state["sources"]), "done": len(state["done"]),
                "waiting": [s for s in state["sources"] if s not in state["done"]]}

    @app.get("/api/scoring")
    def scoring_status():
        """Whether the AI is still scoring the jobs of the last search (the list reloads when it's done)."""
        return {"running": scoring_lock.locked()}

    def config_sources() -> set[str] | None:
        """The sources in the config now; None if it can't be read (an invalid config shows its own error)."""
        try:
            return labels_in_use(config_mod.load(config_path))
        except Exception:
            return None

    @app.get("/api/runs")
    def runs():
        return db.last_runs(config_sources())

    @app.get("/api/health")
    def source_health():
        """Sources that look broken (the warning in the sources window), among the ones in the config now."""
        return db.source_health(config_sources())

    @app.get("/api/config")
    def get_config():
        return {"yaml": config_mod.read_text(config_path), "keys": key_status()}

    @app.get("/api/keys")
    def get_keys():
        return key_status()

    # Only JobRadar's own page can set the keys: other sites are stopped by same_site_only
    # and TrustedHostMiddleware, and a PUT from them also needs a CORS preflight this app never allows.
    @app.put("/api/keys")
    def put_keys(body: KeysBody):
        config_mod.save_keys({k: v for k, v in body.model_dump().items() if v}, env_path)
        # only when Gmail is what was just saved: saving another key doesn't bring back sources taken out
        if (body.GMAIL_ADDRESS or body.GMAIL_APP_PASSWORD) and os.environ.get("GMAIL_ADDRESS") \
                and os.environ.get("GMAIL_APP_PASSWORD"):
            # Gmail connected: the job alerts by email become sources (once); a config the app can't edit
            # doesn't stop the keys from being saved
            try:
                sources = config_mod.load(config_path).get("sources") or {}
                for kind in ("linkedin_alerts", "indeed_alerts"):
                    if kind not in sources:
                        config_mod.add_source(kind, {"days": 30}, config_path)
            except config_mod.ConfigError:
                pass
        return key_status()

    @app.put("/api/config")
    def put_config(body: ConfigBody):
        try:
            config_mod.save_text(body.yaml, config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ok": True}

    @app.get("/api/countries")
    def get_countries():
        """The country of the search, the ones to choose from, and the sources of the config switched off in it."""
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        current = countries.code_of(cfg.get("search") or {})
        off = countries.off_sources(current)
        return {"current": current, "countries": countries.choices(i18n.language),
                "off": sorted(kind for kind in cfg.get("sources") or {} if kind in off)}

    @app.get("/api/ai")
    def get_ai():
        """⚙ The AI model: the choices (Google's own list of Gemini models, when the key can read it) and the current one."""
        try:
            cfg = config_mod.load(config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        settings = scoring.llm_settings(cfg)
        models = (gemini.list_models() if os.environ.get("GEMINI_API_KEY") else []) or scoring.GEMINI_MODELS
        if settings["provider"] == "gemini":
            models = models + [settings["model"]]  # the one in use stays on the list, even if Google drops it
        return {"current": scoring.current_choice(cfg), "choices": scoring.ai_choices(models)}

    @app.put("/api/ai")
    def set_ai(body: AiBody):
        choice = scoring.ai_choice(body.choice)
        if choice is None:
            raise HTTPException(400, t("Modelo de IA desconhecido."))
        try:
            config_mod.update({("scoring.llm", key): choice[key] for key in ("provider", "model", "message_model")},
                              config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"current": choice["id"]}

    @app.get("/api/language")
    def get_language():
        try:
            config_mod.load(config_path)  # config.yaml may have been edited by hand
        except (OSError, config_mod.ConfigError):
            pass
        return {"language": i18n.language}

    @app.put("/api/language")
    def put_language(body: LanguageBody):
        if body.language not in i18n.LANGUAGES:
            raise HTTPException(400, t("language tem de ser {options}.", options=" / ".join(i18n.LANGUAGES)))
        try:
            config_mod.set_language(body.language, config_path)
        except config_mod.ConfigError as exc:
            raise HTTPException(400, t("Configuração inválida: {error}", error=exc)) from exc
        return {"language": i18n.language}

    @app.get("/")
    def index(k: str = ""):
        if token and _same(k, token):  # the phone app's window, once: from now on the cookie says it's the app
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(TOKEN_COOKIE, token, httponly=True, samesite="strict")
            return response
        app.state.opened.set()
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    app.state.db = db
    return app
