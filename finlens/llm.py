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


class GeminiLLM:
    def __init__(self, api_key: str | None = None, models: list[str] | None = None,
                 budget: Budget | None = None, daily: DailyCounter | None = GLOBAL_DAILY):
        from google import genai

        key = api_key or config.GEMINI_API_KEY
        if not key:
            raise LLMError("GEMINI_API_KEY is not set.")
        self.client = genai.Client(api_key=key)
        self.models = models or config.GEMINI_MODELS
        self.budget = budget
        self.daily = daily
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
        for idx in range(self._active, len(self.models)):
            model = self.models[idx]
            for attempt in range(3):
                try:
                    resp = self.client.models.generate_content(model=model, contents=contents, config=cfg)
                    self._active, self.last_model = idx, model
                    return resp
                except errors.ClientError as e:
                    last = e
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
            for attempt in range(3):
                try:
                    res = self.client.models.embed_content(
                        model=config.EMBED_MODEL, contents=batch,
                        config=types.EmbedContentConfig(task_type=task, output_dimensionality=dim))
                    vectors.extend(e.values for e in res.embeddings)
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(3 * (attempt + 1))
        arr = np.asarray(vectors, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        return arr / np.clip(norms, 1e-8, None)
