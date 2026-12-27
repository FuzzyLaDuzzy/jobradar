"""The search in the text of the ads: passages, words, meaning, and the two together."""

import json
import math

import httpx
import pytest

from jobradar import gemini, search
from jobradar.db import Database
from jobradar.models import Job

NOW = "2026-12-27T09:00:00+00:00"


def ad(uid, description, title="Developer", company="Acme"):
    return {"uid": uid, "title": title, "company": company, "description": description}


# --- passages ---------------------------------------------------------------
def test_an_ad_without_text_has_no_passages():
    assert search.passages(ad("a", "")) == [] and search.passages(ad("a", None)) == []


def test_short_lines_share_a_passage_and_a_huge_line_is_split_without_losing_words():
    assert search.passages(ad("a", "Python\n\nDocker")) == ["Python\nDocker"]
    words = [f"palavra{i}" for i in range(700)]
    parts = search.passages(ad("a", " ".join(words)))
    assert all(len(p) <= search.PASSAGE for p in parts)
    assert " ".join(parts).split() == words
    assert [len(p) for p in search.passages(ad("a", "x" * 2000))] == [800, 800, 400]  # no space to split at


# --- words ------------------------------------------------------------------
def test_bm25_finds_the_word_without_its_accents_and_gives_nothing_to_the_rest():
    scores = search.bm25("que vagas dão formacao?", ["Salário e seguro", "Damos Formação contínua", ""])
    assert scores[1] > 0 and scores[0] == scores[2] == 0


def test_bm25_a_rare_word_counts_more_than_a_common_one():
    texts = ["equipa kafka", "equipa java", "equipa php", "equipa ruby"]
    scores = search.bm25("equipa kafka", texts)
    assert max(scores) == scores[0] and scores[1] == scores[2]


def test_bm25_no_texts():
    assert search.bm25("python", []) == []


# --- skills -----------------------------------------------------------------
def test_the_skills_a_question_names_are_checked_in_every_ad():
    jobs = [ad("a", "Docker e Linux"), ad("b", "Docker e Angular"), ad("c", "Angular"), ad("d", "Excel"),
            ad("e", "Docker"), {**ad("f", "Docker"), "active": 0}]
    assert search.skill_lines("quais pedem Docker mas não Angular?", jobs) == [
        "Angular: sim, Docker: sim: b",   # already sorted: the AI only picks a group
        "Angular: sim, Docker: não: c",
        "Angular: não, Docker: sim: a, e",
        "já não publicadas, fora da lista: 1"]   # f: only counted, or some answers brought it and others didn't
    assert search.skill_lines("which jobs train me?", jobs) == []


def test_a_skill_in_the_title_counts_and_an_ad_without_text_says_so():
    assert search.skill_lines("vagas de Java", [ad("a", "", title="Java Developer"), ad("b", "")]) == [
        "Java: sim: a", "por verificar, sem texto no anúncio: 1"]


# --- embeddings -------------------------------------------------------------
class Google:
    """A stand-in for Gemini's embeddings: a text's vector says which subjects it is about."""
    SUBJECTS = (("formação", "training", "aprender"), ("salário", "salary"), ("docker",))

    def __init__(self, status=200):
        self.status, self.requests, self.texts = status, [], []

    def __call__(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "quota"}})
        texts = [r["content"]["parts"][0]["text"] for r in json.loads(request.content)["requests"]]
        self.texts += texts
        return httpx.Response(200, json={"embeddings": [{"values": [
            *(2.0 if any(w in t.lower() for w in words) else 0.0 for words in self.SUBJECTS), 0.1]} for t in texts]})


@pytest.fixture
def google(monkeypatch, cfg):
    monkeypatch.setenv("GEMINI_API_KEY", "segredo")
    cfg["scoring"]["llm"]["provider"] = "gemini"
    return Google()


def add(db, external_id, description, title="Developer", company="Acme"):
    db.upsert(Job(source="lever:acme", external_id=external_id, company=company, title=f"{title} {external_id}",
                  location="Braga", url="https://jobs.lever.co/acme/1", description=description), 50, [], {}, NOW)


def test_embed_asks_in_one_request_and_keeps_the_key_out_of_the_url(make_client, google):
    vectors = gemini.embed(["training", "docker"], client=make_client(google))
    assert vectors == [[2.0, 0.0, 0.0, 0.1], [0.0, 0.0, 2.0, 0.1]]
    (request,) = google.requests
    assert str(request.url).endswith("/models/gemini-embedding-2:batchEmbedContents")
    assert request.headers["x-goog-api-key"] == "segredo" and "segredo" not in str(request.url)
    assert all(r["outputDimensionality"] == 768 and r["model"] == "models/gemini-embedding-2"
               for r in json.loads(request.content)["requests"])


def test_embed_with_a_vector_missing_is_an_error(make_client, google):
    client = make_client(lambda r: httpx.Response(200, json={"embeddings": []}))
    with pytest.raises(gemini.GeminiError):
        gemini.embed(["a"], client=client)


def test_index_pays_for_each_text_once(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    add(db, "2", "Bom salário")
    assert search.index(db, cfg, make_client(google)) == 2
    assert google.texts[0].startswith("title: Developer ") and "| text: " in google.texts[0]
    assert search.index(db, cfg, make_client(google)) == 0 and len(google.requests) == 1
    add(db, "2", "Bom salário e Docker")  # the ad changed: only it is asked again, and its old vector goes
    assert search.index(db, cfg, make_client(google)) == 1
    assert len(db.vectors()) == 2
    vector = search.unpack(next(iter(db.vectors().values())))
    assert math.isclose(sum(x * x for x in vector), 1, abs_tol=1e-6)  # ready to compare: length 1


def test_index_asks_for_at_most_100_texts_at_a_time_and_keeps_what_came(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    for n in range(101):
        add(db, str(n), f"Texto {n}")

    def second_fails(request):
        google.status = 429 if google.requests else 200
        return google(request)

    assert search.index(db, cfg, make_client(second_fails)) == 100  # out of quota: no error, the rest waits
    google.status = 200
    assert search.index(db, cfg, make_client(google)) == 1


def test_no_embeddings_with_claude_or_without_a_key(tmp_path, cfg, make_client, google, monkeypatch):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    cfg["scoring"]["llm"]["provider"] = "anthropic"
    assert search.index(db, cfg, make_client(google)) == 0
    cfg["scoring"]["llm"]["provider"] = "gemini"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert search.index(db, cfg, make_client(google)) == 0
    assert google.requests == []


def test_a_search_for_jobs_ends_with_the_ads_ready_to_search(tmp_path, cfg, monkeypatch):
    from jobradar import refresh

    db = Database(tmp_path / "t.db")
    seen = []
    monkeypatch.setattr(search, "index", lambda db, cfg, client=None: seen.append(client) or 0)
    refresh.score_new(cfg, db, "client")
    assert seen == ["client"]


# --- both together ----------------------------------------------------------
def found(db, cfg, question, client=None, **more):
    return search.find(question, search.searchable(db, cfg), db, cfg, client, **more)


def test_find_by_meaning_reaches_another_language(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "You get training from day one")
    add(db, "2", "Bom salário")
    search.index(db, cfg, make_client(google))
    uid, text = found(db, cfg, "que vagas dão formação?", make_client(google))[0]
    assert (uid, text) == ("lever:acme:1", "You get training from day one")
    assert google.texts[-1] == "task: search result | query: que vagas dão formação?"
    assert found(db, cfg, "que vagas dão formação?", make_client(google), ways=("words",)) == []


def test_find_puts_first_what_both_ways_agree_on(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "training")             # by meaning only
    add(db, "2", "formação e kafka")     # by both
    add(db, "3", "kafka")                # by the words only
    search.index(db, cfg, make_client(google))
    assert found(db, cfg, "formação kafka", make_client(google))[0][0] == "lever:acme:2"


@pytest.mark.parametrize("status", [429, 503, 500])
def test_find_still_works_by_the_words_when_gemini_fails(tmp_path, cfg, make_client, google, status):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    search.index(db, cfg, make_client(google))
    google.status = status
    assert found(db, cfg, "formação", make_client(google)) == [("lever:acme:1", "Damos formação")]


def test_find_reaches_a_new_ad_that_has_no_vector_yet(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    search.index(db, cfg, make_client(google))
    add(db, "2", "Kafka todos os dias")
    assert "lever:acme:2" in [uid for uid, _ in found(db, cfg, "kafka", make_client(google))]


def test_a_new_ad_with_no_vector_is_not_buried_by_ads_in_both_orders(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    for n in range(20):
        add(db, str(n), f"Pedimos experiência em Java {n}")
    search.index(db, cfg, make_client(google))
    add(db, "novo", "Trabalhas com Kafka")
    assert found(db, cfg, "experiência com kafka", make_client(google))[0][0] == "lever:acme:novo"


@pytest.mark.parametrize("body", ["<html>Sorry</html>", "[]", '{"embeddings": [null]}', '{"embeddings": 5}'])
def test_a_garbled_answer_of_the_embeddings_leaves_the_words(tmp_path, cfg, make_client, google, body):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    search.index(db, cfg, make_client(google))
    client = make_client(lambda r: httpx.Response(200, text=body))
    assert found(db, cfg, "formação", client) == [("lever:acme:1", "Damos formação")]


def test_find_asks_google_nothing_when_no_ad_has_a_vector(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "Damos formação")
    assert found(db, cfg, "formação", make_client(google)) and google.requests == []


def test_find_brings_at_most_two_passages_of_a_job_and_never_a_discarded_one(tmp_path, cfg, make_client, google):
    db = Database(tmp_path / "t.db")
    add(db, "1", "\n".join("kafka " + "x" * 700 for _ in range(5)))
    add(db, "2", "kafka")
    add(db, "3", "kafka", title="Outra")
    db.update("lever:acme:3", status="descartada")
    uids = [uid for uid, _ in found(db, cfg, "kafka")]
    assert uids.count("lever:acme:1") == 2 and uids.count("lever:acme:2") == 1 and "lever:acme:3" not in uids
    assert len(found(db, cfg, "kafka", limit=1)) == 1


@pytest.mark.parametrize("question", ["Que vagas são em empresas de videojogos?", "Which companies are in video games?"])
def test_filler_words_of_a_question_do_not_rank_an_ad(question):
    """Most ads are in English, so "que" was a rare word: any ad in Portuguese came before the right one."""
    scores = search.bm25(question, ["O que fazemos nas empresas em que estás, e que são de todos",
                                    "Which of the companies are in it", "We make great software"])
    assert scores == [0, 0, 0]
