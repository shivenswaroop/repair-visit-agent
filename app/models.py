from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class CustomerTurn(BaseModel):
    type: Literal["dtmf", "speech", "no_answer"]
    value: str = ""


class ExtractedDetails(BaseModel):
    intent: Literal[
        "confirm",
        "cancel",
        "reschedule",
        "provide_details",
        "question",
        "urgent",
        "dnc",
        "unclear",
        "wrong_key",
        "no_answer",
    ]
    appliance_problem: str | None = None
    address_landmark: str | None = None
    preferred_slot: str | None = None
    language: Literal["en", "hi", "mixed", "unknown"] = "unknown"
    question: str | None = None
    needs_human: bool = False
    human_reason: str | None = None
    confidence: float = Field(default=0.7, ge=0, le=1)


class RagAnswer(BaseModel):
    found: bool
    answer: str
    sources: list[str] = Field(default_factory=list)


class VisitState(TypedDict, total=False):
    visit_id: str
    customer_id: str
    customer_name: str
    phone: str
    language: str
    appliance: str
    slot: str
    technician_id: str
    technician_name: str
    address: str
    turns: list[dict[str, str]]
    transcript: list[dict[str, str]]
    call_outcome: str
    dtmf: str | None
    last_customer_text: str
    details: dict[str, Any]
    rag: dict[str, Any]
    needs_human: bool
    human_reason: str
    urgent: bool
    decision: dict[str, Any]
    agent_message: str
    route: str
    test_case_id: int | None
