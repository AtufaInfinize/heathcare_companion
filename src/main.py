"""FastAPI application — web API + real-time voice WebSocket."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import database as db
from src.config import settings
from src.llm_factory import create_llm
from src.models import ConversationRequest, ConversationResponse
from src.utils.logging import setup_logging
from src.voice.websocket_handler import handle_voice_session
from src.workflow.graph import run_workflow
from src.workflow.retriever import WellbeingRetriever

logger = logging.getLogger(__name__)

# ── Lifespan — initialise shared resources once ──────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("Starting wellbeing service (model=%s)", settings.llm_model)
    app.state.llm = create_llm()
    app.state.retriever = WellbeingRetriever()
    yield
    logger.info("Shutting down wellbeing service")


app = FastAPI(
    title="Wellbeing Companion API",
    version="2.0.0",
    description=(
        "Personalised wellbeing conversations powered by LLM orchestration. "
        "Supports text chat (POST /chat) and real-time voice (WebSocket /voice)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static assets directory
_static_dir = Path(__file__).resolve().parent.parent / "static"


# ── Root — serve the unified UI ──────────────────────────────────────────


@app.get("/", include_in_schema=False)
async def root():
    """Serve the main UI at the root path."""
    return FileResponse(str(_static_dir / "index.html"))


# ── Text chat endpoint ───────────────────────────────────────────────────


@app.post("/chat", response_model=ConversationResponse)
async def chat(request: ConversationRequest) -> ConversationResponse:
    """Run the full wellbeing workflow for a text message."""
    try:
        response = run_workflow(
            request,
            llm=app.state.llm,
            retriever=app.state.retriever,
        )
        return response
    except Exception as exc:
        logger.exception("Workflow failed for session %s", request.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ── Real-time voice endpoint (Nova Sonic) ────────────────────────────────


@app.websocket("/voice")
async def voice(websocket: WebSocket) -> None:
    """Bidirectional voice session via Amazon Nova Sonic.

    See ``src/voice/websocket_handler.py`` for the message protocol.
    Open ``/static/voice.html`` in a browser for a ready-made test client.
    """
    await handle_voice_session(
        websocket,
        llm=app.state.llm,
        retriever=app.state.retriever,
    )


# ── Session list ─────────────────────────────────────────────────────────


@app.get("/sessions")
async def list_sessions() -> list[dict[str, Any]]:
    """Return all sessions with message counts, ordered by most recent."""
    rows = db.list_sessions()
    return rows


# ── Session history ──────────────────────────────────────────────────────


@app.get("/sessions/{session_id}/history")
async def get_history(session_id: str) -> dict[str, Any]:
    """Retrieve conversation history and step-level logs for a session."""
    messages = db.get_conversation_history(session_id)
    logs = db.get_session_logs(session_id)
    return {"session_id": session_id, "messages": messages, "step_logs": logs}


# ── Session stats ────────────────────────────────────────────────────────


@app.get("/sessions/{session_id}/stats")
async def get_stats(session_id: str) -> dict[str, Any]:
    """Aggregated session statistics for the Stats tab."""
    raw = db.get_session_stats(session_id)
    if raw is None:
        raise HTTPException(status_code=404, detail="Session not found")

    sentiments: list[dict] = []
    guardrails: list[dict] = []
    action_plans: list[dict] = []
    workflow_steps: list[dict] = []

    for log in raw["step_logs"]:
        output = json.loads(log["output_json"]) if log["output_json"] else {}
        workflow_steps.append({
            "step_name": log["step_name"],
            "duration_ms": log["duration_ms"],
            "created_at": log["created_at"],
        })

        if log["step_name"] == "analyse_sentiment":
            sentiments.append({
                "primary_emotion": output.get("primary_emotion", "unknown"),
                "intensity": output.get("intensity", 0),
                "themes": output.get("themes", []),
                "summary": output.get("summary", ""),
                "created_at": log["created_at"],
            })
        elif log["step_name"] == "guardrails":
            guardrails.append({
                "approved": output.get("approved", True),
                "issues": output.get("issues", []),
                "created_at": log["created_at"],
            })
        elif log["step_name"] in ("plan_actions", "companion_reply"):
            plan = output.get("plan", output) if log["step_name"] == "companion_reply" else output
            if not plan or not isinstance(plan, dict):
                continue
            action_plans.append({
                "actions": plan.get("actions", []),
                "overall_reasoning": plan.get("overall_reasoning", ""),
                "created_at": log["created_at"],
            })

    total_guardrails = len(guardrails)
    passed_guardrails = sum(1 for g in guardrails if g["approved"])
    guardrail_pass_rate = (
        round(passed_guardrails / total_guardrails * 100, 1)
        if total_guardrails > 0
        else 100.0
    )

    step_durations: dict[str, list[float]] = defaultdict(list)
    for s in workflow_steps:
        step_durations[s["step_name"]].append(s["duration_ms"])
    avg_durations = {
        name: round(sum(vals) / len(vals), 1)
        for name, vals in step_durations.items()
    }

    return {
        "session_id": session_id,
        "session": raw["session"],
        "messages": raw["messages"],
        "sentiments": sentiments,
        "guardrails": {
            "checks": guardrails,
            "total": total_guardrails,
            "passed": passed_guardrails,
            "pass_rate": guardrail_pass_rate,
        },
        "action_plans": action_plans,
        "workflow_performance": {
            "steps": workflow_steps,
            "avg_durations": avg_durations,
        },
    }


# ── Health ───────────────────────────────────────────────────────────────


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "model": settings.llm_model,
        "nova_sonic_model": settings.nova_sonic_model_id,
    }


# ── Static files (must be last — mount is greedy) ───────────────────────

if _static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")
