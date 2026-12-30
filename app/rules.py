from __future__ import annotations

import re

DNC_PATTERNS = [
    r"do not call",
    r"don't call",
    r"dont call",
    r"stop calling",
    r"mat call",
    r"call mat",
]
URGENT_PATTERNS = [
    r"burning smell",
    r"smoke",
    r"spark",
    r"fire",
    r"jalan",
    r"धुआँ",
    r"जलने",
]
CANCEL_PATTERNS = [
    r"will not be home",
    r"won't be home",
    r"not be home",
    r"cancel",
    r"ghar pe nahi",
    r"nahi rahunga",
]
VAGUE_TIME_PATTERNS = [
    r"sometime",
    r"maybe",
    r"after lunch",
    r"later",
    r"kabhi bhi",
    r"jab mann",
]
QUESTION_PATTERNS = [
    r"how much",
    r"cost",
    r"price",
    r"kitna",
    r"charge",
]


def _match(text: str, patterns: list[str]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def classify_speech(text: str) -> str | None:
    if not text.strip():
        return None
    if _match(text, DNC_PATTERNS):
        return "dnc"
    if _match(text, URGENT_PATTERNS):
        return "urgent"
    if _match(text, QUESTION_PATTERNS):
        return "question"
    if _match(text, CANCEL_PATTERNS):
        return "cancel"
    if _match(text, VAGUE_TIME_PATTERNS):
        return "unclear"
    return None


def is_vague_time(text: str) -> bool:
    return _match(text, VAGUE_TIME_PATTERNS)
