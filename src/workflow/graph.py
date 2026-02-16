"""LangGraph state-graph definition for the wellbeing workflow.

Graph topology:
  ┌──────────────┐
  │ analyse_     │
  │ sentiment    │
  └──────┬───────┘
         │
  ┌──────▼───────┐
  │ companion_   │  ← LLM decides whether to call
  │ reply        │    retrieve_wellbeing_content tool
  └──────┬───────┘
         │
  ┌──────▼───────┐
  │ validate_    │
  │ output       │
  └──────────────┘
"""

from __future__ import annotations

import logging
import time
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, StateGraph

from src import database as db
from src.models import (
    ActionPlan,
    ConversationRequest,
    ConversationResponse,
    SentimentSignal,
    UserMessage,
)
from src.workflow.nodes import (
    analyse_sentiment,
    companion_reply,
    validate_output,
)
from src.workflow.retriever import WellbeingRetriever

logger = logging.getLogger(__name__)


# ── State schema — TypedDict lets LangGraph track each key independently ──


def _last(existing: Any, new: Any) -> Any:
    """Reducer: always keep the latest value."""
    return new


class WorkflowState(TypedDict, total=False):
    """Typed state passed through every node."""

    # Immutable context (set once at entry)
    session_id: str
    user_message: UserMessage
    llm: Any
    retriever: WellbeingRetriever

    # Filled progressively by nodes
    sentiment: Annotated[SentimentSignal | None, _last]
    empathetic_reply: Annotated[str, _last]
    plan: Annotated[ActionPlan | None, _last]
    guardrail_result: Annotated[dict | None, _last]


def _build_graph() -> StateGraph:
    """Construct the compiled LangGraph workflow."""

    graph = StateGraph(WorkflowState)

    graph.add_node("analyse_sentiment", analyse_sentiment)
    graph.add_node("companion_reply", companion_reply)
    graph.add_node("validate_output", validate_output)

    graph.set_entry_point("analyse_sentiment")
    graph.add_edge("analyse_sentiment", "companion_reply")
    graph.add_edge("companion_reply", "validate_output")
    graph.add_edge("validate_output", END)

    return graph.compile()


# Module-level singleton — compiled once
_compiled_graph = _build_graph()


def run_workflow(
    request: ConversationRequest,
    llm: Any,
    retriever: WellbeingRetriever,
) -> ConversationResponse:
    """Execute the full wellbeing workflow and return a structured response."""
    session_id = request.session_id
    t0 = time.perf_counter()

    # Persist the user message
    db.save_message(
        session_id,
        "user",
        request.message.text,
        metadata={
            "mood": request.message.mood,
            "focus_areas": [a.value for a in request.message.focus_areas],
            "available_minutes": request.message.available_minutes,
        },
    )

    # Seed the graph state
    initial_state: WorkflowState = {
        "session_id": session_id,
        "user_message": request.message,
        "llm": llm,
        "retriever": retriever,
        # placeholders filled by nodes
        "sentiment": None,
        "empathetic_reply": "",
        "plan": None,
        "guardrail_result": None,
    }

    # Run the graph
    final_state = _compiled_graph.invoke(initial_state)

    # Persist assistant reply
    db.save_message(
        session_id,
        "assistant",
        final_state["empathetic_reply"],
        metadata={
            "plan": final_state["plan"].model_dump() if final_state["plan"] else None,
            "guardrails": final_state.get("guardrail_result"),
        },
    )

    elapsed = (time.perf_counter() - t0) * 1000
    logger.info("Workflow completed for session %s in %.0fms", session_id, elapsed)

    return ConversationResponse(
        session_id=session_id,
        empathetic_reply=final_state["empathetic_reply"],
        plan=final_state["plan"],
        sentiment=final_state["sentiment"],
    )
