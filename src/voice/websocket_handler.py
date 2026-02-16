"""FastAPI WebSocket handler for real-time voice conversations.

Protocol (JSON messages over WebSocket):

  Client → Server
  ─────────────────────────────────────────────────────────────
  {"type": "session_start"}                Start a voice session
  {"type": "audio", "data": "<b64 PCM>"}   Stream mic audio chunk
  {"type": "end_turn"}                     User stopped speaking
  {"type": "start_turn"}                   User started speaking again
  {"type": "session_end"}                  Close the session

  Server → Client
  ─────────────────────────────────────────────────────────────
  {"type": "session_started", "session_id": "..."}
  {"type": "audio", "data": "<b64 PCM>"}   Nova Sonic audio chunk
  {"type": "transcript", "text": "...", "role": "user|assistant"}
  {"type": "turn_end"}                     Nova Sonic finished speaking
  {"type": "barge_in"}                     User interrupted assistant (stop playback)
  {"type": "sentiment", "data": {...}}     Sentiment analysis from background workflow
  {"type": "plan", "data": {...}}          Action plan from background workflow
  {"type": "error", "message": "..."}
  {"type": "session_ended"}
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from src import database as db
from src.models import ConversationRequest, FocusArea, Mood, UserMessage
from src.voice.nova_sonic import NovaSonicSession, VoiceEvent
from src.workflow.graph import run_workflow

logger = logging.getLogger(__name__)


async def handle_voice_session(
    websocket: WebSocket,
    llm: Any,
    retriever: Any,
) -> None:
    """Run a full voice session over the given WebSocket connection."""
    await websocket.accept()
    session_id = uuid.uuid4().hex
    sonic_session: NovaSonicSession | None = None

    try:
        # Wait for session_start from client
        init_msg = await websocket.receive_json()
        if init_msg.get("type") != "session_start":
            await websocket.send_json(
                {"type": "error", "message": "Expected session_start message"}
            )
            return

        # Create and start the Nova Sonic session
        sonic_session = NovaSonicSession()
        await sonic_session.start()
        await websocket.send_json(
            {"type": "session_started", "session_id": session_id}
        )
        logger.info("Voice session started: %s", session_id)

        # Run receiver (Nova Sonic → client) and sender (client → Nova Sonic) concurrently
        receiver_task = asyncio.create_task(
            _forward_output(websocket, sonic_session, session_id, llm, retriever)
        )
        sender_task = asyncio.create_task(
            _forward_input(websocket, sonic_session, session_id)
        )

        # Wait for either to finish (sender finishes when client disconnects)
        done, pending = await asyncio.wait(
            {receiver_task, sender_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    except WebSocketDisconnect:
        logger.info("Voice session WebSocket disconnected: %s", session_id)
    except Exception:
        logger.exception("Voice session error: %s", session_id)
        try:
            await websocket.send_json(
                {"type": "error", "message": "Internal server error"}
            )
        except Exception:
            pass
    finally:
        if sonic_session:
            await sonic_session.close()
        try:
            await websocket.send_json({"type": "session_ended"})
        except Exception:
            pass
        logger.info("Voice session ended: %s", session_id)


async def _forward_input(
    websocket: WebSocket,
    session: NovaSonicSession,
    session_id: str,
) -> None:
    """Read client WebSocket messages and forward audio to Nova Sonic."""
    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type", "")

            if msg_type == "audio":
                audio_data = msg.get("data", "")
                if audio_data:
                    await session.send_audio(audio_data)

            # end_turn / start_turn are no-ops — Nova Sonic handles
            # turn-taking via VAD with the persistent interactive
            # audio content block.
            elif msg_type in ("end_turn", "start_turn"):
                logger.debug("%s received (no-op, VAD handles turns) in session %s", msg_type, session_id)

            elif msg_type == "session_end":
                logger.info("Client requested session end: %s", session_id)
                break

    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass


async def _forward_output(
    websocket: WebSocket,
    session: NovaSonicSession,
    session_id: str,
    llm: Any,
    retriever: Any,
) -> None:
    """Read events from Nova Sonic and forward to the client WebSocket.

    When a full assistant turn completes, we also run the text-based planner
    workflow on the accumulated transcript to generate a structured action plan.
    """
    assistant_transcript = ""

    try:
        async for event in session.events():
            if event.type == "audio":
                await websocket.send_json(
                    {"type": "audio", "data": event.data}
                )

            elif event.type == "transcript":
                await websocket.send_json(
                    {
                        "type": "transcript",
                        "text": event.data,
                        "role": event.role,
                    }
                )
                # Accumulate assistant transcript for logging
                if event.role == "assistant":
                    assistant_transcript += (event.data or "")

            elif event.type == "barge_in":
                await websocket.send_json({"type": "barge_in"})
                logger.info("Barge-in forwarded to client in session %s", session_id)
                # Discard partial transcript since the turn was interrupted
                assistant_transcript = ""

            elif event.type == "turn_end":
                await websocket.send_json({"type": "turn_end"})

                # Log the assistant turn
                if assistant_transcript:
                    db.save_message(
                        session_id, "assistant", assistant_transcript,
                        metadata={"source": "nova_sonic_voice"},
                    )

                # Run the text workflow in background for analytics (sentiment,
                # guardrails).  The voice response IS the response — no
                # separate plan card needed.
                asyncio.create_task(
                    _run_background_analytics(
                        websocket, session_id, assistant_transcript, llm, retriever
                    )
                )
                assistant_transcript = ""

            elif event.type == "error":
                await websocket.send_json(
                    {"type": "error", "message": event.data or "Unknown error"}
                )

    except asyncio.CancelledError:
        pass
    except Exception:
        logger.exception("Output forwarding error for session %s", session_id)


async def _run_background_analytics(
    websocket: WebSocket,
    session_id: str,
    transcript: str,
    llm: Any,
    retriever: Any,
) -> None:
    """Run the text workflow in background for sentiment + guardrails analytics.

    The voice response from Nova Sonic IS the user-facing response — this only
    runs to capture sentiment, guardrails, etc. for the Stats tab and to show
    a sentiment badge in the voice transcript.
    """
    if not transcript or len(transcript.strip()) < 10:
        return

    try:
        history = db.get_conversation_history(session_id)
        user_texts = [m["content"] for m in history if m["role"] == "user"]
        user_text = user_texts[-1] if user_texts else transcript

        request = ConversationRequest(
            session_id=session_id,
            message=UserMessage(text=user_text),
        )
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None, run_workflow, request, llm, retriever
        )

        # Send sentiment to the client for the voice transcript badge
        if response.sentiment:
            try:
                await websocket.send_json({
                    "type": "sentiment",
                    "data": response.sentiment.model_dump(),
                })
            except RuntimeError:
                logger.debug("WebSocket closed before sentiment could be sent for %s", session_id)

        # Send plan to the client for the voice transcript plan card
        if response.plan and response.plan.actions:
            try:
                await websocket.send_json({
                    "type": "plan",
                    "data": response.plan.model_dump(),
                })
            except RuntimeError:
                logger.debug("WebSocket closed before plan could be sent for %s", session_id)
    except Exception:
        logger.exception("Background analytics failed for voice session %s", session_id)
