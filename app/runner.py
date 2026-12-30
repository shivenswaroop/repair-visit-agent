from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langsmith import traceable

from app.agents.decision import rebuild_day_schedule
from app.config import ROOT
from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.graph import get_graph

SEED_PATH = ROOT / "data" / "mock_seed.json"
TEST_PATH = ROOT / "data" / "test_cases.json"
OUTPUT_DIR = ROOT / "outputs"


def load_seed() -> dict[str, Any]:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def reset_system() -> None:
    PostgresStore().reset_and_seed(load_seed())
    MongoStore().reset()


@traceable(name="run_visit_graph", run_type="chain")
def run_visit(visit_id: str, turns: list[dict[str, str]], test_case_id: int | None = None) -> dict[str, Any]:
    graph = get_graph()
    result = graph.invoke(
        {
            "visit_id": visit_id,
            "turns": turns,
            "transcript": [],
            "test_case_id": test_case_id,
        }
    )
    return dict(result)


def run_test_cases() -> dict[str, Any]:
    reset_system()
    cases = json.loads(TEST_PATH.read_text(encoding="utf-8"))
    results = []
    for case in cases:
        state = run_visit(case["visit_id"], case["turns"], test_case_id=case["id"])
        expect = case["expect"]
        checks = {
            "outcome_ok": expect.get("outcome") in {None, state.get("call_outcome")},
            "human_ok": ("human" not in expect) or (bool(state.get("needs_human")) == bool(expect.get("human"))),
            "urgent_ok": ("urgent" not in expect) or (bool(state.get("urgent")) == bool(expect.get("urgent"))),
            "rag_ok": ("rag_found" not in expect)
            or (bool((state.get("rag") or {}).get("found")) == bool(expect.get("rag_found"))),
            "slot_conflict_ok": ("slot_conflict" not in expect)
            or (bool((state.get("decision") or {}).get("slot_conflict")) == bool(expect.get("slot_conflict"))),
        }
        results.append(
            {
                "id": case["id"],
                "title": case["title"],
                "visit_id": case["visit_id"],
                "passed": all(checks.values()),
                "checks": checks,
                "call_outcome": state.get("call_outcome"),
                "needs_human": state.get("needs_human"),
                "human_reason": state.get("human_reason"),
                "agent_message": state.get("agent_message"),
                "details": state.get("details"),
                "rag": state.get("rag"),
                "decision": state.get("decision"),
                "transcript": state.get("transcript"),
            }
        )

    schedule = rebuild_day_schedule()
    payload = {
        "results": results,
        "passed": sum(1 for row in results if row["passed"]),
        "total": len(results),
        "schedule": schedule,
        "human_cases": MongoStore().human_cases(),
        "sample_mongo_document": MongoStore().sample_document(),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "test_results.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload
