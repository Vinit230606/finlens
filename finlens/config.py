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
    # Flash-Lite first: same answers in our tests, 1-3 s per call instead of ~30 s, and the free tier allows
    # only 20 requests/day on the Flash models. Flash stays as a fallback.
    "GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.6-flash,gemini-3.5-flash,gemini-3.1-flash-lite"
).split(",") if m.strip()]
EMBED_MODEL = _secret("EMBED_MODEL", "gemini-embedding-001")
USE_EMBEDDINGS = _secret("USE_EMBEDDINGS", "true").lower() in {"1", "true", "yes"}
# Gemini free tier: 100 embedded texts per minute and 1,000 per day. Live analyses of documents with more
# chunks than this use keyword-only (BM25) retrieval; precompute and eval wait for the quota window instead.
EMBED_MAX_CHUNKS = int(_secret("EMBED_MAX_CHUNKS", "100"))

# Private mode: a local model served by Ollama (https://ollama.com). Nothing leaves the machine.
DEFAULT_MODE = _secret("DEFAULT_MODE", "cloud").lower()          # "cloud" | "private"
OLLAMA_HOST = _secret("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
# 3B fits a 4 GB laptop GPU with room for the context; use qwen2.5:7b with 8 GB+ of VRAM for better accuracy.
OLLAMA_MODEL = _secret("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_EMBED_MODEL = _secret("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_NUM_CTX = int(_secret("OLLAMA_NUM_CTX", "12288"))  # enough for 4 statement pages; less VRAM than 16k

# SEC asks every client to identify itself: "Your Name your@email.com"
SEC_USER_AGENT = _secret("SEC_USER_AGENT", "")

# Abuse protection for the public demo
MAX_CALLS_PER_SESSION = int(_secret("MAX_CALLS_PER_SESSION", "40"))
MAX_CALLS_PER_DAY = int(_secret("MAX_CALLS_PER_DAY", "500"))
MAX_PAGES = int(_secret("MAX_PAGES", "600"))                   # large Indian annual reports run 400+ pages

CACHE_DIR = ROOT / ".cache"
SAMPLES_DIR = Path(_secret("SAMPLES_DIR", str(ROOT / "samples")))
CACHE_DIR.mkdir(exist_ok=True)

PIPELINE_VERSION = "1.0"


def refresh_from_secrets() -> None:
    """Re-read Streamlit secrets (called on every app run).

    The values above are read once, when this module is imported. On Streamlit Community Cloud, secrets saved
    after the app started reach st.secrets but not these constants, so the app kept saying "no key" until a
    restart. Environment variables still win, as in _secret(); without a secrets file nothing changes.
    """
    global GEMINI_API_KEY, GEMINI_MODELS, SEC_USER_AGENT, MAX_CALLS_PER_SESSION, MAX_CALLS_PER_DAY
    try:
        import streamlit as st

        secrets = {k: str(v).strip() for k, v in st.secrets.items() if not os.getenv(k)}
    except Exception:
        return
    if secrets.get("GEMINI_API_KEY"):
        GEMINI_API_KEY = secrets["GEMINI_API_KEY"]
    if secrets.get("GEMINI_MODELS"):
        GEMINI_MODELS = [m.strip() for m in secrets["GEMINI_MODELS"].split(",") if m.strip()]
    if secrets.get("SEC_USER_AGENT"):
        SEC_USER_AGENT = secrets["SEC_USER_AGENT"]
    if secrets.get("MAX_CALLS_PER_SESSION", "").isdigit():
        MAX_CALLS_PER_SESSION = int(secrets["MAX_CALLS_PER_SESSION"])
    if secrets.get("MAX_CALLS_PER_DAY", "").isdigit():
        MAX_CALLS_PER_DAY = int(secrets["MAX_CALLS_PER_DAY"])
