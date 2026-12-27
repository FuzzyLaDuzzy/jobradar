"""The search in the text of the ads, for Bliss (the "retrieval" of a RAG: the AI answers from what is found here).

Each ad is cut into passages. A question ranks them by its words (bm25) and by its meaning (Gemini's embeddings).
A question that names skills gets, besides, an exact answer: which ads name each one (skill_lines).
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from array import array
from collections import Counter
from operator import mul

from . import gemini
from .db import Database
from .scoring import llm_settings
from .skills import CATALOG
from .text import contains_term, normalize

log = logging.getLogger("jobradar")

PASSAGE = 800  # characters: about a paragraph, one subject
# words of a question that say nothing of its subject. Being rare doesn't tell them apart: with most ads in English,
# "que" is a rare word, and any ad in Portuguese would come first
FILLER = set("""a o as os um uma de do da dos das em no na nos nas ao aos e ou que qual quais quem onde como quando
com sem por para pelo pela se sao ser estar esta estao tem ter teria ha nao so mais mas me meu minha eu isto
vaga vagas emprego empregos empresa empresas oferta ofertas anuncio anuncios pede pedem oferece oferecem
the an of in on at to for from with without by and or but not is are be was do does have has had can could would
i me my it its this that these those which what who where when how any some there
job jobs company companies ad ads ask asks offer offers""".split())


def passages(job: dict) -> list[str]:
    """The ad's text in pieces of at most PASSAGE characters: whole lines together, a longer line cut at a space."""
    parts: list[str] = []
    for line in (job.get("description") or "").splitlines():
        line = line.strip()
        while line:
            cut = len(line) if len(line) <= PASSAGE else line.rfind(" ", 0, PASSAGE + 1)
            piece, line = line[:cut if cut > 0 else PASSAGE], line[cut if cut > 0 else PASSAGE:].strip()
            if parts and len(parts[-1]) + 1 + len(piece) <= PASSAGE:
                parts[-1] += "\n" + piece
            else:
                parts.append(piece)
    return parts


def _terms(text: str) -> list[str]:
    """The words, without accents; "c#", "c++" and "node.js" stay whole."""
    return [w.rstrip(".") for w in re.findall(r"[a-z0-9][a-z0-9+#.]*", normalize(text))]


def bm25(question: str, texts: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """How well each text matches the question's words. A rare word counts more, a repeated one less each time,
    and a long text has no advantage. 0: no word in common."""
    docs = [Counter(_terms(text)) for text in texts]
    sizes = [sum(doc.values()) for doc in docs]
    average = sum(sizes) / len(docs) if any(sizes) else 1
    scores = [0.0] * len(docs)
    for term in set(_terms(question)) - FILLER:
        having = sum(term in doc for doc in docs)
        rarity = math.log(1 + (len(docs) - having + 0.5) / (having + 0.5))
        for i, doc in enumerate(docs):
            if term in doc:
                scores[i] += rarity * doc[term] * (k1 + 1) / (doc[term] + k1 * (1 - b + b * sizes[i] / average))
    return scores


def skill_lines(question: str, jobs: list[dict]) -> list[str]:
    """For the skills the question names, which ads name each: one line per answer ("Docker: sim, Angular: não"), with
    all its published ads. "Docker but not Angular" needs every right ad, and a search by likeness only brings the
    closest ones.
    Sorted here because the AI, given a line per ad, picked different ads each time."""
    asked = normalize(question)
    skills = [(name, words) for name, _, words in CATALOG if any(contains_term(asked, w) for w in words)]
    if not skills:
        return []
    groups: dict[tuple, list[str]] = {}
    unread = closed = 0
    for job in jobs:
        text = normalize(f"{job.get('title') or ''}\n{job.get('description') or ''}")
        has = [any(contains_term(text, w) for w in words) for _, words in skills]
        if any(has):
            if job.get("active", True):
                groups.setdefault(tuple(has), []).append(job["uid"])
            else:
                closed += 1
        elif not (job.get("description") or "").strip():
            unread += 1
    lines = []
    for has, uids in sorted(groups.items(), reverse=True):
        answer = ", ".join(f"{name}: {'sim' if yes else 'não'}" for (name, _), yes in zip(skills, has))
        lines.append(f"{answer}: {', '.join(uids)}")
    if closed:
        lines.append(f"já não publicadas, fora da lista: {closed}")
    return lines + ([f"por verificar, sem texto no anúncio: {unread}"] if unread else [])


# --- meaning ----------------------------------------------------------------
def searchable(db: Database, cfg: dict) -> list[dict]:
    """The jobs Bliss talks about: the ones in the lists, without the discarded."""
    return [j for j in db.all_jobs(cfg.get("search")) if j["status"] != "descartada"]


def _document(job: dict, passage: str) -> str:
    """A passage as the model wants a document: with its title, so "we use it daily" still says which job it is."""
    return f"title: {job.get('title') or 'none'} ({job.get('company') or '-'}) | text: {passage}"


def _hash(document: str) -> str:
    return hashlib.sha256(f"{gemini.EMBED_MODEL}:{gemini.EMBED_SIZE}:{document}".encode()).hexdigest()


def _pack(vector: list[float]) -> bytes:
    """Length 1, so comparing two vectors is only a sum of products."""
    length = math.sqrt(sum(x * x for x in vector)) or 1
    return array("f", (x / length for x in vector)).tobytes()


def unpack(blob: bytes) -> array:
    return array("f", blob)


def _has_embeddings(cfg: dict) -> bool:
    """Only with Gemini chosen: with Claude, no question or ad goes to Google."""
    return llm_settings(cfg)["provider"] == "gemini" and bool(os.environ.get("GEMINI_API_KEY"))


def index(db: Database, cfg: dict, client=None) -> int:
    """Asks for the vectors that are missing and forgets those of ads that changed or left. Returns how many came;
    out of quota or offline, the rest wait for the next search."""
    if not _has_embeddings(cfg):
        return 0
    documents = {_hash(d): d for job in searchable(db, cfg) for d in (_document(job, p) for p in passages(job))}
    have = db.vectors().keys()
    db.forget_vectors(have - documents.keys())
    missing = [h for h in documents if h not in have]
    done = 0
    for start in range(0, len(missing), 100):  # Gemini's limit for one request
        batch = missing[start:start + 100]
        try:
            vectors = gemini.embed([documents[h] for h in batch], client=client)
        except gemini.GeminiError as exc:
            log.warning("O resto da pesquisa por significado fica para a próxima procura: %s", exc)
            break
        db.save_vectors(dict(zip(batch, map(_pack, vectors))))
        done += len(batch)
    return done


# --- both together ----------------------------------------------------------
def _by_meaning(question: str, hashes: list[str], db: Database, cfg: dict, client) -> list[float | None]:
    """How close each passage is to the question (None: no vector yet). All None when Gemini can't answer."""
    vectors = db.vectors() if _has_embeddings(cfg) else {}
    if not any(h in vectors for h in hashes):
        return [None] * len(hashes)
    try:
        asked = unpack(_pack(gemini.embed([f"task: search result | query: {question}"], client=client)[0]))
    except gemini.GeminiError as exc:
        log.warning("O Bliss pesquisou só pelas palavras: %s", exc)
        return [None] * len(hashes)
    # ponytail: compares with every passage (some hundreds: milliseconds); a vector index if it reaches tens of thousands
    return [sum(map(mul, asked, unpack(vectors[h]))) if h in vectors else None for h in hashes]


def find(question: str, jobs: list[dict], db: Database, cfg: dict, client=None, limit: int = 12,
         ways: tuple[str, ...] = ("words", "meaning")) -> list[tuple[str, str]]:
    """The passages that answer the question best, as (uid, passage). Each way puts them in its own order, and the
    two are joined by position (reciprocal rank fusion), because their scores aren't on the same scale."""
    texts = [(job, p) for job in jobs for p in passages(job)]
    documents = [_document(job, p) for job, p in texts]
    orders = []
    if "words" in ways:
        orders.append([score or None for score in bm25(question, documents)])
    if "meaning" in ways:
        orders.append(_by_meaning(question, [_hash(d) for d in documents], db, cfg, client))
    points: Counter = Counter()
    for scores in orders:
        ranked = sorted((i for i, s in enumerate(scores) if s is not None), key=lambda i: -scores[i])
        for place, i in enumerate(ranked, 1):
            points[i] += 1 / (60 + place)
            # no vector yet (a new ad): its place by the words counts twice, or any ad in both orders would pass it
            if scores is orders[0] and len(orders) == 2 and orders[1][i] is None and any(orders[1]):
                points[i] += 1 / (60 + place)
    found: list[tuple[str, str]] = []
    per_job: Counter = Counter()
    for i, _ in points.most_common():
        uid = texts[i][0]["uid"]
        if per_job[uid] < 2 and len(found) < limit:  # two passages say enough of one job: room for the others
            per_job[uid] += 1
            found.append((uid, texts[i][1]))
    return found
