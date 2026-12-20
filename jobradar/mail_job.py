"""Which company and which job an email about an application names, for replies.py: ("Acme", "Data Engineer").

Rules only, one per way of writing it: job boards and recruiting platforms fill in the same sentences every time.
What an email doesn't say stays "": nothing is guessed. To teach it a new sender, add its sentence here and an example
to tests/test_mail_job.py.
"""

from __future__ import annotations

import html
import re

from .i18n import t
from .text import company_key, normalize

# Who sends the companies' automatic emails, by the name in the domain (no-reply@factorialhr.com -> factorialhr)
PLATFORMS = {
    "applytojob", "ashbyhq", "avature", "bamboohr", "bizneo", "breezy", "cezannehr", "comeet", "crisp", "csod", "eightfold",
    "factorial", "factorialhr", "freshteam", "greenhouse", "greenhouse-mail", "homerun", "icims", "jazz", "jobscore",
    "jobvite", "join", "kenjo", "lever", "manatal", "myworkday", "myworkdayjobs", "paradox", "personio", "pinpointhq",
    "recruitee", "sapsf", "sesamehr", "smartrecruiters", "successfactors", "talentclue", "taleo", "teamtailor",
    "teamtailor-mail", "viazohorecruit", "workable", "workablemail", "zohorecruit"}
# Job boards (and Google Forms): they also send lists of jobs, so there the company has to be named
BOARDS = {"expressoemprego", "glassdoor", "google", "iefp", "indeed", "itjobs", "jooble", "landing", "linkedin",
          "net-empregos", "randstad", "sapo", "workinbraga"}
PERSONAL = {"aol", "gmail", "hotmail", "icloud", "live", "me", "msn", "outlook", "proton", "protonmail", "yahoo"}
_SECOND_LEVEL = {"co", "com", "edu", "gov", "net", "org"}  # example.com.pt, example.co.uk

_T = r"(?P<title>(?:\([^()\n]{1,80}\)|(?![.!?] )[^\n(]){2,120}?)"  # inside one sentence, brackets whole
_C = r"(?P<company>(?:(?![!?] )[^\n]){2,80}?)"
_JOB = r"(?:role|position|job|vacancy|opening)"
_END = r"(?:\s?[.!,](?=\s|$)|$)"


def _rules(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, re.I | re.M) for p in patterns]


_SUBJECT = _rules(
    # LinkedIn
    rf"candidatura foi enviada (?:para (?:[ao] )?|à |ao |a ){_C}$", rf"application was (?:sent to|viewed by) {_C}$",
    rf"candidatura foi vista pel[ao] {_C}$", rf"^(?:a )?[st]ua candidatura a (?P<title>.+) na {_C}$",
    rf"^your application to (?!the )(?P<title>.+) at {_C}$",
    # the other boards
    rf"application for {_T} at {_C} has been received", rf"application for {_T} has been turned down by {_C}$",
    rf"(?:candidatura via indeed|indeed application): {_T}$", rf"candidatura enviada - {_T}$",
    rf"spontaneous application @ {_C}\.?$",
    # recruiting platforms and companies
    rf"interview (?:\w+ ){{0,3}}(?:at|with \w+ \w+ at) {_C} for {_T}(?: is (?:tomorrow|today|in|confirmed)\b.*)?!?$",
    rf"^{_C} would like to schedule .* interview with you for {_T}!?$",
    rf"(?:candidatura à|application at) {_C} [-–] {_T}$", rf"confirma[çc][ãa]o de candidatura: {_T}$",
    rf"application received: {_T}(?: [-–] view\b.*)?$", rf"job application: {_T} at {_C}$",
    rf"application to (?:the )?{_T} {_JOB} (?:confirmed|at {_C}!?$)", rf"your {_C} application [-–] {_T}$",
    rf"^\[[^\]]*#\d+\] {_T}(?: \(ref\b.*| - .*)$", rf"@ {_C}$",
    rf"\bappl(?:ying|ication) (?:to|at) (?!the ){_C}!?$", rf"^{_C} [-–] (?:recebemos|we received|candidatura)\b",
    r"^\[(?P<company>[^\]#@]{2,60})\]", rf"\binterest in {_C}(?:,.*|!)?$", rf"your (?!job\b){_C} application\b")
_LINES = _rules(  # the job alone in its line
    rf"an[úu]ncio\n{_T}\n{_C} •", r"^candidatura [-–] (?P<title>[^\n]{2,200})$",
    rf"(?:candidatura foi enviada|application was sent)[^\n]*\n+{_T}\n",
    rf"^(?:candidatura enviada|application submitted)\n{_T}\n{_C}\n?\s?- ")
_TEXT = _rules(
    rf"an[úu]ncio {_T}, da empresa {_C}, foi enviada", rf"recruitment process {_T}{_END}",
    rf"received your application for (?:the )?{_T}(?: {_JOB}\b|, and |\.(?= |$))",
    rf"\b(?:apply(?:ing)?|applied|application) (?:for|to) (?:the |our |an? )?(?:{_JOB} of )?{_T}"
    rf"(?: {_JOB}\b| at {_C}{_END}| (?:was|has|just|and) |{_END})",
    rf"interest in (?:the |our ){_T} {_JOB}\b", rf"recruiting for the {_T} {_JOB}\b",
    rf"\bthe (?P<title>(?:(?! the |[.!?] )[^\n]){{2,120}}?) {_JOB} you applied",
    rf"(?:vaga|fun[çc][ãa]o|posi[çc][ãa]o) (?:de|para) {_T}(?:,| foi | d[ao] (?-i:[A-Z])| na (?-i:[A-Z])| \(ref|{_END})",
    rf"oportunidade {_T}, com a refer", rf"job application: .{{2,60}}? - JR\d+ {_T}(?: \(C\d+\)| on |$)",
    rf"interest in (?:joining )?(?!the |our ){_C}{_END}", rf"(?-i:equipa)(?: d[ao])? (?P<company>(?-i:[A-Z])[^\n.,]{{1,50}}?){_END}")
_MINE = _rules(rf"^(?:re: )?(?:candidatura|application)(?:\s*[-–:]\s*| a | à vaga de | for ){_T}$")
_FORWARDED = re.compile(r"^(?:fwd?|enc): (?P<title>[^\n]{3,80})$", re.I)

_GENDER = re.compile(r"\((?:[mfhxd]\s*/\s*)+[a-z]+\.?\)", re.I)  # (m/f), (f/m/div.)
_SPONTANEOUS = re.compile(r"spontaneous|espontanea")
_NOT_A_TITLE = re.compile(
    r"^(?:this|that|these|the|a|an|our|your|my|any|all|other|another|more|new|future|multiple|several|joining|it|us|"
    r"est[ae]|ess[ae]|outr[ao]s?|nossa|novas?|futuras?|emprego|trabalho|review|position|role|job|vacancy)\b(?: \w+)?$|"
    r"^(?:any|all (?:the|our|your)|other|future|new|outras|futuras|is|was|has) |\{\{|https?:")
_PLACES = {"braga", "porto", "lisboa", "lisbon", "portugal", "pt", "hybrid", "hibrido", "remote", "remoto", "onsite", "in", "em"}
_NAME_END = re.compile(r"\W+(?:hiring|recruitment|recruiting|recrutamento|careers?|talent|acquisition|hris?|workday|team|"
                       r"rh|jobs|people)$", re.I)
_NAME_START = re.compile(r"^.*\b(?:recrutamento|recruitment|recruiting|rh)\b(?: team)? (?:d[aeo]s?|at|of) |^.* (?:-|from|at) ", re.I)


def label(host: str | None) -> str:
    """The name in a domain: "jobs.acme.com.pt" -> "acme"."""
    parts = (host or "").lower().strip(".").split(".")[:-1]
    if len(parts) > 1 and parts[-1] in _SECOND_LEVEL:
        parts.pop()
    return parts[-1] if parts else ""


def _squeeze(name: str) -> str:
    return company_key(name).replace(" ", "")


def names(company: str | None) -> set[str]:
    """"Growin - Know to grow" is also "growin"."""
    return {n for n in (company_key(company), company_key(re.split(r" [-–|] |[,(]", company or "")[0])) if n}


def same_company(a: str, b: str) -> bool:
    """"iU Talent" is "IUTalent", and a longer name may start with the short one ("Wexacme", "WexacmeBooking")."""
    mine, theirs = ({n.replace(" ", "") for n in names(x)} for x in (a, b))
    return bool(mine & theirs) or any(min(len(x), len(y)) >= 5 and (x.startswith(y) or y.startswith(x))
                                      for x in mine for y in theirs)


def title_key(title: str | None) -> str:
    """A job's title without "(m/f)", reference, punctuation and the place at the end."""
    words = re.sub(r"\b(front|back|full)[ -]+(end|stack)\b", r"\1\2", normalize(_GENDER.sub(" ", title or "")))
    words = re.findall(r"[a-z0-9+#]+", re.sub(r"\bref\b.*$", " ", words))
    while len(words) > 1 and words[-1] in _PLACES:
        words.pop()
    return " ".join(words)


def _title(raw: str, company: str) -> str:
    title = re.sub(r"\s+", " ", html.unescape(raw)).strip(" -–|:,*\"“”")
    title = re.sub(r"^(?:JR|REF|R)\d{4,}\w* | (?:REF\w*\d\w*)$| [-–] OP\d+$| \(ref\b.*$", "", title, flags=re.I).strip(" -–")
    gender = _GENDER.search(title)
    if gender:  # what comes after "(f/m/div.)" is the address
        title = title[:gender.end()]
    if len(title) < 2 or len(title.split()) > 16 or _NOT_A_TITLE.search(normalize(title)) or (
            company and same_company(title, company) and len(title.split()) <= len(company.split()) + 1):
        return ""
    return t("Candidatura espontânea") if _SPONTANEOUS.search(normalize(title)) else title


def _company(raw: str) -> str:
    name = re.sub(r"\s+", " ", raw).strip(" -–|:,!*\"“”")
    name = name if re.search(r"\b\w\.\w\.$", name) else name.rstrip(".")
    return "" if label(f"{_squeeze(name)}.x") in PLATFORMS | BOARDS | {"external", "workday", "workdayhr", ""} else name


def _written(word: str, text: str) -> str:
    """How a text writes the name in a domain: "acme-it" -> "Acme IT". "" when it doesn't, with a capital."""
    letters = re.sub(r"[^a-z0-9]", "", word)
    if len(letters) < 2:
        return ""
    found = re.finditer(r"(?<![\w@./-])" + r"[ .&-]?".join(letters) + r"(?![\w@]|\.[a-z])", text, re.I)
    return next((m.group() for m in found if m.group() != m.group().lower()), "")


def read(mail: dict, text: str) -> tuple[str, str]:
    """(company, title) an email names; "" for what it doesn't say. mail: host (of who wrote it, or of who you wrote
    to), name, subject, direction, and me (your name in your own emails)."""
    subject = re.sub(r"\s+", " ", re.sub("[​-‏⁠﻿]", "", mail["subject"])).strip()
    flat = re.sub(r"\s+", " ", text)
    domain, name = label(mail["host"]), re.sub(r"\s+", " ", mail.get("name") or "").strip()
    everything = f"{flat}\n{subject}\n{name}"
    ours = domain in PLATFORMS | BOARDS  # not the company's own address
    if mail["direction"] == "out":
        start, _, end = re.sub(r" [–|] ", " - ", subject).rpartition(" - ")
        if start and set(normalize(end).split()) <= set(normalize(mail.get("me")).split()):  # "... - Ana Reis"
            subject = subject[:len(start)]
        rules = [(r, subject) for r in _MINE]
    else:
        rules = [(r, subject) for r in _SUBJECT] + [(r, text) for r in _LINES] + [(r, flat) for r in _TEXT]

    companies, titles = [], []
    for rule, where in rules:
        for found in rule.finditer(where):
            groups = found.groupdict()
            companies.append(groups.get("company") or "")
            titles.append(groups.get("title") or "")

    company = ""
    if not ours and domain not in PERSONAL:
        company = _written(domain, everything) or (domain.replace("-", " ").title() if domain else "")
    if not company and domain not in PERSONAL:
        marked = _NAME_START.sub("", name)
        while _NAME_END.search(marked):
            marked = _NAME_END.sub("", marked)
        sub = mail["host"].split(".")[0]
        own = _written(sub, everything) if domain in PLATFORMS and sub not in PLATFORMS else ""
        company = next((c for c in (
            _company(marked) if marked != name and " via " not in f" {name} " else "",  # "Acme Hiring Team"
            own, *map(_company, companies),
            _company(name) if name and re.search(rf"[-–] {re.escape(name)}$", subject) else "") if c), "")
    if ours and company and name and subject.lower().endswith(f" - {company.lower()}"):
        titles.append(subject[:-len(company) - 3])  # "Data Engineer - Acme"
    if domain == "linkedin" and (found := re.search(rf"^(.+?) {re.escape(company)} · ", text, re.M)):
        titles.insert(0, found[1])
    title = next((clean for raw in titles if (clean := _title(raw, company))), "")
    if not title and (found := _FORWARDED.match(subject)):
        title = _title(found["title"], company)
    if not title and _SPONTANEOUS.search(normalize(subject)):
        title = t("Candidatura espontânea")
    return company, title if company else ""


# --- is it about an application you made? ------------------------------------------------------------------------

_APPLICATION = re.compile(
    r"\b(?:your|tua|sua)(?: \w+){0,3} (?:application|candidatura)|\bappl(?:ying|ied)\b|application (?:to|for) |"
    r"(?:application|candidatura) (?:\w+ ){0,3}(?:received|recebida|enviada|confirmed|confirmada)|"
    r"candidat(?:ar-?(?:te|se)|aste-te|ou-se)|confirmacao de candidatura|a candidatura a vaga|"
    r"(?:spontaneous application|candidatura espontanea)|interest in the .{2,80} (?:position|role)|"
    r"interesse (?:demonstrado )?em fazer parte")
_UNFINISHED = re.compile(
    r"(?:complete|finish|continue) (?:my|your|the) application|(?:concluir|terminar|finalizar) (?:a )?(?:sua|tua) candidatura|"
    r"proceed with your|verify your email|application.s still waiting")


def about_an_application(subject: str, text: str) -> bool:
    """One you did send, not one left halfway nor advice on how to apply."""
    whole = normalize(f"{subject} {re.sub(r'\s+', ' ', text)}").replace("’", "'")
    return bool(_APPLICATION.search(whole)) and not _UNFINISHED.search(whole)
