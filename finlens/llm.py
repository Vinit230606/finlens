"""Gemini wrapper: structured JSON output, embeddings, retries, model fallback, call budget."""
from __future__ import annotations

import threading
import time
from datetime import date
from typing import TypeVar

import numpy as np
from pydantic import BaseModel, ValidationError

from . import config

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


class Budget:
    """Counts LLM calls so one visitor can't burn the whole free-tier quota."""

    def __init__(self, max_calls: int):
        self.max_calls = max_calls
        self.used = 0

    def consume(self, n: int = 1) -> None:
        if self.used + n > self.max_calls:
            raise BudgetExceeded(
                f"This demo session has used its {self.max_calls} AI calls. "
                "Refresh later, or run FinLens locally with your own key.")
        self.used += n


class DailyCounter:
    """Process-wide daily cap shared by every visitor of the deployed app."""

    def __init__(self, max_calls: int):
        self.max_calls = max_calls
        self.day = date.today()
        self.used = 0
        self._lock = threading.Lock()

    def consume(self, n: int = 1) -> None:
        with self._lock:
            if date.today() != self.day:
                self.day, self.used = date.today(), 0
            if self.used + n > self.max_calls:
                raise BudgetExceeded("The demo's daily AI quota is used up. Please try again tomorrow, "
                                     "or browse the preloaded sample reports.")
            self.used += n


GLOBAL_DAILY = DailyCounter(config.MAX_CALLS_PER_DAY)


def _is_per_minute_quota(e: Exception) -> bool:
    """A 429 for a per-minute limit (waiting helps), not a per-day one (waiting doesn't)."""
    if getattr(e, "code", None) != 429:
        return False
    msg = str(e).lower()
    return "per day" not in msg and "perday" not in msg


class GeminiLLM:
    private = False
    QUOTA_WAIT_S = 61.0      # per-minute quota windows reset after a minute
    MAX_QUOTA_WAITS = 5      # per batch; then give up (e.g. the daily quota is gone)

    def __init__(self, api_key: str | None = None, models: list[str] | None = None,
                 budget: Budget | None = None, daily: DailyCounter | None = GLOBAL_DAILY,
                 wait_for_quota: bool = False):
        """wait_for_quota: on a per-minute embedding quota error, wait for the window to reset
        instead of failing. For offline jobs (precompute, eval), not for interactive visitors."""
        from google import genai

        key = api_key or config.GEMINI_API_KEY
        if not key:
            raise LLMError("GEMINI_API_KEY is not set.")
        self.client = genai.Client(api_key=key)
        self.models = models or config.GEMINI_MODELS
        self.budget = budget
        self.daily = daily
        self.wait_for_quota = wait_for_quota
        self.quota_waits = 0
        self.exhausted: set[str] = set()      # models whose daily quota is used up this session
        self._active = 0
        self.calls = 0
        self.last_model = ""

    # ------------------------------------------------------------------
    def _charge(self) -> None:
        if self.budget:
            self.budget.consume()
        if self.daily:
            self.daily.consume()
        self.calls += 1

    def _generate(self, contents, cfg):
        from google.genai import errors

        last: Exception | None = None
        # Every call starts from the preferred model: a transient 503 on it shouldn't downgrade the
        # rest of the session, or fail the call once the last fallback is busy too.
        for idx in range(len(self.models)):
            model = self.models[idx]
            if model in self.exhausted:
                continue
            for attempt in range(3):
                try:
                    resp = self.client.models.generate_content(model=model, contents=contents, config=cfg)
                    self._active, self.last_model = idx, model
                    return resp
                except errors.ClientError as e:
                    last = e
                    if e.code == 429 and "per day" in str(e).lower():
                        # Daily quota gone (free tier: 20 requests/day on Flash): retrying can't help
                        # today, so skip this model for the rest of the session.
                        self.exhausted.add(model)
                        break
                    if e.code == 429 and attempt < 2:
                        time.sleep(3 * (attempt + 1))
                        continue
                    if e.code in (404, 429):
                        break
                    raise LLMError(f"Gemini rejected the request: {e}") from e
                except errors.ServerError as e:
                    last = e
                    time.sleep(2 * (attempt + 1))
        raise LLMError(f"All Gemini models are unavailable right now ({last}).")

    def json(self, prompt: str, schema: type[T], system: str | None = None,
             temperature: float = 0.1) -> T:
        from google.genai import types

        self._charge()
        cfg = types.GenerateContentConfig(
            system_instruction=system, temperature=temperature,
            response_mime_type="application/json", response_schema=schema)
        resp = self._generate(prompt, cfg)
        try:
            return schema.model_validate_json(resp.text or "")
        except ValidationError:
            # One repair attempt: models occasionally truncate or add prose.
            self._charge()
            resp = self._generate(prompt + "\n\nReturn ONLY valid JSON matching the schema.", cfg)
            try:
                return schema.model_validate_json(resp.text or "")
            except ValidationError as e:
                raise LLMError("The model returned malformed JSON twice.") from e

    def embed(self, texts: list[str], task: str = "RETRIEVAL_DOCUMENT", dim: int = 768) -> np.ndarray:
        from google.genai import types

        vectors: list[list[float]] = []
        for i in range(0, len(texts), 100):  # API batch limit
            batch = [t[:6000] for t in texts[i:i + 100]]
            self._charge()
            attempt = waits = 0
            while True:
                try:
                    res = self.client.models.embed_content(
                        model=config.EMBED_MODEL, contents=batch,
                        config=types.EmbedContentConfig(task_type=task, output_dimensionality=dim))
                    vectors.extend(e.values for e in res.embeddings)
                    break
                except Exception as e:
                    if getattr(e, "code", None) == 429:
                        # Free tier: 100 embedded texts per minute. Retrying within the same
                        # minute can't succeed, so either wait for the window or fail fast.
                        if (not self.wait_for_quota or not _is_per_minute_quota(e)
                                or waits >= self.MAX_QUOTA_WAITS):
                            raise
                        waits += 1
                        self.quota_waits += 1
                        time.sleep(self.QUOTA_WAIT_S)
                        continue
                    attempt += 1
                    if attempt >= 3:
                        raise
                    time.sleep(3 * attempt)
        arr = np.asarray(vectors, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        return arr / np.clip(norms, 1e-8, None)


# ==========================================================================
# Private mode: local model via Ollama's HTTP API (no data leaves the machine)
# ==========================================================================
class OllamaLLM:
    """Same interface as GeminiLLM, backed by a local Ollama server."""

    private = True

    def __init__(self, host: str | None = None, model: str | None = None, embed_model: str | None = None,
                 budget: Budget | None = None, timeout: int = 600):
        self.host = (host or config.OLLAMA_HOST).rstrip("/")
        self.model = model or config.OLLAMA_MODEL
        self.embed_model = embed_model or config.OLLAMA_EMBED_MODEL
        self.budget = budget
        self.timeout = timeout
        self.calls = 0
        self.last_model = self.model

    # -- availability -------------------------------------------------------
    @staticmethod
    def status(host: str | None = None, model: str | None = None) -> tuple[bool, str]:
        """(ok, message). Checks the server is running and the chat model is pulled."""
        import requests

        host = (host or config.OLLAMA_HOST).rstrip("/")
        model = model or config.OLLAMA_MODEL
        try:
            r = requests.get(f"{host}/api/tags", timeout=1.5)
            r.raise_for_status()
        except Exception:
            return False, (f"Ollama isn't running at {host}. Install it from ollama.com, then run "
                           f"`ollama pull {model}` and `ollama pull {config.OLLAMA_EMBED_MODEL}`.")
        names = {m.get("name", "") for m in r.json().get("models", [])}
        if model not in names and f"{model}:latest" not in names:
            return False, f"Ollama is running but the model isn't downloaded. Run `ollama pull {model}`."
        return True, f"Local model {model} ready"

    # -- calls ----------------------------------------------------------------
    def _post(self, path: str, payload: dict) -> dict:
        import requests

        try:
            r = requests.post(f"{self.host}{path}", json=payload, timeout=self.timeout)
        except Exception as e:
            raise LLMError(f"Couldn't reach the local model at {self.host}: {e}") from e
        if r.status_code != 200:
            raise LLMError(f"Local model error ({r.status_code}): {r.text[:300]}")
        return r.json()

    def json(self, prompt: str, schema: type[T], system: str | None = None, temperature: float = 0.1) -> T:
        import json as _json

        schema_json = schema.model_json_schema()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        # Small models follow the format better when they also see the schema.
        messages.append({"role": "user", "content": f"{prompt}\n\nRespond ONLY with JSON matching this schema:\n"
                                                    f"{_json.dumps(schema_json)}"})
        payload = {"model": self.model, "messages": messages, "format": schema_json, "stream": False,
                   "options": {"temperature": temperature, "num_ctx": config.OLLAMA_NUM_CTX}}
        for attempt in range(2):
            if self.budget:
                self.budget.consume()
            self.calls += 1
            content = self._post("/api/chat", payload).get("message", {}).get("content", "")
            try:
                return schema.model_validate_json(content)
            except ValidationError:
                if attempt == 1:
                    raise LLMError("The local model returned malformed JSON twice.")
        raise LLMError("unreachable")

    def embed(self, texts: list[str], task: str = "RETRIEVAL_DOCUMENT", dim: int = 768) -> np.ndarray:
        prefix = ""
        if "nomic" in self.embed_model:  # nomic-embed-text expects task prefixes
            prefix = "search_query: " if task == "RETRIEVAL_QUERY" else "search_document: "
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 64):
            batch = [prefix + t[:6000] for t in texts[i:i + 64]]
            vectors.extend(self._post("/api/embed", {"model": self.embed_model, "input": batch})["embeddings"])
        arr = np.asarray(vectors, dtype=np.float32)
        return arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-8, None)


def make_llm(mode: str, budget: Budget | None = None):
    """'private' -> local Ollama model; anything else -> Gemini (cloud)."""
    if mode == "private":
        return OllamaLLM(budget=budget)
    return GeminiLLM(budget=budget)
