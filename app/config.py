from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

VISIT_DATE = os.getenv("VISIT_DATE", "2026-12-30")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
CHROMA_DIR = str(ROOT / os.getenv("CHROMA_DIR", ".chroma"))

POSTGRES = {
    "host": os.getenv("POSTGRES_HOST", "127.0.0.1"),
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB", "repair_visits"),
    "user": os.getenv("POSTGRES_USER", "repair"),
    "password": os.getenv("POSTGRES_PASSWORD", "repair"),
}

MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27018")
MONGO_DB = os.getenv("MONGO_DB", "repair_visits")

SLOTS = ["09:00-11:00", "11:00-13:00", "13:00-15:00", "15:00-17:00"]

IVR_PROMPT = (
    "Hello, this is HomeFix Care calling about tomorrow's repair visit. "
    "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
)
