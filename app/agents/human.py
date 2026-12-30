from __future__ import annotations

from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.models import VisitState


def human_handoff(state: VisitState) -> VisitState:
    reason = state.get("human_reason") or "Needs a human coordinator."
    message = f"Handing this case to a human. Reason: {reason}"
    transcript = list(state.get("transcript") or [])
    transcript.append({"role": "agent", "text": message})
    state["transcript"] = transcript
    state["agent_message"] = message
    state["needs_human"] = True
    state["route"] = "human"

    if state.get("visit_id"):
        PostgresStore().update_visit(state["visit_id"], confirmation_status="human_review")

    MongoStore().save_decision(
        {
            "visit_id": state.get("visit_id"),
            "customer_id": state.get("customer_id"),
            "customer_name": state.get("customer_name"),
            "stage": "human_handoff",
            "needs_human": True,
            "urgent": bool(state.get("urgent")),
            "reason": reason,
            "call_outcome": state.get("call_outcome"),
            "details": state.get("details"),
            "rag": state.get("rag"),
            "test_case_id": state.get("test_case_id"),
        }
    )
    return state
