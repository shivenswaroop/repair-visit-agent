from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.calling import calling_agent
from app.agents.decision import decision_agent
from app.agents.detail import detail_agent
from app.agents.human import human_handoff
from app.agents.rag_agent import rag_agent
from app.models import VisitState


def route_after_call(state: VisitState) -> str:
    outcome = state.get("call_outcome")
    if outcome == "question" or state.get("route") == "rag":
        return "rag"
    if outcome in {"wrong_key", "dnc", "urgent", "unclear"} or (
        state.get("needs_human") and outcome not in {"confirm", "reschedule"}
    ):
        return "human"
    if outcome in {"confirm", "reschedule"}:
        return "detail"
    return "decision"


def route_after_detail(state: VisitState) -> str:
    details = state.get("details") or {}
    if details.get("intent") == "question":
        return "rag"
    if state.get("urgent") or details.get("intent") == "urgent":
        return "human"
    if details.get("intent") == "dnc":
        return "human"
    if state.get("needs_human") or details.get("needs_human"):
        return "human"
    if details.get("intent") == "cancel" or state.get("call_outcome") == "cancel":
        return "decision"
    return "decision"


def route_after_rag(state: VisitState) -> str:
    if state.get("needs_human"):
        return "human"
    return "decision"


def route_after_decision(state: VisitState) -> str:
    if state.get("needs_human"):
        return "human"
    return "end"


def build_graph():
    graph = StateGraph(VisitState)
    graph.add_node("calling", calling_agent)
    graph.add_node("detail", detail_agent)
    graph.add_node("rag", rag_agent)
    graph.add_node("decision", decision_agent)
    graph.add_node("human", human_handoff)

    graph.add_edge(START, "calling")
    graph.add_conditional_edges(
        "calling",
        route_after_call,
        {"detail": "detail", "rag": "rag", "human": "human", "decision": "decision"},
    )
    graph.add_conditional_edges(
        "detail",
        route_after_detail,
        {"rag": "rag", "human": "human", "decision": "decision"},
    )
    graph.add_conditional_edges(
        "rag",
        route_after_rag,
        {"human": "human", "decision": "decision"},
    )
    graph.add_conditional_edges(
        "decision",
        route_after_decision,
        {"human": "human", "end": END},
    )
    graph.add_edge("human", END)
    return graph.compile()


APP_GRAPH = None


def get_graph():
    global APP_GRAPH
    if APP_GRAPH is None:
        APP_GRAPH = build_graph()
    return APP_GRAPH
