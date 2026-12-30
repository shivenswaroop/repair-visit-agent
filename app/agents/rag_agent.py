from __future__ import annotations

from app.db.mongo import MongoStore
from app.models import VisitState
from app.rag import FaqRag

_RAG: FaqRag | None = None


def get_rag() -> FaqRag:
    global _RAG
    if _RAG is None:
        _RAG = FaqRag()
    return _RAG


def rag_agent(state: VisitState) -> VisitState:
    question = (
        (state.get("details") or {}).get("question")
        or state.get("last_customer_text")
        or "How much will the repair cost?"
    )
    result = get_rag().answer(question)
    state["rag"] = result.model_dump()
    transcript = list(state.get("transcript") or [])
    transcript.append({"role": "customer", "text": question})
    transcript.append({"role": "agent", "text": result.answer})
    state["transcript"] = transcript
    if not result.found:
        state["needs_human"] = True
        state["human_reason"] = "Customer asked a question that is not in the FAQ or price list."
    MongoStore().save_decision(
        {
            "visit_id": state.get("visit_id"),
            "customer_id": state.get("customer_id"),
            "stage": "rag",
            "question": question,
            "rag": result.model_dump(),
            "needs_human": not result.found,
            "reason": state.get("human_reason") or "Answered from FAQ.",
            "test_case_id": state.get("test_case_id"),
        }
    )
    return state
