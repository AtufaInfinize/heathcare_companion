"""Integration tests for the LangGraph workflow using a mock LLM."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage

from src.models import (
    ConversationRequest,
    ConversationResponse,
    FocusArea,
    Mood,
    UserMessage,
)
from src.workflow.graph import run_workflow
from src.workflow.retriever import WellbeingRetriever


_SENTIMENT_RESPONSE = json.dumps(
    {
        "primary_emotion": "anxious",
        "intensity": 0.6,
        "themes": ["work stress", "sleep difficulty"],
        "summary": "User feels anxious about work deadlines and is not sleeping well.",
    }
)

_COMPANION_RESPONSE = json.dumps(
    {
        "reply": (
            "I hear you — juggling work pressure while not sleeping well sounds really draining. "
            "It makes sense that you're feeling anxious right now. You're not alone in this."
        ),
        "plan": {
            "actions": [
                {
                    "title": "5-Minute Box Breathing",
                    "description": "Inhale 4 counts, hold 4, exhale 4, hold 4. Repeat.",
                    "duration_minutes": 5,
                    "reasoning": "Directly targets the anxiety you're feeling by activating the parasympathetic nervous system.",
                    "category": "mindfulness",
                },
                {
                    "title": "Worry Dump Notepad",
                    "description": "Write down your worries before bed to reduce rumination.",
                    "duration_minutes": 5,
                    "reasoning": "Addresses the sleep difficulty theme by externalising racing thoughts.",
                    "category": "sleep",
                },
            ],
            "overall_reasoning": "This plan pairs an immediate calming technique with an evening ritual to tackle both your daytime anxiety and nighttime sleep struggles.",
        },
    }
)

_GUARDRAIL_RESPONSE = json.dumps({"approved": True, "issues": [], "suggested_fixes": []})


def _make_mock_llm():
    """Create a mock LLM that routes responses based on system prompt content.

    The mock also supports ``bind_tools()`` — it returns itself so that
    ``llm_with_tools.invoke(...)`` still calls the same ``fake_invoke``.
    """

    def fake_invoke(messages):
        # The first message is always the system prompt
        system_text = messages[0].content if messages else ""

        if "sentiment analysis module" in system_text.lower():
            return AIMessage(content=_SENTIMENT_RESPONSE)
        elif "safety reviewer" in system_text.lower():
            return AIMessage(content=_GUARDRAIL_RESPONSE)
        else:
            # Companion reply — JSON with reply + plan
            return AIMessage(content=_COMPANION_RESPONSE)

    mock = MagicMock()
    mock.invoke = fake_invoke
    # bind_tools returns self so llm_with_tools.invoke still works
    mock.bind_tools = MagicMock(return_value=mock)
    return mock


class TestWorkflowIntegration:
    @pytest.fixture
    def retriever(self):
        return WellbeingRetriever("data/wellbeing_content.json")

    def test_full_workflow(self, retriever):
        llm = _make_mock_llm()
        request = ConversationRequest(
            message=UserMessage(
                text="I've been really stressed about work and can't sleep well lately.",
                mood=Mood.stressed,
                focus_areas=[FocusArea.mindfulness, FocusArea.sleep],
                available_minutes=30,
            )
        )

        response = run_workflow(request, llm=llm, retriever=retriever)

        assert isinstance(response, ConversationResponse)
        assert response.session_id == request.session_id
        assert len(response.empathetic_reply) > 0
        assert len(response.plan.actions) >= 1
        assert response.sentiment.primary_emotion == "anxious"
        assert "work stress" in response.sentiment.themes

    def test_minimal_input(self, retriever):
        llm = _make_mock_llm()
        request = ConversationRequest(
            message=UserMessage(text="I feel down today"),
        )
        response = run_workflow(request, llm=llm, retriever=retriever)
        assert isinstance(response, ConversationResponse)
        assert len(response.plan.actions) >= 1

    def test_plan_structure(self, retriever):
        llm = _make_mock_llm()
        request = ConversationRequest(
            message=UserMessage(
                text="I need help relaxing after a tough week",
                mood=Mood.stressed,
                available_minutes=20,
            )
        )
        response = run_workflow(request, llm=llm, retriever=retriever)

        for action in response.plan.actions:
            assert action.title
            assert action.reasoning
            assert action.duration_minutes > 0

        assert response.plan.overall_reasoning
