"""Google Gemini through its REST API, with a (free) key from Google AI Studio.

  POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
The key goes in the x-goog-api-key header, never in the URL, so it can't end up in
logs or error messages. Plain httpx, which the project already uses: no extra SDK.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import wave
from collections.abc import Iterator

import httpx

from .i18n import t

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# the voice while it is being made: one server-sent event per piece of audio
STREAM = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
VOICE_MODEL = "gemini-3.8-flash-lite-tts"
MODELS = "https://generativelanguage.googleapis.com/v1beta/models"
# the text models worth offering: gemini-3.5-flash-lite, gemini-3.8-flash, gemini-3.1-pro-preview...
MODEL_RE = re.compile(r"^gemini-(\d+(?:\.\d+)?)-(flash-lite|flash|pro)(-preview)?$")


class GeminiError(RuntimeError):
    """Gemini answered with an error, blocked the request or returned no text."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status  # the HTTP status when Gemini answered with an error


BUSY = (429, 503)  # out of free quota (counted per model) or overloaded: another model may still answer


def _fail(resp: httpx.Response) -> GeminiError:
    if resp.status_code == 429:
        return GeminiError(t("Atingiste o limite do plano gratuito do Gemini. Tenta daqui a uns minutos."), 429)
    if resp.status_code == 503:  # "The model is overloaded": it passes on its own
        return GeminiError(t("O Gemini está com muita procura neste momento. Tenta daqui a uns minutos."), 503)
    if resp.status_code in (401, 403):
        return GeminiError(t("A GEMINI_API_KEY foi recusada. Cria uma chave nova no Google AI Studio."))
    try:
        detail = resp.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = ""
    return GeminiError(t("A API do Gemini respondeu com o erro {code}. {detail}", code=resp.status_code, detail=detail).strip())


def generate(prompt: str, model: str, system: str = "", max_tokens: int = 8192,
             client: httpx.Client | None = None, api_key: str | None = None, pdf: bytes | None = None) -> str:
    parts: list[dict] = [{"text": prompt}]
    if pdf:  # Gemini reads the PDF itself (a CV): sent inline, base64
        parts.insert(0, {"inlineData": {"mimeType": "application/pdf", "data": base64.b64encode(pdf).decode()}})
    body: dict = {
        "contents": [{"role": "user", "parts": parts}],
        # thinking counts against this limit, so leave plenty of room for the answer
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    own = client is None
    # long answers (interview prep) take minutes: Flash thinks before writing
    client = client or httpx.Client(timeout=httpx.Timeout(300.0, connect=10.0))
    try:
        resp = client.post(API.format(model=model), json=body,
                           headers={"x-goog-api-key": api_key or os.environ.get("GEMINI_API_KEY", "")})
    except httpx.TimeoutException as exc:
        raise GeminiError(t("O Gemini demorou demasiado a responder. Tenta outra vez.")) from exc
    except httpx.HTTPError as exc:
        raise GeminiError(t("Sem ligação à API do Gemini.")) from exc
    finally:
        if own:
            client.close()
    if resp.is_error:
        raise _fail(resp)

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "?")
        raise GeminiError(t("O Gemini bloqueou o pedido ({reason}).", reason=reason))
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        raise GeminiError(t("O Gemini não devolveu texto ({reason}).", reason=candidates[0].get("finishReason", "?")))
    return text


EMBED_MODEL = "gemini-embedding-2"
EMBED = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
EMBED_SIZE = 768  # numbers per text: the model's 3072 take four times the space


def embed(texts: list[str], client: httpx.Client | None = None, api_key: str | None = None) -> list[list[float]]:
    """One vector per text, in the same order (at most 100 texts): texts about the same thing get close vectors,
    in any language. The model reads what a text is for in the text itself ("task: search result | query: ...")."""
    name = f"models/{EMBED_MODEL}"
    body = {"requests": [{"model": name, "content": {"parts": [{"text": text}]}, "outputDimensionality": EMBED_SIZE}
                         for text in texts]}
    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0))
    try:
        resp = client.post(EMBED.format(model=EMBED_MODEL), json=body,
                           headers={"x-goog-api-key": api_key or os.environ.get("GEMINI_API_KEY", "")})
    except httpx.TimeoutException as exc:
        raise GeminiError(t("O Gemini demorou demasiado a responder. Tenta outra vez.")) from exc
    except httpx.HTTPError as exc:
        raise GeminiError(t("Sem ligação à API do Gemini.")) from exc
    finally:
        if own:
            client.close()
    if resp.is_error:
        raise _fail(resp)
    try:
        vectors = [e.get("values") for e in resp.json().get("embeddings") or []]
    except (ValueError, AttributeError, TypeError):  # a 200 that isn't the JSON of an answer
        vectors = []
    if len(vectors) != len(texts) or not all(vectors):
        raise GeminiError(t("O Gemini não devolveu texto ({reason}).", reason="embeddings"))
    return vectors


def _speech_body(text: str, voice: str) -> dict:
    """Only the text goes: the speech models read instructions aloud and refuse a systemInstruction."""
    return {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}


def _pcm(audio: dict) -> tuple[int, bytes]:
    """(sample rate, 16-bit mono PCM) of one inlineData: raw L16 as it is, or a WAV without its header."""
    data = base64.b64decode(audio.get("data") or "")
    if data.startswith(b"RIFF"):
        with wave.open(io.BytesIO(data)) as w:
            return w.getframerate(), w.readframes(w.getnframes())
    rate = re.search(r"rate=(\d+)", audio.get("mimeType", ""))
    return (int(rate.group(1)) if rate else 24000), data


def speak_stream(text: str, voice: str = "Charon", model: str = VOICE_MODEL, client: httpx.Client | None = None,
                 api_key: str | None = None) -> Iterator[tuple[int, bytes]]:
    """The text read aloud while Gemini makes it: (sample rate, 16-bit mono PCM) pieces, the first within a
    second or so, instead of the whole answer's WAV at the end (streamGenerateContent, as server-sent events).
    An error before the first piece raises GeminiError when the first piece is asked for, so the caller can
    still answer with an HTTP error; one later just ends the stream."""
    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))
    try:
        with client.stream("POST", STREAM.format(model=model), json=_speech_body(text, voice),
                           headers={"x-goog-api-key": api_key or os.environ.get("GEMINI_API_KEY", "")}) as resp:
            if resp.is_error:
                resp.read()
                raise _fail(resp)
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:])
                except ValueError:
                    continue
                candidates = event.get("candidates") or [{}]
                for part in (candidates[0].get("content") or {}).get("parts") or []:
                    if "inlineData" in part:
                        rate, pcm = _pcm(part["inlineData"])
                        if pcm:
                            yield rate, pcm
    except httpx.TimeoutException as exc:
        raise GeminiError(t("O Gemini demorou demasiado a responder. Tenta outra vez.")) from exc
    except httpx.HTTPError as exc:
        raise GeminiError(t("Sem ligação à API do Gemini.")) from exc
    finally:
        if own:
            client.close()


def speak(text: str, voice: str = "Charon", model: str = VOICE_MODEL,
          client: httpx.Client | None = None, api_key: str | None = None) -> bytes:
    """The text read aloud by one of Gemini's voices (Charon: a man's), as a WAV, all at once. The app plays
    speak_stream() as it comes, and falls back to this when the stream can't start."""
    body = _speech_body(text, voice)
    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))
    try:
        resp = client.post(API.format(model=model), json=body,
                           headers={"x-goog-api-key": api_key or os.environ.get("GEMINI_API_KEY", "")})
    except httpx.TimeoutException as exc:
        raise GeminiError(t("O Gemini demorou demasiado a responder. Tenta outra vez.")) from exc
    except httpx.HTTPError as exc:
        raise GeminiError(t("Sem ligação à API do Gemini.")) from exc
    finally:
        if own:
            client.close()
    if resp.is_error:
        raise _fail(resp)

    candidates = resp.json().get("candidates") or [{}]
    parts = (candidates[0].get("content") or {}).get("parts") or []
    audio = next((p["inlineData"] for p in parts if "inlineData" in p), None)
    if audio is None:
        raise GeminiError(t("O Gemini não devolveu texto ({reason}).", reason=candidates[0].get("finishReason", "?")))
    data = base64.b64decode(audio["data"])
    if data.startswith(b"RIFF"):  # already a WAV
        return data
    # raw 16-bit mono PCM ("audio/L16;codec=pcm;rate=24000"): give it a WAV header
    rate = re.search(r"rate=(\d+)", audio.get("mimeType", ""))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate.group(1)) if rate else 24000)
        w.writeframes(data)
    return out.getvalue()


def list_models(client: httpx.Client | None = None, api_key: str | None = None) -> list[str]:
    """The Gemini text models this key can use, as Google lists them today; [] if the list can't be read."""
    own = client is None
    client = client or httpx.Client(timeout=10.0)
    try:
        resp = client.get(MODELS, params={"pageSize": 200},
                          headers={"x-goog-api-key": api_key or os.environ.get("GEMINI_API_KEY", "")})
        resp.raise_for_status()
        models = resp.json().get("models") or []
    except (httpx.HTTPError, ValueError):
        return []
    finally:
        if own:
            client.close()
    names = [m.get("name", "").removeprefix("models/") for m in models
             if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    return [name for name in names if MODEL_RE.match(name)]
