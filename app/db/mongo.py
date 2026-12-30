from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, MongoClient

from app.config import MONGO_DB, MONGO_URI


class MongoStore:
    def __init__(self) -> None:
        self.client = MongoClient(MONGO_URI)
        self.db = self.client[MONGO_DB]
        self.transcripts = self.db["call_transcripts"]
        self.extractions = self.db["extracted_details"]
        self.decisions = self.db["agent_decisions"]
        self._ensure_indexes()

    def _ensure_indexes(self) -> None:
        self.transcripts.create_index([("visit_id", ASCENDING), ("created_at", ASCENDING)])
        self.decisions.create_index([("needs_human", ASCENDING), ("created_at", ASCENDING)])

    def reset(self) -> None:
        self.transcripts.delete_many({})
        self.extractions.delete_many({})
        self.decisions.delete_many({})

    def save_transcript(self, doc: dict[str, Any]) -> str:
        payload = {**doc, "created_at": datetime.now(timezone.utc)}
        result = self.transcripts.insert_one(payload)
        return str(result.inserted_id)

    def save_extraction(self, doc: dict[str, Any]) -> str:
        payload = {**doc, "created_at": datetime.now(timezone.utc)}
        result = self.extractions.insert_one(payload)
        return str(result.inserted_id)

    def save_decision(self, doc: dict[str, Any]) -> str:
        payload = {**doc, "created_at": datetime.now(timezone.utc)}
        result = self.decisions.insert_one(payload)
        return str(result.inserted_id)

    def human_cases(self) -> list[dict[str, Any]]:
        rows = list(self.decisions.find({"needs_human": True}).sort("created_at", -1))
        for row in rows:
            row["_id"] = str(row["_id"])
            if "created_at" in row:
                row["created_at"] = row["created_at"].isoformat()
        return rows

    def sample_document(self) -> dict[str, Any] | None:
        row = self.decisions.find_one(sort=[("created_at", -1)])
        if not row:
            row = self.transcripts.find_one(sort=[("created_at", -1)])
        if not row:
            return None
        row["_id"] = str(row["_id"])
        if "created_at" in row:
            row["created_at"] = row["created_at"].isoformat()
        return row
