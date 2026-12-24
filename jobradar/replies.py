"""📬 Replies: every application your Gmail tells of, and what each company answered.

Read-only, with the same app password as the job alerts (sources/email_alerts.py): nothing is sent, moved, deleted
or marked as read. The one thing it writes is the reply you ask it to keep: a draft in Gmail (draft), which you send
from there. Each check reads who the last emails are from and their subjects, opens only the ones that may be about an
application, and keeps only those, in jobradar.db. It happens on this computer: the AI only reads the email you ask it
to answer (message.reply).

mail_job.py reads the company and the job each email names. The email joins that application; one JobRadar didn't know
is added (source "email"), with the date of its first email. Only for a sender Gmail checked: the company's own
domain, a recruiting platform or a job board. When it can't tell which of a company's applications an email is about,
it waits under "to confirm". The status of an application the emails brought follows them; yours is only suggested.
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import html
import imaplib
import logging
import re
from datetime import date, datetime, timedelta, timezone
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime, parsedate_to_datetime
from urllib.parse import urlsplit

from .db import APPLIED, Database
from .i18n import t
from .mail_job import BOARDS, PERSONAL, PLATFORMS, about_an_application, label, names, read, same_company, title_key
from .models import Job
from .sources import email_alerts
from .text import company_key, contains_term, normalize, strip_html

log = logging.getLogger("jobradar")

DAYS = 90  # the first check, and the one after a new application
MARGIN = 3  # days read again before the last check
BATCH = 300  # emails whose headers are asked for at once
BODIES = 20  # and whose text
OLD_NEWS = 7  # days: in the first check, only the last emails count as unread
MAX_BYTES = 300_000  # read of each email: the text comes before the attachments
MAX_TEXT = 6000
HEADERS = ("(X-GM-THRID X-GM-MSGID BODY.PEEK[HEADER.FIELDS "
           "(FROM TO CC SUBJECT DATE AUTHENTICATION-RESULTS LIST-UNSUBSCRIBE)])")

KINDS = ("recebida", "vista", "entrevista", "pedido", "rejeicao", "outra")
# the status an email suggests, and the ones it makes sense from
SUGGESTS = {"rejeicao": ("rejeitada", ("candidatei", "entrevista")), "entrevista": ("entrevista", ("candidatei",))}

LINKEDIN = "jobs-noreply@linkedin.com"  # about your applications; LinkedIn's other emails are jobs, people and news
# the subjects of its emails that are about one you sent, not about jobs you may like
_LINKEDIN_NEWS = re.compile(r"candidatura (?:foi|a) |application (?:was|to) ")
_HTML_SAYS_MORE = {"linkedin", "indeed"}  # the plain text of their emails leaves the answer, or the company, out
_TAIL = re.compile(r"\n(?:siga os passos a seguir|(?:veja|conheca) vagas semelhantes|as melhores vagas para|see similar jobs|top jobs|take these next steps|"
                   r"este e-?mail foi enviado a|this email was intended for|proximos passos\n)")

# the addresses of automatic emails, and of the help desk
_ROBOT = re.compile(r"no-?_?reply|do-?not-?reply|notif|mailer|news|marketing|alert|support|suporte|apoio|help|billing")
_NOISE = re.compile(r"verification code|codigo de verificacao|how was your|como (?:foi|correu) a (?:tua|sua) experiencia")
_APPLYING = re.compile(r"(?:re: )?(?:candidatura|application)\b")  # the subject of one you sent
_ABOUT_APPLYING = re.compile(r"candidat|recruta|entrevista|vaga|applica|applying|applied|interview|recruit|hiring|"
                             r"\bposition\b|\brole\b|\bcv\b|curricul|talent|\brh\b|\bhr\b|career|carreira")


# --- what an email says ---------------------------------------------------------------------------------------

# "if your profile matches, we'll schedule an interview", "if you don't hear from us, you weren't selected":
# what may happen, not an answer
# ("não se adequa", "candidatou-se": that "se" isn't an if)
_ONLY_IF = re.compile(r"(?<!nao )(?<!-)\b(?:se|caso|if|should|quando|when|whether)\b[^.!?]{0,80}\b(?:perfil|profile|"
                      r"selecion\w*|selected|shortlist\w*|contact\w*|correspond\w*|match\w*|suitable|adequad\w*|hear|"
                      r"resposta)|(?:not|nao) (?:\w+ )?(?:reply|respond)")  # "please do not reply to this email"
_REJECTION = re.compile(
    r"(?:avanc|prossegu|opt|escolh|selecion|forward|proceed|pursu|cho[os]|select)\w*\b[^.!?]{0,60}"
    r"(?:outr[oa]s? (?:\w+ )?candidat|(?:other|those|another) (?:\w+ )?(?:candidate|applicant))|"
    r"cannot (?:take|consider|offer|proceed)|other (?:candidate|applicant)s (?:are|were)|"
    r"forward with (?:\w+ ){0,4}(?:candidate|applicant)s|turned down|no longer recruiting|not hiring|"
    r"not going to (?:take|move|proceed|progress|continue)|nao dar(?:emos|ei) (?:prosseg|seguim|continuid)|"
    r"\b(?:vaga|posicao|processo|position|role|opening)\b[^.!?]{0,80}\b(?:encerrad[oa]|preenchid[oa]|now filled|been filled|"
    r"no longer (?:available|open))|"
    r"nao temos (?:\w+ ){0,5}(?:vagas?|pedidos?|oportunidades?|posicoes|posicao) (?:\w+ ){0,5}alinhad|"
    r"(?:\bnao|\bnot|n't) (?:\w+ ){0,3}(?:selecionad|escolhid|avanc|prosseg|dar (?:seguimento|continuidade)|selected|"
    r"successful|shortlisted|mov(?:e|ing) forward|proceed|progress|continu|(?:taking|take) your application)|"
    r"unable to (?:offer|move|proceed|progress|continue)|"
    r"perfil (?:\w+ ){0,3}nao (?:\w+ ){0,2}(?:correspond|encaix|adequ|enquadr)|"
    r"lamentamos (?:informar|comunicar)|regret to inform|"
    r"(?:vaga|posicao|position|role) (?:\w+ ){0,3}(?:ja foi|foi|has been|was) (?:\w+ )?(?:preenchida|filled|closed)|"
    r"decided not to|decidimos nao|went with (?:another|someone)")
_INTERVIEW = re.compile(
    r"\b(?:your|tua|sua) (?:\w+ )?(?:interview|entrevista)\b|podemos (?:conversar|falar|marcar)|can we (?:talk|speak|schedule)|"
    r"(?:agendar|marcar|combinar|convid\w+|schedule|arrange|book|set up|invit\w+)\b[^.!?]{0,80}"
    r"(?:entrevista|conversa|chamada|reuniao|interview|call|chat|meeting)|"
    r"(?:disponibilidade|disponivel|available|availability)\b[^.!?]{0,60}"
    r"(?:entrevista|conversa|chamada|reuniao|falar|interview|call|chat|meeting|talk|speak)")
_QUESTION = re.compile(
    r"(?:pode[sm]?|poderia[sm]?|consegue[sm]?|podias|agradec\w+ que|pedimos\W+(?:te|lhe)?)\b"
    r"[^.!?]{0,40}(?:envi|indi[cq]|partilh|preench|respond|confirm|inform\w+-?nos)|"
    r"(?:could|can) you (?:\w+ ){0,2}(?:send|provide|share|complete|fill|reply|confirm|tell|let us know)|"
    r"please (?:\w+ ){0,1}(?:send|provide|share|complete|fill|reply|confirm|let us know|tell|plan to complete)|"
    r"(?:pretensao|expectativas?) salaria|salary expectation")
_RECEIVED = re.compile(
    r"(?:recebemos|rececionamos|registamos|we(?: have|'ve)? received|we got|successfully (?:submitted|received|applied))|"
    r"(?:obrigad[oa]|agradecemos|agradeco|thank you|thanks)\b[^.!?]{0,60}(?:candidat|interesse|applying|application|"
    r"interest)|candidatura (?:\w+ ){0,3}(?:recebida|submetida|enviada)|application (?:\w+ ){0,3}(?:received|sent|submitted)|"
    r"candidatura\b[^.!?]{0,120}(?:concluida com sucesso|foi (?:recebida|enviada))|application\b[^.!?]{0,120}was (?:\w+ )?"
    r"(?:received|sent|submitted)|(?:a )?confirmacao de candidatura|review your application")
_SEEN = re.compile(r"candidatura foi vista|application was viewed")


def classify(subject: str, text: str) -> str:
    """One of KINDS, by words in Portuguese and English, one sentence at a time. Unclear: "outra" (just a reply)."""
    whole = normalize(re.sub(r"\n(?=[a-zà-ü])", " ", f"{subject}\n{text}")).replace("’", "'")  # a line cut in mid-sentence
    if re.search(r"copy of your application|copia da (?:tua|sua) candidatura", whole):
        return "recebida"  # what follows is your own form, questions included
    if _SEEN.search(whole):
        return "vista"
    sentences = [s for s in re.split(r"[.!?\n]+", whole) if s.strip()]
    facts = [s for s in sentences if not _ONLY_IF.search(s)]
    for kind, pattern, where in (("rejeicao", _REJECTION, facts), ("entrevista", _INTERVIEW, facts),
                                 ("pedido", _QUESTION, facts), ("recebida", _RECEIVED, [whole.replace("\n", " ")])):
        if any(pattern.search(s) for s in where):
            return kind
    return "outra"


_QUOTE = re.compile(
    r"^[ \t]*(?:(?:On|Em|No dia|A)\b[^\n]{0,200}(?:\n[^\n]{0,200})?(?:wrote|escreveu):"
    r"|-{2,}\s*(?:Original Message|Mensagem original|Forwarded message|Mensagem encaminhada)"
    r"|\*?(?:De|From):[^\n]*\n(?:[^\n]*\n){0,3}?\*?(?:Enviad\w*|Sent|Data|Date|Para|To|Assunto|Subject):)", re.I | re.M)


def own_text(body: str) -> str:
    """What this email adds, without the earlier ones quoted below it."""
    found = _QUOTE.search(body)
    new = body[:found.start()] if found and body[:found.start()].strip() else body
    return "\n".join(line for line in new.splitlines() if not line.lstrip().startswith(">")).strip()


def _part(msg: EmailMessage, kind: str) -> str:
    part = msg.get_body((kind,))
    if part is None:
        return ""
    try:
        return part.get_content()
    except (LookupError, ValueError):  # a charset Python doesn't know
        return (part.get_payload(decode=True) or b"").decode("utf-8", "replace")


def _body(msg: EmailMessage, sender: str = "") -> str:
    """sender: the label of its domain (mail_job.label)."""
    text, rich = _part(msg, "plain"), _part(msg, "html")
    if not text.strip() or re.search(r"</(?:p|div|span|td)>", text, re.I) or (  # some send HTML as if it were plain
            sender in _HTML_SAYS_MORE and rich):
        page = rich if sender in _HTML_SAYS_MORE and rich else text.strip() or rich
        text = strip_html(re.sub(r"<(style|script|head|title)\b.*?</\1\s*>", " ", page, flags=re.S | re.I))
    elif re.search(r"&(?:nbsp|\w+(?:acute|tilde|cedil|grave|circ)|[lr][sd]quo|[mn]dash|#\d+);", text):
        text = html.unescape(text)
    text = re.sub(r"\[cid:[^\]]*\]|^[ \t|*_=\-]+$", "", text.replace("\xa0", " "), flags=re.M)  # images, drawn tables
    text = re.sub("[\u200b-\u200f\u2060\ufeff\u034f\xad]", "", text)  # the padding of automatic emails
    text = re.sub(r"[ \t]+$", "", own_text(text), flags=re.M)
    text = re.sub(r"\n\s*\n\s*", "\n\n", text).strip()
    if sender in BOARDS:  # other jobs, and how to unsubscribe
        plain = normalize(text)
        found = _TAIL.search(plain) if len(plain) == len(text) else None
        text = text[:found.start()].strip() if found else text
    return text[:MAX_TEXT]


# --- which application it is about -----------------------------------------------------------------------------

def _address(value) -> tuple[str, str]:
    """(address, name) of a From header; ("", "") when it isn't exactly one."""
    found = getattr(value, "addresses", ())
    return (found[0].addr_spec.lower(), found[0].display_name or "") if len(found) == 1 else ("", "")


def _checked(msg: EmailMessage, domain: str) -> bool:
    """Gmail checked that the email comes from that domain (DMARC, DKIM or SPF: small companies often have only the
    last), in its own Authentication-Results."""
    results = email_alerts.gmail_results(msg)
    if not domain or not results:
        return False
    signers = [m.group(1).lower() for part in results.split(";") if (m := re.match(
        r"\s*(?:dmarc=pass.*\bheader\.from=|dkim=pass.*\bheader\.i=\S*@|spf=pass.*\bsmtp\.mailfrom=(?:\S*@)?)([\w.-]+)",
        part, re.S))]
    return any(domain == s or domain.endswith("." + s) or s.endswith("." + domain) for s in signers if "." in s)


def _about_work(mail: dict) -> bool:
    """By what Gmail shows before opening it: who wrote it and the subject."""
    return bool(_ABOUT_APPLYING.search(normalize(f"{mail['sender'].split('@')[0]} {mail['name']} {mail['subject']}")))


def _match(job: dict, mail: dict, body: str | None) -> int:
    """How surely an email from (or to) a domain is about this job's company: 2 surely, 1 maybe, 0 no.
    body None: not read yet, so a platform's email may still name the company there."""
    domain, name, subject = mail["label"], mail["name"], mail["subject"]
    called = names(job["company"])
    short = {n.replace(" ", "") for n in called}
    site = label(urlsplit(job.get("url") or "").hostname)
    applying = _ABOUT_APPLYING.search(normalize(f"{subject} {body or ''}"))
    if body is None and _ROBOT.search(mail["sender"].split("@")[0]) and not _about_work(mail):
        return 0  # the bank you applied to also writes about your account
    if domain and (domain in short or domain == site and domain not in PLATFORMS | BOARDS):
        return 2
    heading = company_key(f"{name} {subject}")
    in_heading = any(contains_term(heading, n) for n in called)
    if domain in PLATFORMS:
        if in_heading:  # a company called with a common word ("Tide") may just be that word
            return 2 if any(len(n) >= 5 for n in short) else 1
        return 1 if body is None or any(contains_term(company_key(body), n) for n in called if len(n) >= 5) else 0
    if any(min(len(domain), len(n)) >= 5 and (n.startswith(domain) or domain.startswith(n)) for n in short):
        return 2 if body and applying else 1  # wexacme.pt writing about your application to WexacmeBooking
    if in_heading and (applying or body is None and any(contains_term(company_key(name), n) for n in called)):
        return 1
    return 0


def _named(job: dict, text: str) -> bool:
    """Whether an email writes the job's title anywhere."""
    return not job.get("untitled") and contains_term(title_key(text), title_key(job["title"]))


def _same_title(a: str, b: str) -> bool:
    """One may say more at the end ("Data Engineer", "Data Engineer - Group Finance")."""
    a, b = title_key(a), title_key(b)
    return bool(a and b) and (a == b or min(len(a.split()), len(b.split())) > 1 and (
        a.startswith(b + " ") or b.startswith(a + " ")))


def outcome(mails: list[dict]) -> str:
    """Where an application stands by its emails, oldest first: rejeicao, entrevista, pedido (they wait for you) or
    recebida (you wait for them). An automatic "we got it" after a rejection is a new try; after an interview, nothing."""
    now = "recebida"
    for mail in mails:
        if mail["direction"] == "out":
            now = "recebida" if now == "pedido" else now
        elif mail["kind"] in ("rejeicao", "entrevista") or mail["kind"] == "pedido" and now != "entrevista":
            now = mail["kind"]
        elif mail["kind"] == "recebida" and now == "rejeicao":
            now = "recebida"
    return now


def _follow(db: Database, uid: str) -> str | None:
    """An application the emails brought has the status they say. Returns it."""
    job = db.get(uid)
    if job is None or job["source"] != "email" or job["status"] not in ("candidatei", "entrevista", "rejeitada"):
        return job and job["status"]
    stands = outcome([m for m in db.replies() if m["sure"] and m["job_uid"] == uid])
    status = {"rejeicao": "rejeitada", "entrevista": "entrevista"}.get(stands, "candidatei")
    if status != job["status"]:
        db.update(uid, status=status)
    return status


class _Applications:
    """The applications known while the emails are read, the oldest first: yours, and the ones the emails bring."""

    def __init__(self, db: Database):
        self.db = db
        every = db.all_jobs()
        self.jobs = [j for j in every if j["status"] in APPLIED]
        self.others = [j for j in every if j["status"] not in APPLIED]
        self.threads: dict[str, set[str]] = {}  # the applications each Gmail thread is about
        self.mails: dict[str, list[dict]] = {}
        for mail in db.replies():
            if mail["sure"]:
                self.keep(mail, mail["job_uid"])

    def keep(self, mail: dict, uid: str) -> None:
        self.threads.setdefault(mail["thread"], set()).add(uid)
        self.mails.setdefault(uid, []).append(mail)

    def _over(self, job: dict) -> bool:
        return outcome(self.mails.get(job["uid"], [])) == "rejeicao"

    def may_know(self, mail: dict) -> bool:
        """Before opening it: is it from a company you applied to, or in a conversation with one?"""
        return mail["thread"] in self.threads or any(_match(job, mail, None) for job in self.jobs)

    def find(self, mail: dict, company: str, title: str) -> tuple[dict | None, bool]:
        """(the application an email is about, surely?). (None, True): one that isn't here yet."""
        about = self.threads.get(mail["thread"], set())
        job = next((j for j in self.jobs if about == {j["uid"]}), None)  # a thread with several says nothing
        again = job and mail["kind"] == "recebida" and self._over(job)  # they had said no: a new application
        if job and not again and (not title or job["untitled"] or title_key(title) == title_key(job["title"])):
            return self._name(job, title, mail["checked"]), mail["checked"]
        levels = {j["uid"]: _match(j, mail, mail["text"]) for j in self.jobs}
        found = [j for j in self.jobs if company and same_company(company, j["company"])] if (
            mail["label"] in PLATFORMS | BOARDS) else []
        best = 2 if found else max(levels.values(), default=0)
        if not best:
            return None, True
        found = found or [j for j in self.jobs if levels[j["uid"]] == best]
        sure = best == 2 and mail["checked"]
        if title and best == 1 and mail["label"] in PLATFORMS and len(found) == 1 and found[0]["untitled"]:
            sure = mail["checked"]  # a group answers with another of its names, and says the job at last
        if title:
            exact = [j for j in found if title_key(j["title"]) == title_key(title)]
            pool = exact or [j for j in found if not j["untitled"] and _same_title(title, j["title"])]
            if not pool and (blank := [j for j in found if j["untitled"] and not self._over(j)]):
                pool = [self._name(blank[-1], title, sure)]
            if not pool:
                return None, sure
        else:
            text = f"{mail['subject']} {mail['text']}"
            pool = [j for j in found if _named(j, text)]
            longest = max((len(title_key(j["title"])) for j in pool), default=0)
            pool = [j for j in pool if len(title_key(j["title"])) == longest]
            if pool:
                sure = mail["checked"] and (best == 2 or mail["label"] in PLATFORMS)  # "Tide" and its job: no coincidence
            elif mail["kind"] == "recebida" and all(self._over(j) for j in found):
                return None, sure  # they had said no: this is a new application
            else:
                pool = [j for j in found if j["status"] != "rejeitada"] or found
        latest = max(pool, key=lambda j: j["applied_at"] or "")
        return latest, sure and len({title_key(j["title"]) for j in pool}) == 1

    def _name(self, job: dict, title: str, sure: bool) -> dict:
        if title and sure and job["untitled"]:
            self.db.update(job["uid"], title=title)
            job.update(title=title, untitled=False)
        return job

    def add(self, mail: dict, company: str, title: str) -> dict | None:
        """The application an email tells of, when it is clearly one you made."""
        if not company or not mail["checked"]:
            return None
        if mail["direction"] == "out":
            if mail["label"] in PLATFORMS | BOARDS | PERSONAL or not _APPLYING.match(normalize(mail["subject"])):
                return None
        elif mail["kind"] not in ("recebida", "rejeicao", "entrevista", "pedido") or (
                mail["bulk"] and mail["kind"] == "pedido") or not about_an_application(mail["subject"], mail["text"]):
            return None
        company = next((j["company"] for j in self.jobs if same_company(company, j["company"])), company)
        job = next((j for j in self.others if title and same_company(company, j["company"])
                    and title_key(title) == title_key(j["title"])), None)
        if job:  # it was in your lists. One you discarded stays so
            self.others.remove(job)
            if job["status"] != "descartada":
                for uid in (job["uid"], *self.db.copies(job["uid"])):
                    self.db.update(uid, status="candidatei", applied_at=mail["sent_at"])
        else:
            new = Job(source="email", external_id=hashlib.sha1(mail["id"].encode()).hexdigest()[:12], company=company,
                      title=title, location="", url=f"https://mail.google.com/mail/u/0/#all/{mail['id']}")
            self.db.upsert(new, 0, [], {}, _now())
            self.db.update(new.uid, status="candidatei", applied_at=mail["sent_at"])
            job = {"uid": new.uid}
        self.jobs.append(self.db.get(job["uid"]))
        return self.jobs[-1]


# --- reading Gmail -----------------------------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parts(data: list) -> list[tuple[str, bytes]]:
    """(what Gmail says about it, its bytes) for each email of a FETCH."""
    data = data or []
    # what comes after the bytes ("X-GM-MSGID 5)") is the same email's too
    after = [part if isinstance(part, bytes) else b"" for part in data[1:]] + [b""]
    return [((part[0] + b" " + rest).decode("ascii", "replace"), part[1])
            for part, rest in zip(data, after) if isinstance(part, tuple)]


def _parse(raw: bytes) -> EmailMessage:
    return email.message_from_bytes(raw, policy=email.policy.default)


def _when(msg: EmailMessage) -> str:
    try:
        sent = parsedate_to_datetime(str(msg["Date"]))
        sent = sent if sent.tzinfo else sent.replace(tzinfo=timezone.utc)
        return sent.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        return _now()


def _heading(num: str, about: str, raw: bytes, me: str) -> dict | None:
    """What an email's headers say; None for one that can't be a reply (a job alert, a broken sender)."""
    ids = {key: value for key, value in re.findall(r"X-GM-(THRID|MSGID) (\d+)", about)}
    msg = _parse(raw)
    sender, name = _address(msg["From"])
    if len(ids) < 2 or not sender or sender == email_alerts.INDEED or (
            sender.endswith("@linkedin.com") and (
                sender != LINKEDIN or not _LINKEDIN_NEWS.search(normalize(str(msg["Subject"]))))) or _NOISE.search(normalize(str(msg["Subject"]))):
        return None
    checked = _checked(msg, sender.split("@")[-1])
    out = sender == me
    if out and not checked and msg.get_all("Authentication-Results"):
        return None  # it came from outside with your address: not yours
    to = [a.addr_spec.lower() for h in ("To", "Cc") for a in getattr(msg[h], "addresses", ())]
    others = [a for a in to if a != me] if out else [sender]
    host = (others or [sender])[0].split("@")[-1]
    return {"num": num, "id": f"{int(ids['MSGID']):x}", "thread": ids["THRID"], "direction": "out" if out else "in",
            "sender": sender, "name": "" if out else name, "me": name if out else "", "host": host,
            "label": label(host) if others else "",
            "subject": str(msg["Subject"] or "")[:300], "sent_at": _when(msg), "checked": checked or out,
            "bulk": msg["List-Unsubscribe"] is not None}


def _window(db: Database, jobs: list[dict]) -> int:
    """Days to read: since the last check, or DAYS when there is an application it didn't know."""
    last = db.last_run("replies", ok=True)
    if last is None or any((job["applied_at"] or "") > last["started_at"] for job in jobs):
        return DAYS
    return min(DAYS, (datetime.now(timezone.utc) - datetime.fromisoformat(last["started_at"])).days + MARGIN)


def _headings(box, days: int, known: set[str]) -> list[dict]:
    """The emails of the last days that may be about an application, the oldest first, without their text."""
    me = email_alerts.credentials()[0].lower()
    # All Mail has your drafts too, and Gmail doesn't give them IMAP's flag: only its own search leaves them out
    _, found = box.search(None, "X-GM-RAW", '"-in:draft"',
                          "SINCE", email_alerts._imap_date(date.today() - timedelta(days=days)))
    nums = [n.decode() for n in (found[0] or b"").split()]
    mails = []
    for start in range(0, len(nums), BATCH):
        _, data = box.fetch(",".join(nums[start:start + BATCH]), HEADERS)
        for about, raw in _parts(data):
            try:
                mail = _heading(about.split(" ", 1)[0], about, raw, me)
            except Exception:  # an email Python can't read: never the end of the check
                log.warning("Um email com cabeçalhos inválidos ficou por ler")
                continue
            if mail and mail["id"] not in known:
                mails.append(mail)
    return sorted(mails, key=lambda m: m["sent_at"])


def _open(box, mails: list[dict]) -> None:
    """Reads the text of these emails, and what each says."""
    for start in range(0, len(mails), BODIES):
        batch = {m["num"]: m for m in mails[start:start + BODIES]}
        for about, raw in _parts(box.fetch(",".join(batch), f"(BODY.PEEK[]<0.{MAX_BYTES}>)")[1]):
            mail = batch[about.split(" ", 1)[0]]
            mail["text"] = ""
            try:
                mail["text"] = _body(_parse(raw), mail["label"])
            except Exception:
                log.warning("Um email ficou por ler", exc_info=True)
            mail["kind"] = "" if mail["direction"] == "out" else classify(mail["subject"], mail["text"])


def _place(apps: _Applications, mail: dict) -> tuple[dict | None, bool]:
    """(the application of an email, surely?), adding the one it brings. (None, _): it isn't about any."""
    company, title = read(mail, mail["text"])
    job, sure = apps.find(mail, company, title)
    if job is None:
        return (apps.add(mail, company, title) if sure else None), True
    if mail["direction"] == "in" and mail["label"] not in PLATFORMS and mail["thread"] not in apps.threads:
        applied = about_an_application(mail["subject"], mail["text"])
        robot = mail["bulk"] or bool(_ROBOT.search(mail["sender"].split("@")[0]))
        if not (applied or _about_work(mail) or not robot and _ABOUT_APPLYING.search(normalize(mail["text"]))):
            return None, False  # the company's, but about something else
        if robot and mail["kind"] == "outra" and (mail["bulk"] or not applied):
            return None, False  # its newsletter
        if mail["bulk"] and mail["kind"] in ("pedido", "entrevista"):  # an invitation, or advice on interviews?
            return (job if applied else None), False
    if not sure and (mail["kind"] in ("recebida", "vista") or mail["label"] in BOARDS and mail["kind"] == "outra"):
        return None, False  # an automatic "we got it" isn't worth asking you whose it is
    return job, sure


def _read(db: Database, days: int) -> int:
    apps, new = _Applications(db), 0
    unread = "" if db.last_run("replies", ok=True) else (
        datetime.now(timezone.utc) - timedelta(days=OLD_NEWS)).isoformat(timespec="seconds")
    with email_alerts.mailbox() as box:
        mails = _headings(box, days, db.reply_ids())
        for _ in range(2):  # the second time, the emails of a thread that a later one tied to a job
            wanted = [m for m in mails if "kept" not in m and (apps.may_know(m) or "text" not in m and (
                m["label"] in PLATFORMS or _about_work(m)))]
            _open(box, [m for m in wanted if "text" not in m])
            for mail in wanted:
                if "text" not in mail:
                    continue  # Gmail didn't send it
                job, sure = _place(apps, mail)
                if job is None:
                    continue
                mail["kept"] = True
                new += db.add_reply({k: mail[k] for k in ("id", "thread", "direction", "sender", "name", "subject", "text",
                                                          "kind", "sent_at")} | {"job_uid": job["uid"], "sure": int(sure), "seen": int(mail["sent_at"] < unread)})
                if sure:
                    apps.keep(mail, job["uid"])
                    job["status"] = _follow(db, job["uid"])
    return new


def check(db: Database) -> int:
    """Looks for new replies; returns how many emails joined. SourceSkipped without Gmail's keys, RuntimeError
    (with a message for the page) when Gmail can't be read."""
    email_alerts.credentials()
    started = _now()
    run = {"source": "replies", "started_at": started}
    try:
        new = _read(db, _window(db, [job for job in db.all_jobs() if job["status"] in APPLIED]))
    except (RuntimeError, imaplib.IMAP4.error) as exc:
        message = str(exc) if isinstance(exc, RuntimeError) else t("O Gmail não respondeu como esperado. Tenta daqui a pouco.")
        db.add_run(**run, finished_at=_now(), status="error", message=message)
        raise RuntimeError(message) from exc
    db.add_run(**run, finished_at=_now(), status="ok", message="", new=new)
    return new


def correct(db: Database, reply_id: str, job_uid: str | None = None, kind: str | None = None, ignored: bool = False) -> bool:
    """What you corrected in an email (db.set_reply); the applications the emails brought follow it."""
    before = {m["id"]: m["job_uid"] for m in db.replies()}.get(reply_id)
    if not db.set_reply(reply_id, job_uid, kind, ignored):
        return False
    for uid in {before, job_uid} - {None}:
        _follow(db, uid)
    return True


# --- a reply, left in Gmail's drafts ------------------------------------------------------------------------------

def answerable(mails: list[dict]) -> dict | None:
    """The email a reply answers: the conversation's last one that isn't from an automatic address (yours: you write
    again to the same people). None when there is no one to write to."""
    return next((m for m in reversed(mails) if m["direction"] == "out" or not _ROBOT.search(m["sender"].split("@")[0])), None)


def _answer(original: EmailMessage, yours: bool, text: str) -> EmailMessage:
    """The email that answers this one (its headers), in the same Gmail conversation."""
    me = email_alerts.credentials()[0]
    header = original["To"] if yours else original["Reply-To"] or original["From"]
    to = [Address(username=a.username, domain=a.domain) for a in getattr(header, "addresses", ())
          if a.domain and a.addr_spec.lower() != me.lower()]
    if not to:
        raise ValueError("no one to write to")
    subject = " ".join(str(original["Subject"] or "").split())
    ids = [re.findall(r"<[^<>\s]+>", str(original[name] or "")) for name in ("References", "Message-ID")]
    msg = EmailMessage()
    msg["From"], msg["To"] = me, to
    msg["Subject"] = subject if re.match(r"re:", subject, re.I) else f"Re: {subject}".strip()
    msg["Date"] = format_datetime(datetime.now(timezone.utc))
    if ids[1]:
        msg["In-Reply-To"] = ids[1][0]
        msg["References"] = " ".join(ids[0][-10:] + ids[1][:1])  # the last ones are enough to find the conversation
    msg.set_content(text)
    return msg


def draft(mail: dict, text: str) -> str:
    """Leaves the reply to this email in Gmail's drafts, for you to check and send there; returns who it is for. The
    mailbox is still open read-only: APPEND adds the draft, and nothing here can send, change or delete an email.
    SourceSkipped without Gmail's keys, RuntimeError (with a message for the page) when it couldn't be kept."""
    try:
        with email_alerts.mailbox() as box:
            _, found = box.search(None, "X-GM-MSGID", str(int(mail["id"], 16)))
            nums = (found[0] or b"").split()
            if not nums:
                raise RuntimeError(t("Este email já não está no teu Gmail."))
            [(_, raw)] = _parts(box.fetch(nums[0].decode(), "(BODY.PEEK[HEADER.FIELDS (FROM REPLY-TO TO SUBJECT "
                                                            "MESSAGE-ID REFERENCES)])")[1])
            msg = _answer(_parse(raw), mail["direction"] == "out", text)
            drafts = email_alerts.folder(box, r"\Drafts")
            # without a folder, imaplib would leave it in the inbox. No line limit: Python writes a longer Message-ID
            # as an encoded word, which matches no conversation
            kept = drafts and box.append(drafts, r"(\Draft)", None, msg.as_bytes(
                policy=email.policy.SMTP.clone(max_line_length=None)))[0] == "OK"
    except (imaplib.IMAP4.error, ValueError) as exc:
        raise RuntimeError(t("Não foi possível guardar o rascunho no Gmail. Responde lá diretamente.")) from exc
    if not kept:
        raise RuntimeError(t("Não foi possível guardar o rascunho no Gmail. Responde lá diretamente."))
    return ", ".join(a.addr_spec for a in msg["To"].addresses)


# --- for the page and the notification ----------------------------------------------------------------------------

def kind_label(kind: str) -> str:
    return {"recebida": t("candidatura recebida"), "vista": t("candidatura vista"), "entrevista": t("entrevista"), "pedido": t("pedem informação"),
            "rejeicao": t("rejeição")}.get(kind) or t("resposta")


def _suggest(mails: list[dict], job: dict) -> dict:
    """Where it stands (outcome), and the status that suggests, unless it makes no sense from the current one. named:
    the email names this job (another of the company's, one JobRadar doesn't know, may be the one it is about)."""
    stands = outcome(mails)
    last = next((m for m in reversed(mails) if m["direction"] == "in" and m["kind"] == stands), None)
    target, sources = SUGGESTS.get(stands, (None, ()))
    yours = {"rejeitada": "rejeicao", "entrevista": "entrevista", "oferta": "oferta"}.get(job["status"])
    if target is None or job["status"] not in sources:
        return {"suggest": None, "named": False, "outcome": yours or stands}
    return {"suggest": target, "named": _named(job, f"{last['subject']} {last['text']}"), "outcome": stands}


def conversations(db: Database) -> dict:
    """One conversation per application, the latest first, and the emails waiting for you to say whose they are."""
    by_job: dict[str, list[dict]] = {}
    unsure = []
    for mail in db.replies():  # oldest first
        if mail["sure"]:
            by_job.setdefault(mail["job_uid"], []).append(mail)
        elif mail["direction"] == "in":
            unsure.insert(0, mail)
    found = []
    for uid, mails in by_job.items():
        job = db.get(uid)
        if job:
            found.append({"job": {k: job[k] for k in ("uid", "title", "company", "status", "url", "applied_at", "source", "untitled")},
                          "mails": mails, "answer": (answerable(mails) or {}).get("id"), "unseen": sum(m["direction"] == "in" and not m["seen"] for m in mails),
                          **_suggest(mails, job)})
    found.sort(key=lambda c: c["mails"][-1]["sent_at"], reverse=True)
    return {"conversations": found, "unsure": unsure, "last": db.last_run("replies")}


def new_since(db: Database, since: str) -> list[str]:
    """A line per reply found at or after `since` (a refresh's start), for the notification: who, and what it says."""
    order = ("entrevista", "pedido", "rejeicao", "outra", "recebida", "vista")
    boards = BOARDS | {""}  # they only repeat that you applied
    mails = [m for m in db.replies() if m["direction"] == "in" and m["found_at"] >= since and not (
        m["kind"] in ("recebida", "vista") and label(m["sender"].split("@")[-1]) in boards)]
    mails.sort(key=lambda m: (order.index(m["kind"]), not m["sure"]))
    return [f"{(db.get(m['job_uid']) or {}).get('company') or m['name'] or m['sender']}: {kind_label(m['kind'])}" if m["sure"]
            else f"{m['name'] or m['sender']}: {t('por confirmar')}" for m in mails]
