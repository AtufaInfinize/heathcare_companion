"""Individual graph nodes — each one is a pure function from State → State."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from src import database as db
from src.models import ActionPlan, SentimentSignal
from src.workflow import prompts
from src.workflow.retriever import WellbeingRetriever

logger = logging.getLogger(__name__)


def _call_llm(llm: Any, system: str, user: str) -> str:
    """Invoke the LLM and return the raw text response."""
    resp = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    return resp.content.strip()


def _parse_json(text: str) -> dict:
    """Best-effort extraction of JSON from LLM output."""
    # Strip markdown fences if present
    cleaned = text
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            stripped = part.strip()
            if stripped.startswith("json"):
                stripped = stripped[4:].strip()
            if stripped.startswith("{"):
                cleaned = stripped
                break
    return json.loads(cleaned)


def _format_history(history: list[dict]) -> str:
    if not history:
        return "(no prior messages)"
    lines = []
    for msg in history[-6:]:  # last 3 turns
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        lines.append(f"[{role}]: {content}")
    return "\n".join(lines)


# ── Node: Sentiment Analysis ─────────────────────────────────────────────


def analyse_sentiment(state: dict) -> dict:
    """Run reflection / sentiment analysis on the user's latest message."""
    t0 = time.perf_counter()
    session_id = state["session_id"]
    llm = state["llm"]

    history = db.get_conversation_history(session_id)
    history_text = _format_history(history)

    user_msg = state["user_message"]
    user_prompt = prompts.SENTIMENT_USER.format(
        history=history_text,
        user_text=user_msg.text,
        mood=user_msg.mood or "not specified",
        focus_areas=", ".join(user_msg.focus_areas) if user_msg.focus_areas else "none",
    )

    raw = _call_llm(llm, prompts.SENTIMENT_SYSTEM, user_prompt)
    parsed = _parse_json(raw)
    sentiment = SentimentSignal(**parsed)

    elapsed = (time.perf_counter() - t0) * 1000
    db.log_step(session_id, "analyse_sentiment", elapsed, {"text": user_msg.text}, parsed)
    db.save_checkpoint(session_id, "post_sentiment", {"sentiment": parsed})
    logger.info(
        "Sentiment: emotion=%s intensity=%.2f themes=%s (%.0fms)",
        sentiment.primary_emotion,
        sentiment.intensity,
        sentiment.themes,
        elapsed,
    )
    return {"sentiment": sentiment}


# ── Tool: Wellbeing Content Retrieval ────────────────────────────────────


def _make_retrieval_tool(retriever: WellbeingRetriever, session_id: str):
    """Create a LangChain tool that wraps the wellbeing retriever.

    Defined as a closure so the tool has access to the retriever instance
    and session_id for logging.
    """

    @tool
    def retrieve_wellbeing_content(
        themes: list[str],
        categories: list[str] = [],
        max_duration: int = 60,
    ) -> str:
        """Search the wellbeing content library for activities matching the given themes.

        Args:
            themes: Wellbeing themes or emotions to search for,
                    e.g. ["anxiety", "sleep difficulty", "work stress"].
            categories: Optional category filter,
                        e.g. ["mindfulness", "exercise", "relaxation"].
            max_duration: Maximum activity duration in minutes (default 60).
        """
        t0 = time.perf_counter()
        cats = categories if categories else None
        items = retriever.retrieve(
            themes=themes,
            categories=cats,
            max_duration=max_duration,
            top_k=6,
        )
        # Broaden search if nothing found
        if not items:
            items = retriever.retrieve(themes=themes, top_k=6)

        elapsed = (time.perf_counter() - t0) * 1000
        items_data = [item.model_dump() for item in items]
        db.log_step(
            session_id, "retrieve_content", elapsed,
            {"themes": themes, "categories": categories, "max_duration": max_duration},
            items_data,
        )
        logger.info("Tool retrieve_wellbeing_content: %d items (%.0fms)", len(items), elapsed)

        return "\n\n".join(
            f"- [{item.category}] {item.title} ({item.duration_minutes} min): "
            f"{item.description}  Tags: {', '.join(item.tags)}"
            for item in items
        ) or "No matching activities found."

    return retrieve_wellbeing_content


# ── Helper: extract last plan from conversation history ───────────────


def _get_last_plan(history: list[dict]) -> str:
    """Extract the plan from the most recent assistant message metadata."""
    for msg in reversed(history):
        if msg.get("role") == "assistant" and msg.get("metadata"):
            try:
                meta = json.loads(msg["metadata"]) if isinstance(msg["metadata"], str) else msg["metadata"]
                if meta and meta.get("plan"):
                    plan = meta["plan"]
                    actions = plan.get("actions", [])
                    lines = [f"Current plan ({len(actions)} actions):"]
                    for a in actions:
                        lines.append(
                            f"  - {a['title']} ({a.get('duration_minutes', '?')} min): "
                            f"{a.get('description', '')}"
                        )
                    return "\n".join(lines)
            except (json.JSONDecodeError, TypeError):
                continue
    return ""


# ── Node: Call LLM (with tools bound) ────────────────────────────────


def call_llm(state: dict) -> dict:
    """Invoke the LLM with the retrieval tool bound.

    On the first call (messages list is empty), builds the system/user
    prompts and seeds the conversation.  On subsequent calls (after tool
    execution), re-invokes the LLM with the accumulated message history.
    """
    t0 = time.perf_counter()
    session_id = state["session_id"]
    llm = state["llm"]
    retriever: WellbeingRetriever = state["retriever"]
    sentiment: SentimentSignal = state["sentiment"]
    user_msg = state["user_message"]
    messages = list(state.get("messages", []))

    # First call — build system/user prompts and seed messages
    if not messages:
        history = db.get_conversation_history(session_id)
        history_text = _format_history(history)

        crisis = retriever.safety_guidelines.get("crisis_resources", [])
        crisis_text = "\n".join(f"- {r['name']}: {r['contact']}" for r in crisis)

        available = user_msg.available_minutes or 60
        focus = ", ".join(a.value for a in user_msg.focus_areas) if user_msg.focus_areas else "any"

        current_plan = _get_last_plan(history)
        if current_plan:
            current_plan = f"\n{current_plan}\n"

        system = prompts.COMPANION_SYSTEM.format(
            crisis_resources=crisis_text,
            max_minutes=available,
        )
        user_prompt = prompts.COMPANION_USER.format(
            history=history_text,
            user_text=user_msg.text,
            sentiment_json=sentiment.model_dump_json(),
            available_minutes=available,
            focus_areas=focus,
            current_plan=current_plan,
        )
        seed = [SystemMessage(content=system), HumanMessage(content=user_prompt)]
        messages = seed
    else:
        seed = []

    # Bind the retrieval tool and invoke the LLM
    retrieval_tool = _make_retrieval_tool(retriever, session_id)
    llm_with_tools = llm.bind_tools([retrieval_tool])

    response = llm_with_tools.invoke(messages)

    has_tool_calls = bool(getattr(response, "tool_calls", None))
    elapsed = (time.perf_counter() - t0) * 1000
    db.log_step(session_id, "call_llm", elapsed, None, {"has_tool_calls": has_tool_calls})
    logger.info("call_llm completed (%.0fms, tool_calls=%s)", elapsed, has_tool_calls)

    # Return only NEW messages for the add_messages reducer
    return {"messages": seed + [response]}


# ── Node: Execute Tools ───────────────────────────────────────────────


def execute_tools(state: dict) -> dict:
    """Execute tool calls from the last LLM message and return ToolMessages."""
    session_id = state["session_id"]
    retriever: WellbeingRetriever = state["retriever"]
    messages = state["messages"]
    last_msg = messages[-1]

    retrieval_tool = _make_retrieval_tool(retriever, session_id)

    tool_messages = []
    for tc in last_msg.tool_calls:
        logger.info("Executing tool %s with args: %s", tc["name"], tc["args"])
        result = retrieval_tool.invoke(tc["args"])
        tool_messages.append(ToolMessage(content=result, tool_call_id=tc["id"]))

    return {"messages": tool_messages}


# ── Node: Parse Reply ─────────────────────────────────────────────────


def parse_reply(state: dict) -> dict:
    """Extract the reply and action plan from the final LLM response."""
    t0 = time.perf_counter()
    session_id = state["session_id"]
    messages = state["messages"]
    last_msg = messages[-1]

    raw = last_msg.content.strip()
    parsed = _parse_json(raw)

    reply_text = parsed.get("reply", raw)
    plan_data = parsed.get("plan", {})
    plan = ActionPlan(**plan_data) if plan_data.get("actions") else None

    tool_called = any(isinstance(m, ToolMessage) for m in messages)

    elapsed = (time.perf_counter() - t0) * 1000
    output_data = {**parsed, "tool_called": tool_called}
    db.log_step(session_id, "companion_reply", elapsed, None, output_data)
    db.save_checkpoint(session_id, "post_companion", {"reply": reply_text, "plan": plan_data})
    logger.info(
        "Reply parsed (%d chars, tool_called=%s)",
        len(reply_text), tool_called,
    )
    return {"empathetic_reply": reply_text, "plan": plan}


# ── Node: Guardrails ─────────────────────────────────────────────────────


def validate_output(state: dict) -> dict:
    """Safety review — flag issues and request regen if needed."""
    t0 = time.perf_counter()
    session_id = state["session_id"]
    llm = state["llm"]
    sentiment: SentimentSignal = state["sentiment"]
    user_msg = state["user_message"]
    reply = state["empathetic_reply"]
    plan: ActionPlan | None = state["plan"]

    user_prompt = prompts.GUARDRAIL_USER.format(
        user_text=user_msg.text,
        sentiment_json=sentiment.model_dump_json(),
        empathetic_reply=reply,
        plan_json=plan.model_dump_json() if plan else "{}",
    )

    raw = _call_llm(llm, prompts.GUARDRAIL_SYSTEM, user_prompt)
    parsed = _parse_json(raw)
    approved = parsed.get("approved", True)
    issues = parsed.get("issues", [])

    elapsed = (time.perf_counter() - t0) * 1000
    db.log_step(session_id, "guardrails", elapsed, None, parsed)

    if not approved:
        logger.warning("Guardrails flagged issues: %s", issues)
    else:
        logger.info("Guardrails passed (%.0fms)", elapsed)

    return {"guardrail_result": parsed}
