from __future__ import annotations

from app.config import IVR_PROMPT
from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.models import VisitState
from app.rules import classify_speech

CALL_REPLIES = {
    "confirm": "Thank you. Tomorrow's visit is confirmed. I will collect a few details next.",
    "cancel": "Your visit has been cancelled. We will offer the slot to the next customer on the waiting list.",
    "reschedule": "Understood. I will collect a new time, landmark, and appliance issue.",
    "wrong_key": "Sorry, that is not a valid option. Please press 1 to confirm, 2 to cancel, or 3 to reschedule.",
    "no_answer": "No answer. The attempt was saved and the original booking stays unconfirmed.",
    "dnc": "Understood. We will not call this number again.",
    "question": "I can check our FAQ and price list for that.",
    "urgent": "This sounds urgent. I am connecting you to a human specialist.",
    "unclear": "I could not map that reply to confirm, cancel, or reschedule.",
}


def _append(state: VisitState, role: str, text: str) -> None:
    transcript = list(state.get("transcript") or [])
    transcript.append({"role": role, "text": text})
    state["transcript"] = transcript


def calling_agent(state: VisitState) -> VisitState:
    pg = PostgresStore()
    mongo = MongoStore()
    visit = pg.get_visit(state["visit_id"])
    if not visit:
        raise ValueError(f"Unknown visit {state['visit_id']}")

    state["customer_id"] = visit["customer_id"]
    state["customer_name"] = visit["customer_name"]
    state["phone"] = visit["phone"]
    state["language"] = visit["language"]
    state["appliance"] = visit["appliance"]
    state["slot"] = visit["slot"]
    state["technician_id"] = visit["technician_id"]
    state["technician_name"] = visit["technician_name"]
    state["address"] = visit["address"]
    state["needs_human"] = False
    state["urgent"] = False
    state["transcript"] = state.get("transcript") or []

    _append(state, "agent", IVR_PROMPT)

    turns = state.get("turns") or []
    first = turns[0] if turns else {"type": "no_answer", "value": ""}
    turn_type = first.get("type", "no_answer")
    value = (first.get("value") or "").strip()
    state["last_customer_text"] = value
    state["dtmf"] = value if turn_type == "dtmf" else None

    if visit["do_not_call"]:
        outcome = "dnc"
        message = "This number is on the do-not-call list. No outbound call was placed."
    elif turn_type == "no_answer":
        outcome = "no_answer"
        message = CALL_REPLIES[outcome]
        _append(state, "system", "NO_ANSWER")
    elif turn_type == "dtmf":
        _append(state, "customer", f"DTMF {value}")
        mapping = {"1": "confirm", "2": "cancel", "3": "reschedule"}
        outcome = mapping.get(value, "wrong_key")
        message = CALL_REPLIES[outcome]
    else:
        _append(state, "customer", value)
        outcome = classify_speech(value) or "unclear"
        message = CALL_REPLIES.get(outcome, CALL_REPLIES["unclear"])

    # Follow-up speech after a keypad choice, e.g. confirm then "I will not be home".
    if len(turns) > 1 and outcome in {"confirm", "reschedule"}:
        follow = turns[1]
        follow_text = (follow.get("value") or "").strip()
        if follow_text:
            _append(state, "customer", follow_text)
            state["last_customer_text"] = follow_text
            follow_intent = classify_speech(follow_text)
            if follow_intent in {"cancel", "dnc", "urgent", "question", "unclear"}:
                outcome = follow_intent if follow_intent != "unclear" else outcome
                if follow_intent == "unclear":
                    outcome = "reschedule" if turns[0].get("value") == "3" else outcome
                    state["needs_human"] = True
                    state["human_reason"] = "Customer reply after IVR was unclear or incomplete."
                else:
                    message = CALL_REPLIES.get(follow_intent, message)

    if outcome == "wrong_key":
        state["needs_human"] = True
        state["human_reason"] = "Customer pressed an invalid key and did not complete IVR."
    if outcome == "dnc":
        pg.set_do_not_call(visit["customer_id"])
        state["needs_human"] = True
        state["human_reason"] = "Customer asked not to be called again."
    if outcome == "urgent":
        state["urgent"] = True
        state["needs_human"] = True
        state["human_reason"] = "Safety issue reported during the call."
    if outcome == "unclear":
        state["needs_human"] = True
        state["human_reason"] = "Call reply was not a valid confirm, cancel, or reschedule."
    if outcome == "question":
        state["route"] = "rag"

    _append(state, "agent", message)
    state["call_outcome"] = outcome
    state["agent_message"] = message

    pg.save_call_response(
        visit_id=visit["id"],
        customer_id=visit["customer_id"],
        raw_input=value,
        dtmf=state.get("dtmf"),
        outcome=outcome,
        agent_message=message,
    )
    mongo.save_transcript(
        {
            "visit_id": visit["id"],
            "customer_id": visit["customer_id"],
            "customer_name": visit["customer_name"],
            "turns": state["transcript"],
            "outcome": outcome,
            "test_case_id": state.get("test_case_id"),
        }
    )

    status_map = {
        "confirm": "confirmed",
        "cancel": "cancelled",
        "reschedule": "reschedule_requested",
        "no_answer": "unconfirmed",
        "wrong_key": "unconfirmed",
        "dnc": "do_not_call",
        "question": "pending",
        "urgent": "urgent_hold",
        "unclear": "unconfirmed",
    }
    pg.update_visit(
        visit["id"],
        confirmation_status=status_map.get(outcome, "pending"),
        status="cancelled" if outcome in {"cancel", "dnc"} else visit["status"],
    )
    return state
