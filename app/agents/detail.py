from __future__ import annotations

import os

from langchain_core.prompts import ChatPromptTemplate

from app.config import SLOTS
from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.llm import get_llm, mark_hosted_failed
from app.models import ExtractedDetails, VisitState
from app.rules import classify_speech, is_vague_time

DETAIL_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You extract repair-visit details from Hindi or English customer speech. "
            "Return structured fields only. Map times to one of: "
            + ", ".join(SLOTS)
            + ". If the time is vague, leave preferred_slot empty and set needs_human=true. "
            "If the customer mentions burning smell, smoke, sparks, or fire, intent=urgent and needs_human=true. "
            "If they cancel or say they will not be home, intent=cancel. "
            "If they ask a question, intent=question and copy the question.",
        ),
        (
            "human",
            "Customer language hint: {language}\n"
            "Current slot: {slot}\n"
            "Appliance on booking: {appliance}\n"
            "Customer said: {text}",
        ),
    ]
)


def detail_agent(state: VisitState) -> VisitState:
    text = state.get("last_customer_text") or ""
    messages = DETAIL_PROMPT.format_messages(
        language=state.get("language", "en"),
        slot=state.get("slot", ""),
        appliance=state.get("appliance", ""),
        text=text or state.get("call_outcome", ""),
    )
    try:
        extracted = get_llm().with_structured_output(ExtractedDetails).invoke(messages)
    except Exception:
        mark_hosted_failed()
        os.environ["LLM_PROVIDER"] = "local"
        extracted = get_llm().with_structured_output(ExtractedDetails).invoke(messages)
    if not isinstance(extracted, ExtractedDetails):
        extracted = ExtractedDetails(intent="unclear", needs_human=True, human_reason="Extractor failed")

    rule_intent = classify_speech(text)
    if rule_intent == "cancel":
        extracted.intent = "cancel"
    if rule_intent == "urgent":
        extracted.intent = "urgent"
        extracted.needs_human = True
        extracted.human_reason = "Safety issue: burning smell or smoke."
        state["urgent"] = True
    if rule_intent == "dnc":
        extracted.intent = "dnc"
        extracted.needs_human = True
        extracted.human_reason = "Customer requested no further calls."
    if rule_intent == "question":
        extracted.intent = "question"
        extracted.question = text
    if is_vague_time(text) and not extracted.preferred_slot:
        extracted.needs_human = True
        extracted.human_reason = extracted.human_reason or "Preferred time is vague."
        extracted.intent = "reschedule" if state.get("call_outcome") == "reschedule" else extracted.intent

    if extracted.preferred_slot and extracted.preferred_slot not in SLOTS:
        extracted.needs_human = True
        extracted.human_reason = "Requested slot is not a published visit window."

    pg = PostgresStore()
    if extracted.preferred_slot and state.get("technician_id"):
        if pg.slot_taken(state["technician_id"], extracted.preferred_slot, ignore_visit_id=state["visit_id"]):
            extracted.needs_human = False
            state["decision"] = {
                "slot_conflict": True,
                "requested_slot": extracted.preferred_slot,
            }

    state["details"] = extracted.model_dump()
    if extracted.needs_human:
        state["needs_human"] = True
        state["human_reason"] = extracted.human_reason or "Details were incomplete."
    if extracted.intent == "cancel":
        state["call_outcome"] = "cancel"
        pg.update_visit(state["visit_id"], confirmation_status="cancelled", status="cancelled")
    if extracted.intent == "urgent":
        state["call_outcome"] = "urgent"
        pg.update_visit(state["visit_id"], confirmation_status="urgent_hold")

    MongoStore().save_extraction(
        {
            "visit_id": state["visit_id"],
            "customer_id": state["customer_id"],
            "raw_text": text,
            "extracted": extracted.model_dump(),
            "test_case_id": state.get("test_case_id"),
        }
    )
    transcript = list(state.get("transcript") or [])
    transcript.append(
        {
            "role": "agent",
            "text": "Please share the appliance problem, a nearby landmark, and a preferred time slot.",
        }
    )
    if text:
        transcript.append({"role": "customer", "text": text})
    state["transcript"] = transcript
    return state
