"""Pydantic models shared across the application."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class Mood(str, Enum):
    """Coarse-grained mood categories."""

    great = "great"
    good = "good"
    okay = "okay"
    low = "low"
    stressed = "stressed"
    anxious = "anxious"
    sad = "sad"


class FocusArea(str, Enum):
    sleep = "sleep"
    exercise = "exercise"
    nutrition = "nutrition"
    mindfulness = "mindfulness"
    social = "social"
    productivity = "productivity"
    relaxation = "relaxation"


# ---------------------------------------------------------------------------
# Request / Input
# ---------------------------------------------------------------------------


class UserMessage(BaseModel):
    """A single turn from the user."""

    text: str = Field(..., min_length=1, description="Free-text from the user")
    mood: Optional[Mood] = Field(None, description="Self-reported mood")
    focus_areas: list[FocusArea] = Field(
        default_factory=list, description="Preferred wellbeing focus areas"
    )
    available_minutes: Optional[int] = Field(
        None, ge=1, le=1440, description="Minutes available for activities today"
    )


class ConversationRequest(BaseModel):
    """Top-level API request."""

    session_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex,
        description="Unique session identifier (auto-generated if omitted)",
    )
    message: UserMessage


# ---------------------------------------------------------------------------
# Internal pipeline state
# ---------------------------------------------------------------------------


class SentimentSignal(BaseModel):
    """Output of the reflection / sentiment-analysis node."""

    primary_emotion: str
    intensity: float = Field(ge=0.0, le=1.0)
    themes: list[str] = Field(default_factory=list)
    summary: str = ""


class WellbeingContent(BaseModel):
    """A single piece of curated wellbeing content."""

    id: str
    category: str
    title: str
    description: str
    duration_minutes: int = 0
    tags: list[str] = Field(default_factory=list)
    source: str = ""


class ActionItem(BaseModel):
    """One recommended action for the user's day."""

    title: str
    description: str
    duration_minutes: int
    reasoning: str = Field(
        ..., description="Why this action was suggested given the user's context"
    )
    category: str = ""


class ActionPlan(BaseModel):
    """Structured plan returned to the user."""

    actions: list[ActionItem] = Field(
        default_factory=list, max_length=3
    )
    overall_reasoning: str = Field(
        ...,
        description="High-level explanation tying the plan to the user's expressed needs",
    )


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------


class ConversationResponse(BaseModel):
    """Full API response."""

    session_id: str
    empathetic_reply: str
    plan: Optional[ActionPlan] = None
    sentiment: SentimentSignal
    timestamp: datetime = Field(default_factory=datetime.utcnow)
