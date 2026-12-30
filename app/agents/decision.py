from __future__ import annotations

from app.config import VISIT_DATE
from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.models import VisitState


def _next_visit_id(existing: set[str]) -> str:
    index = 11
    while f"V{index:02d}" in existing:
        index += 1
    return f"V{index:02d}"


def decision_agent(state: VisitState) -> VisitState:
    pg = PostgresStore()
    mongo = MongoStore()
    visit = pg.get_visit(state["visit_id"])
    details = state.get("details") or {}
    requested_slot = details.get("preferred_slot")
    conflict = bool((state.get("decision") or {}).get("slot_conflict"))

    decision: dict = {
        "visit_id": state["visit_id"],
        "action": "keep",
        "reason": "Booking stays with the original technician and slot.",
        "needs_human": bool(state.get("needs_human")),
    }

    outcome = state.get("call_outcome")
    if outcome == "cancel":
        decision = {
            "visit_id": state["visit_id"],
            "action": "free_slot",
            "reason": "Customer cancelled, so the technician slot is released for the waiting list.",
            "needs_human": False,
        }
        pg.update_visit(state["visit_id"], confirmation_status="cancelled", status="cancelled")
    elif outcome == "no_answer":
        decision = {
            "visit_id": state["visit_id"],
            "action": "keep_unconfirmed",
            "reason": "No answer; keep the slot but mark the visit unconfirmed for a later retry.",
            "needs_human": False,
        }
    elif outcome == "reschedule" and requested_slot and visit:
        if pg.slot_taken(visit["technician_id"], requested_slot, ignore_visit_id=visit["id"]):
            conflict = True
            decision = {
                "visit_id": state["visit_id"],
                "action": "reject_full_slot",
                "reason": f"Requested slot {requested_slot} is already booked for this technician.",
                "needs_human": True,
            }
            state["needs_human"] = True
            state["human_reason"] = decision["reason"]
        else:
            try:
                pg.update_visit(
                    visit["id"],
                    slot=requested_slot,
                    confirmation_status="rescheduled",
                    status="rescheduled",
                )
                decision = {
                    "visit_id": state["visit_id"],
                    "action": "reschedule",
                    "reason": f"Moved visit to free slot {requested_slot}.",
                    "needs_human": False,
                }
            except Exception as exc:  # unique constraint
                conflict = True
                decision = {
                    "visit_id": state["visit_id"],
                    "action": "reject_full_slot",
                    "reason": f"Could not book {requested_slot}: {exc}",
                    "needs_human": True,
                }
                state["needs_human"] = True
                state["human_reason"] = decision["reason"]
    elif outcome == "confirm":
        decision = {
            "visit_id": state["visit_id"],
            "action": "confirm",
            "reason": "Customer confirmed and details were usable, so the original slot stays.",
            "needs_human": bool(state.get("needs_human")),
        }
        pg.update_visit(state["visit_id"], confirmation_status="confirmed", status="confirmed")

    if conflict:
        decision["slot_conflict"] = True

    state["decision"] = decision
    mongo.save_decision(
        {
            **decision,
            "customer_id": state.get("customer_id"),
            "customer_name": state.get("customer_name"),
            "stage": "decision",
            "visit_date": VISIT_DATE,
            "test_case_id": state.get("test_case_id"),
        }
    )
    return state


def rebuild_day_schedule() -> list[dict]:
    pg = PostgresStore()
    mongo = MongoStore()
    visits = pg.list_visits()
    existing_ids = {visit["id"] for visit in visits}
    rows: list[dict] = []

    for visit in visits:
        if visit["confirmation_status"] in {"cancelled", "do_not_call"} or visit["status"] == "cancelled":
            continue
        if visit["confirmation_status"] == "human_review" and visit["status"] == "cancelled":
            continue
        if not visit["technician_id"]:
            continue
        rows.append(
            {
                "visit_id": visit["id"],
                "technician_id": visit["technician_id"],
                "slot": visit["slot"],
                "source": "original",
                "reason": f"Kept {visit['confirmation_status']} visit for {visit['customer_name']}.",
            }
        )

    occupied = {(row["technician_id"], row["slot"]) for row in rows}
    free = [slot for slot in pg.free_slots() if (slot["technician_id"], slot["slot"]) not in occupied]

    # Recompute free slots from remaining kept visits, not stale occupancy.
    from app.config import SLOTS

    techs = pg.fetch_all("SELECT id, name FROM technicians ORDER BY id")
    free = []
    taken = {(row["technician_id"], row["slot"]) for row in rows}
    for tech in techs:
        for slot in SLOTS:
            if (tech["id"], slot) not in taken:
                free.append({"technician_id": tech["id"], "technician_name": tech["name"], "slot": slot})

    for waiter in pg.waiting_customers():
        assigned = None
        preferred = waiter.get("preferred_slot")
        for slot in free:
            if preferred and slot["slot"] == preferred:
                assigned = slot
                break
        if assigned is None and free:
            assigned = free[0]
        if not assigned:
            mongo.save_decision(
                {
                    "stage": "waitlist",
                    "needs_human": True,
                    "reason": f"No free slot left for waiting customer {waiter['customer_name']}.",
                    "customer_id": waiter["customer_id"],
                    "customer_name": waiter["customer_name"],
                }
            )
            continue
        visit_id = _next_visit_id(existing_ids)
        existing_ids.add(visit_id)
        pg.insert_visit_from_waitlist(
            visit_id=visit_id,
            customer_id=waiter["customer_id"],
            technician_id=assigned["technician_id"],
            slot=assigned["slot"],
            appliance=waiter["appliance"],
        )
        pg.mark_waiting_assigned(waiter["id"])
        reason = (
            f"Filled freed slot {assigned['slot']} with waiting-list customer {waiter['customer_name']}."
        )
        rows.append(
            {
                "visit_id": visit_id,
                "technician_id": assigned["technician_id"],
                "slot": assigned["slot"],
                "source": "waiting_list",
                "reason": reason,
            }
        )
        mongo.save_decision(
            {
                "stage": "waitlist",
                "needs_human": False,
                "reason": reason,
                "visit_id": visit_id,
                "customer_id": waiter["customer_id"],
                "customer_name": waiter["customer_name"],
            }
        )
        free = [slot for slot in free if slot != assigned]

    pg.rebuild_schedule(rows)
    return pg.tomorrow_schedule()
