"""LangGraph state-graph definition for the wellbeing workflow.

Graph topology (with explicit tool-calling loop):

  ┌──────────────────┐
  │ analyse_         │   Extracts emotion, intensity, themes.
  │ sentiment        │
  └────────┬─────────┘
           │
  ┌────────▼─────────┐
  │    call_llm      │   LLM call with tools bound.
  └────────┬─────────┘
           │
     [has tool_calls?]
      ╱           ╲
    yes            no
     ╱               ╲
  ┌──▼───────────┐  ┌──▼───────────┐
  │ execute_     │  │ parse_       │   Extract reply + plan from
  │ tools        │  │ reply        │   final LLM response.
  └──────┬───────┘  └──────┬───────┘
         │                 │
    (loop back             │
     to call_llm)          │
                  ┌────────▼─────────┐
                  │ validate_        │   Guardrails safety check.
                  │ output           │
                  └──────────────────┘
"""

from __future__ import annotations

import logging
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph import END, StateGraph, add_messages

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
    call_llm,
    execute_tools,
    parse_reply,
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
    messages: Annotated[list[BaseMessage], add_messages]  # LLM conversation for tool loop
    empathetic_reply: Annotated[str, _last]
    plan: Annotated[ActionPlan | None, _last]
    guardrail_result: Annotated[dict | None, _last]


# ── Routing function for conditional edge ──


def _route_tool_calls(state: dict) -> str:
    """If the last LLM message has tool_calls, route to tool execution."""
    last_msg = state["messages"][-1]
    if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
        return "tools"
    return "parse"


def _build_graph() -> StateGraph:
    """Construct the compiled LangGraph workflow with explicit tool loop."""

    graph = StateGraph(WorkflowState)

    graph.add_node("analyse_sentiment", analyse_sentiment)
    graph.add_node("call_llm", call_llm)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("parse_reply", parse_reply)
    graph.add_node("validate_output", validate_output)

    graph.set_entry_point("analyse_sentiment")
    graph.add_edge("analyse_sentiment", "call_llm")

    # Conditional: tool_calls present → execute tools, otherwise → parse final reply
    graph.add_conditional_edges("call_llm", _route_tool_calls, {
        "tools": "execute_tools",
        "parse": "parse_reply",
    })

    # After tool execution, loop back to call_llm for the next LLM response
    graph.add_edge("execute_tools", "call_llm")

    graph.add_edge("parse_reply", "validate_output")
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
        "messages": [],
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
