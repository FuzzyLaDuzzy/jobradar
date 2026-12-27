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

from . import gemini
from .db import Database
from .scoring import llm_settings
from .skills import CATALOG
from .text import contains_term, normalize

log = logging.getLogger("jobradar")

PASSAGE = 800  # characters: about a paragraph, one subject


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
    for term in set(_terms(question)):
        having = sum(term in doc for doc in docs)
        rarity = math.log(1 + (len(docs) - having + 0.5) / (having + 0.5))
        for i, doc in enumerate(docs):
            if term in doc:
                scores[i] += rarity * doc[term] * (k1 + 1) / (doc[term] + k1 * (1 - b + b * sizes[i] / average))
    return scores


def skill_lines(question: str, jobs: list[dict]) -> list[str]:
    """For the skills the question names, which ads name each: one line per ad with at least one of them. "Docker
    but not Angular" needs every right ad, and a search by likeness only brings the closest ones."""
    asked = normalize(question)
    skills = [(name, words) for name, _, words in CATALOG if any(contains_term(asked, w) for w in words)]
    if not skills:
        return []
    lines, unread = [], 0
    for job in jobs:
        text = normalize(f"{job.get('title') or ''}\n{job.get('description') or ''}")
        has = [any(contains_term(text, w) for w in words) for _, words in skills]
        if any(has):
            lines.append(" | ".join([job["uid"], *(f"{name}: {'sim' if yes else 'não'}"
                                                   for (name, _), yes in zip(skills, has))]))
        elif not (job.get("description") or "").strip():
            unread += 1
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
