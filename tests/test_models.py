"""Unit tests for Pydantic models and the retriever."""

from __future__ import annotations

import json
import pytest

from src.models import (
    ActionItem,
    ActionPlan,
    ConversationRequest,
    ConversationResponse,
    FocusArea,
    Mood,
    SentimentSignal,
    UserMessage,
)
from src.workflow.retriever import WellbeingRetriever


# ── Model validation ──────────────────────────────────────────────────────


class TestUserMessage:
    def test_minimal(self):
        msg = UserMessage(text="I feel tired")
        assert msg.text == "I feel tired"
        assert msg.mood is None
        assert msg.focus_areas == []

    def test_full(self):
        msg = UserMessage(
            text="I'm anxious about work",
            mood=Mood.anxious,
            focus_areas=[FocusArea.mindfulness, FocusArea.exercise],
            available_minutes=30,
        )
        assert msg.mood == Mood.anxious
        assert len(msg.focus_areas) == 2
        assert msg.available_minutes == 30

    def test_empty_text_rejected(self):
        with pytest.raises(Exception):
            UserMessage(text="")


class TestSentimentSignal:
    def test_valid(self):
        s = SentimentSignal(
            primary_emotion="anxious",
            intensity=0.7,
            themes=["work stress", "sleep difficulty"],
            summary="User is experiencing moderate anxiety related to work.",
        )
        assert s.intensity == 0.7
        assert len(s.themes) == 2

    def test_intensity_bounds(self):
        with pytest.raises(Exception):
            SentimentSignal(primary_emotion="happy", intensity=1.5, themes=[])


class TestActionPlan:
    def test_valid_plan(self):
        plan = ActionPlan(
            actions=[
                ActionItem(
                    title="Box Breathing",
                    description="5 min breathing exercise",
                    duration_minutes=5,
                    reasoning="Helps with anxiety",
                    category="mindfulness",
                )
            ],
            overall_reasoning="A calming plan for an anxious day.",
        )
        assert len(plan.actions) == 1

    def test_empty_actions_rejected(self):
        with pytest.raises(Exception):
            ActionPlan(actions=[], overall_reasoning="Nothing to do.")


class TestConversationRequest:
    def test_auto_session_id(self):
        req = ConversationRequest(message=UserMessage(text="hi"))
        assert len(req.session_id) == 32  # hex uuid4


# ── Retriever ─────────────────────────────────────────────────────────────


class TestRetriever:
    @pytest.fixture
    def retriever(self):
        return WellbeingRetriever("data/wellbeing_content.json")

    def test_loads_items(self, retriever: WellbeingRetriever):
        results = retriever.retrieve(["breathing"], top_k=10)
        assert len(results) > 0

    def test_theme_relevance(self, retriever: WellbeingRetriever):
        results = retriever.retrieve(["sleep", "insomnia", "bedtime"])
        categories = {r.category for r in results}
        assert "sleep" in categories

    def test_category_filter(self, retriever: WellbeingRetriever):
        results = retriever.retrieve(
            ["stress", "calm"], categories=["mindfulness"], top_k=5
        )
        for r in results:
            assert r.category == "mindfulness"

    def test_duration_filter(self, retriever: WellbeingRetriever):
        results = retriever.retrieve(
            ["exercise", "movement"], max_duration=10, top_k=10
        )
        for r in results:
            assert r.duration_minutes <= 10

    def test_empty_themes_returns_empty(self, retriever: WellbeingRetriever):
        results = retriever.retrieve([])
        assert results == []

    def test_safety_guidelines_loaded(self, retriever: WellbeingRetriever):
        sg = retriever.safety_guidelines
        assert "disclaimer" in sg
        assert len(sg.get("crisis_resources", [])) > 0
