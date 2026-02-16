#!/usr/bin/env python3
"""Interactive CLI for the wellbeing companion — runs the full LangGraph workflow.

Usage:
  python cli.py                          # interactive multi-turn session
  python cli.py --once "I feel stressed"  # single-turn, prints JSON
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid

from dotenv import load_dotenv

load_dotenv()  # load .env before anything reads settings

from src.llm_factory import create_llm
from src.models import ConversationRequest, ConversationResponse, FocusArea, Mood, UserMessage
from src.utils.logging import setup_logging
from src.workflow.graph import run_workflow
from src.workflow.retriever import WellbeingRetriever

WELCOME = """
╔══════════════════════════════════════════════════════╗
║          🌿  Wellbeing Companion  🌿                ║
║  Share how you're feeling and I'll craft a plan     ║
║  for your day. Type 'quit' to exit.                 ║
╚══════════════════════════════════════════════════════╝
"""


def _ask_optional(prompt: str, default: str = "") -> str:
    val = input(f"  {prompt} [{default}]: ").strip()
    return val if val else default


def _parse_mood(text: str) -> Mood | None:
    text = text.strip().lower()
    try:
        return Mood(text)
    except ValueError:
        return None


def _parse_focus(text: str) -> list[FocusArea]:
    parts = [p.strip().lower() for p in text.split(",") if p.strip()]
    areas = []
    for p in parts:
        try:
            areas.append(FocusArea(p))
        except ValueError:
            pass
    return areas


def _print_response(resp: ConversationResponse) -> None:
    print("\n" + "─" * 56)
    print("💬 Companion:")
    print(resp.empathetic_reply)
    print()
    print("📋 Your Plan for Today:")
    for i, action in enumerate(resp.plan.actions, 1):
        print(f"  {i}. {action.title} ({action.duration_minutes} min)")
        print(f"     {action.description}")
        print(f"     Why: {action.reasoning}")
        print()
    print(f"  Overall: {resp.plan.overall_reasoning}")
    print()
    print(f"🔍 Reflection — emotion: {resp.sentiment.primary_emotion} "
          f"(intensity {resp.sentiment.intensity:.1f}), "
          f"themes: {', '.join(resp.sentiment.themes)}")
    print("─" * 56 + "\n")


def single_turn(text: str, llm, retriever: WellbeingRetriever) -> None:
    """Run one message through the workflow and print JSON."""
    req = ConversationRequest(
        message=UserMessage(text=text),
    )
    resp = run_workflow(req, llm=llm, retriever=retriever)
    print(resp.model_dump_json(indent=2))


def interactive(llm, retriever: WellbeingRetriever) -> None:
    """Multi-turn interactive session."""
    print(WELCOME)
    session_id = uuid.uuid4().hex
    print(f"  Session: {session_id}\n")

    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye! Take care of yourself. 🌱")
            break

        if not text or text.lower() in ("quit", "exit", "q"):
            print("Goodbye! Take care of yourself. 🌱")
            break

        # Optional context gathering (first turn only on first message)
        mood_str = _ask_optional(
            "Current mood? (great/good/okay/low/stressed/anxious/sad)", ""
        )
        focus_str = _ask_optional(
            "Focus areas? (sleep,exercise,nutrition,mindfulness,social,productivity,relaxation)", ""
        )
        time_str = _ask_optional("Available minutes today?", "60")

        mood = _parse_mood(mood_str)
        focus = _parse_focus(focus_str)
        try:
            avail = int(time_str) if time_str else 60
        except ValueError:
            avail = 60

        req = ConversationRequest(
            session_id=session_id,
            message=UserMessage(
                text=text,
                mood=mood,
                focus_areas=focus,
                available_minutes=avail,
            ),
        )

        print("\n⏳ Thinking...\n")
        try:
            resp = run_workflow(req, llm=llm, retriever=retriever)
            _print_response(resp)
        except Exception as exc:
            print(f"\n❌ Error: {exc}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Wellbeing Companion CLI")
    parser.add_argument(
        "--once",
        type=str,
        default=None,
        help="Run a single message (non-interactive) and output JSON",
    )
    args = parser.parse_args()

    setup_logging()
    llm = create_llm()
    retriever = WellbeingRetriever()

    if args.once:
        single_turn(args.once, llm, retriever)
    else:
        interactive(llm, retriever)


if __name__ == "__main__":
    main()
