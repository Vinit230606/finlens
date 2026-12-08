"""Settings. Read from environment variables, .env (local) or Streamlit secrets (deployed)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _secret(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value:
        return value.strip()
    try:  # Streamlit Community Cloud stores secrets here
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return default


GEMINI_API_KEY = _secret("GEMINI_API_KEY")
GEMINI_MODELS = [m.strip() for m in _secret(
    "GEMINI_MODELS", "gemini-flash-latest,gemini-2.5-flash,gemini-flash-lite-latest").split(",") if m.strip()]
EMBED_MODEL = _secret("EMBED_MODEL", "gemini-embedding-001")
USE_EMBEDDINGS = _secret("USE_EMBEDDINGS", "true").lower() in {"1", "true", "yes"}
# Gemini free tier: 100 embedded texts per minute. Live analyses of bigger documents use BM25 only;
# precompute and eval wait for the quota window instead.
EMBED_REQUESTS_PER_MIN = int(_secret("EMBED_REQUESTS_PER_MIN", "100"))

# SEC asks every client to identify itself: "Your Name your@email.com"
SEC_USER_AGENT = _secret("SEC_USER_AGENT", "")

# Abuse protection for the public demo
MAX_CALLS_PER_SESSION = int(_secret("MAX_CALLS_PER_SESSION", "40"))
MAX_CALLS_PER_DAY = int(_secret("MAX_CALLS_PER_DAY", "500"))
MAX_PAGES = int(_secret("MAX_PAGES", "400"))

CACHE_DIR = ROOT / ".cache"
SAMPLES_DIR = Path(_secret("SAMPLES_DIR", str(ROOT / "samples")))
CACHE_DIR.mkdir(exist_ok=True)

PIPELINE_VERSION = "1.0"
