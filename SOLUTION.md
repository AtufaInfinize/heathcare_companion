# Wellbeing Companion — Solution Document

> **Submission for:**  Realtime Health Care Support
> **Author:** Atufa Shireen
> **Stack:** Python 3.12 · LangGraph · LiteLLM · FastAPI · Amazon Nova Sonic · SQLite

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Core Workflow Design](#3-core-workflow-design)
4. [Beyond the Brief — Extra Features](#4-beyond-the-brief--extra-features)
5. [Content Integration & Retrieval](#5-content-integration--retrieval)
6. [Reflection Signals & Guardrails](#6-reflection-signals--guardrails)
7. [Structured Logging & Observability](#7-structured-logging--observability)
8. [Setup & Reproduction](#8-setup--reproduction)
9. [API Reference & Example Payloads](#9-api-reference--example-payloads)
10. [Testing](#10-testing)
11. [Deployment](#11-deployment)
12. [Design Decisions & Trade-offs](#12-design-decisions--trade-offs)
13. [Project Structure](#13-project-structure)

---

## 1. Executive Summary

This submission implements a **multi-step LLM-orchestrated wellbeing conversation system** that accepts a user's free-text input (along with optional mood, focus areas, and time constraints), runs it through a three-node LangGraph workflow (sentiment analysis → empathetic reply with tool-driven content retrieval → safety validation), and returns a conversational empathetic response paired with an actionable, explainable wellbeing plan.

**What the assignment asked for:**
- Multi-step LLM workflow producing empathetic reply + action plan ✓
- Structured wellbeing knowledge integration ✓
- Reflection signals (sentiment/theme analysis) ✓
- Minimal interface (web API or CLI) ✓
- Structured logging with database persistence ✓

**What this solution adds beyond the brief:**
- **Real-time voice conversations** via Amazon Nova Sonic v2 (bidirectional speech-to-speech streaming over WebSocket)
- **Client-side barge-in detection** (interrupt the assistant mid-sentence by speaking)
- **LLM-driven tool calling** for content retrieval (the model decides *when* and *what* to retrieve rather than always retrieving)
- **Unified browser UI** with three tabs — Chat, Voice, and Stats
- **Session analytics dashboard** with sentiment tracking, guardrail pass rates, workflow performance metrics, and action plan history
- **Voice + Chat session switching** in the analytics tab
- **One-command cloud deployment** to AWS ECS Fargate via `deploy.sh`
- **Docker containerisation** with health checks

---

## 2. Architecture Overview

### Design Philosophy

The system is built around a **LangGraph state machine** — a directed acyclic graph where each node performs a focused task and passes enriched state to the next. This gives us:

- **Explicit data flow**: every piece of context (sentiment, retrieved content, user preferences) is visible in the typed graph state
- **Provider agnosticism**: [LiteLLM](https://github.com/BerriAI/litellm) wraps 100+ model providers behind a single interface — swap providers by changing one env var
- **Dual modality**: the same wellbeing workflow powers both text chat (REST) and voice sessions (WebSocket + Nova Sonic)

### System Architecture Diagram

```
                          ┌─────────────────────────────────────────────────────────────┐
                          │                    Browser (index.html)                      │
                          │  ┌──────────┐    ┌──────────┐    ┌────────────────────────┐  │
                          │  │ Chat Tab │    │Voice Tab │    │ Stats / Analytics Tab  │  │
                          │  │ (REST)   │    │ (WS)     │    │ (REST)                 │  │
                          │  └────┬─────┘    └─────┬────┘    └──────────┬─────────────┘  │
                          └───────┼────────────────┼────────────────────┼────────────────┘
                                  │                │                    │
                          ── HTTP ┼ ── WebSocket ──┼──── HTTP ─────────┼──────
                                  │                │                    │
                          ┌───────▼────────────────▼────────────────────▼────────────────┐
                          │                    FastAPI Application                        │
                          │                                                              │
                          │  POST /chat          WS /voice     GET /sessions/{id}/stats  │
                          │      │                   │              │                     │
                          │      │          ┌────────▼─────────┐   │                     │
                          │      │          │  Nova Sonic v2   │   │                     │
                          │      │          │  (Bedrock bidi   │   │                     │
                          │      │          │   stream)        │   │                     │
                          │      │          └────────┬─────────┘   │                     │
                          │      │                   │              │                     │
                          │      ▼                   ▼              │                     │
                          │  ┌─────────────────────────────────┐   │                     │
                          │  │     LangGraph Workflow Engine    │   │                     │
                          │  │                                 │   │                     │
                          │  │  ┌───────────────────────────┐  │   │                     │
                          │  │  │ 1. Analyse Sentiment      │  │   │                     │
                          │  │  │    (emotion, intensity,    │  │   │                     │
                          │  │  │     themes, summary)       │  │   │                     │
                          │  │  └─────────────┬─────────────┘  │   │                     │
                          │  │                │                 │   │                     │
                          │  │  ┌─────────────▼─────────────┐  │   │                     │
                          │  │  │ 2. Companion Reply        │  │   │                     │
                          │  │  │    (empathetic response +  │  │   │                     │
                          │  │  │     action plan)           │  │   │                     │
                          │  │  │          │                 │  │   │                     │
                          │  │  │    ┌─────▼──────┐         │  │   │                     │
                          │  │  │    │ Tool Call? │─── Yes ──┤  │   │                     │
                          │  │  │    │ (LLM      │          │  │   │                     │
                          │  │  │    │  decides)  │  retrieve│  │   │                     │
                          │  │  │    └────────────┘  content │  │   │                     │
                          │  │  └─────────────┬─────────────┘  │   │                     │
                          │  │                │                 │   │                     │
                          │  │  ┌─────────────▼─────────────┐  │   │                     │
                          │  │  │ 3. Validate Output        │  │   │                     │
                          │  │  │    (guardrails: safety,    │  │   │                     │
                          │  │  │     medical, crisis)       │  │   │                     │
                          │  │  └───────────────────────────┘  │   │                     │
                          │  └─────────────────────────────────┘   │                     │
                          │                   │                     │                     │
                          │                   ▼                     ▼                     │
                          │            ┌────────────────────────────────────┐             │
                          │            │        SQLite Database             │             │
                          │            │  sessions │ messages │ step_logs   │             │
                          │            │  checkpoints                       │             │
                          │            └────────────────────────────────────┘             │
                          └──────────────────────────────────────────────────────────────┘
```

### Voice Architecture (Nova Sonic)

```
Browser Mic ───PCM 16kHz───▶ WebSocket ──▶ FastAPI ──▶ Bedrock Nova Sonic v2
                                                       (bidirectional stream)
Browser Speaker ◀──PCM 24kHz── WebSocket ◀── FastAPI ◀──┘
                                                │
                                                └──▶ Background Analytics
                                                     (sentiment + plan
                                                      on each turn's transcript)
```

When a voice turn completes, the handler spawns a background task that runs the text-based workflow on the transcript. This gives the user **immediate spoken empathy** from Nova Sonic plus a **structured plan and sentiment badge** that appear in the UI in real time.

---

## 3. Core Workflow Design

### LangGraph State Machine

The workflow is defined as a compiled `StateGraph` with a typed `WorkflowState`:

```python
class WorkflowState(TypedDict, total=False):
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
```

**Graph topology (with explicit tool-calling loop):**

```
analyse_sentiment  →  call_llm ──[has tool_calls?]──→ execute_tools ──┐
                          │                                            │
                          │ (no)                              (loop back)
                          ↓
                     parse_reply  →  validate_output  →  END
```

### Node 1: Sentiment Analysis

Extracts structured reflection signals from user input:

```json
{
  "primary_emotion": "anxious",
  "intensity": 0.7,
  "themes": ["work stress", "sleep difficulty"],
  "summary": "User is experiencing moderate anxiety related to work deadlines and poor sleep."
}
```

This feeds into the companion reply node so the empathetic response can reference the detected emotion and themes, and into the guardrail node so it can verify the response is appropriate for the detected emotional state.

### Node 2: Companion Reply (with LLM Tool Calling)

This is the core node. It produces both the empathetic reply and the action plan in a single LLM call.

**Tool calling for content retrieval:** Rather than always retrieving content (which wastes tokens on follow-up messages like "thanks" or "tell me more"), the LLM *decides* whether to call the `retrieve_wellbeing_content` tool:

```python
@tool
def retrieve_wellbeing_content(
    themes: list[str],
    categories: list[str] = [],
    max_duration: int = 60,
) -> str:
    """Search the wellbeing content library for activities matching themes."""
    items = retriever.retrieve(themes=themes, categories=cats, max_duration=max_duration)
    return formatted_items
```

The LLM is given the tool via `bind_tools()`. If it invokes the tool, the result is injected back into the conversation and the LLM generates the final response with retrieved content. If the conversation doesn't warrant retrieval (e.g., a simple "thank you" message), the LLM skips it and replies directly.

**Output format:**

```json
{
  "reply": "I hear you — carrying that kind of work pressure while not sleeping well sounds really draining...",
  "plan": {
    "actions": [
      {
        "title": "5-Minute Box Breathing",
        "description": "Inhale 4 counts, hold 4, exhale 4, hold 4.",
        "duration_minutes": 5,
        "reasoning": "Directly targets your anxiety by activating the parasympathetic nervous system.",
        "category": "mindfulness"
      }
    ],
    "overall_reasoning": "This plan pairs an immediate calming technique with an evening sleep ritual."
  }
}
```

Every action includes `reasoning` — why it was suggested for *this* user, given *their* detected sentiment and themes.

### Node 3: Guardrails Validation

A safety review node that checks every response before it reaches the user:

- **No medical diagnoses** — the companion should empathise, not diagnose
- **No dismissal of distress** — ensures phrases like "just relax" aren't used
- **Physical safety** — all suggested activities must be safe for anyone
- **Crisis detection** — if suicidal ideation or self-harm themes are detected, crisis resources must be present
- **Respectful language** — no condescension or judgment

Returns `{approved: true/false, issues: [...], suggested_fixes: [...]}`, logged for every response.

---

## 4. Beyond the Brief — Extra Features

### 4.1 Real-Time Voice Mode (Amazon Nova Sonic v2)

The most significant addition is a **full bidirectional voice conversation** interface:

- **No separate STT/TTS pipeline** — Nova Sonic v2 handles speech-to-speech natively on Bedrock
- **Low-latency streaming** — audio chunks flow both directions over a single WebSocket
- **Voice Activity Detection (VAD)** — Nova Sonic detects when the user starts/stops speaking
- **Client-side barge-in** — the user can interrupt the assistant mid-sentence. The browser monitors microphone audio energy (RMS), and when the user speaks during playback, it stops the assistant's audio and resumes listening:

```javascript
// RMS-based barge-in detection during assistant playback
if (isPlaying && Date.now() > bargeInCooldownUntil) {
    let sum = 0;
    for (let i = 0; i < inp.length; i++) sum += inp[i] * inp[i];
    const rms = Math.sqrt(sum / inp.length);
    if (rms > BARGE_IN_RMS_THRESHOLD) {
        bargeInFrames++;
        if (bargeInFrames >= BARGE_IN_FRAMES_NEEDED) {
            stopPlayback();
            isRecording = true;
        }
    }
}
```

- **Background analytics** — after each voice turn, the text-based workflow runs asynchronously on the transcript, sending sentiment badges and action plans to the UI in real time
- **Session persistence** — voice transcripts and analytics are stored in the same SQLite database as text conversations

### 4.2 Session Analytics Dashboard (Stats Tab)

A built-in analytics dashboard accessible from the Stats tab:

| Section | Data Source | Visualisation |
|---------|-----------|---------------|
| **Conversation Summary** | `messages` table | Message counts (total/user/assistant), session duration, mode badge (Chat/Voice) |
| **Sentiment Tracking** | `step_logs` (analyse_sentiment) | Per-turn emotion with intensity bar (green→red gradient), theme tags, mood trend |
| **Workflow Performance** | `step_logs` (all steps) | Average duration per workflow step with visual bars, total workflow time |
| **Guardrails** | `step_logs` (guardrails) | Pass rate percentage, per-turn approved/flagged status with issue details |
| **Action Plans** | `step_logs` (companion_reply) | All generated plans with action titles, categories, durations, and reasoning |

**Session picker:** When both a chat and voice session exist, a toggle at the top of the Stats tab lets the user switch between viewing analytics for either session.

**Auto-switch:** After a voice session ends, the UI automatically transitions to the Stats tab (after 2.5s) showing the voice session's analytics.

### 4.3 Unified Browser UI

Instead of separate pages, the app has a single-page interface with three tabs:

- **Chat** — Multi-turn text conversation with typewriter effect, inline plan cards, and preference controls (mood, focus area, available time)
- **Voice** — Microphone with real-time visualisation bars, live transcript, sentiment badges, and action plan cards
- **Stats** — Analytics dashboard with session picker

### 4.4 One-Command Cloud Deployment

`deploy.sh` handles the full AWS deployment pipeline:
1. Loads environment variables from `.env`
2. Creates ECR repository (if needed)
3. Builds multi-platform Docker image (`linux/amd64`) and pushes to ECR
4. Creates IAM execution role with ECS task execution policy
5. Sets up networking (VPC, subnet, security group with port 8000)
6. Creates CloudWatch log group (7-day retention)
7. Registers ECS task definition with health checks
8. Creates/updates Fargate service and waits for the public IP

---

## 5. Content Integration & Retrieval

### Why TF-IDF (Not Vector Embeddings)

The wellbeing knowledge base (`data/wellbeing_content.json`) contains **27 evidence-based activities across 7 categories** (mindfulness, exercise, sleep, nutrition, social, productivity, relaxation). Each entry has:

- Duration estimates (for time-budget filtering)
- Semantic tags (for retrieval matching)
- Source citations (Harvard Health, WHO, peer-reviewed journals)
- Safety guidelines and crisis resources

At this scale (~30 items), a lightweight **TF-IDF keyword scorer** is:
- **Faster** — no embedding model needed, instant scoring
- **Simpler** — zero infrastructure, no vector DB
- **Equally effective** — with well-tagged items, keyword overlap matches relevance
- **Swappable** — the `retrieve()` interface is the same as what a FAISS/Chroma retriever would implement

### How Retrieval Works

The retriever is wrapped as a **LangChain `@tool`** that the LLM calls via `bind_tools()`:

1. The LLM examines the conversation and decides whether content retrieval is needed
2. If yes, it calls `retrieve_wellbeing_content(themes=["anxiety", "sleep"], categories=["mindfulness"], max_duration=30)`
3. The tool performs TF-IDF search with category and duration filters
4. If no results match filters, it broadens the search by dropping constraints
5. The tool returns formatted results; the LLM uses them to generate the response

This is more efficient than always retrieving — follow-up messages like "tell me more about the breathing exercise" don't trigger unnecessary retrievals.

### Content Structure

```json
{
  "categories": {
    "mindfulness": {
      "description": "Practices that cultivate present-moment awareness and calm",
      "items": [
        {
          "id": "mind-001",
          "title": "5-Minute Box Breathing",
          "description": "Inhale for 4 counts, hold 4, exhale 4, hold 4...",
          "duration_minutes": 5,
          "tags": ["breathing", "stress-relief", "quick"],
          "source": "Harvard Health Publishing"
        }
      ]
    }
  },
  "safety_guidelines": {
    "disclaimer": "...",
    "crisis_resources": [
      {"name": "988 Suicide & Crisis Lifeline", "contact": "call/text 988"}
    ]
  }
}
```

---

## 6. Reflection Signals & Guardrails

### Sentiment Analysis (Reflection)

Every user message passes through a dedicated sentiment analysis node *before* the response is generated. The output is a structured `SentimentSignal`:

```python
class SentimentSignal(BaseModel):
    primary_emotion: str       # e.g., "anxious", "hopeful", "frustrated"
    intensity: float           # 0.0 to 1.0
    themes: list[str]          # e.g., ["work stress", "sleep difficulty"]
    summary: str               # Clinical-style one-liner
```

This serves two purposes:
1. **Informs the companion** — the empathetic reply references detected emotions and themes
2. **Informs the guardrails** — the safety check verifies the response is appropriate for the emotional state

### Guardrails Pipeline

Every response passes through safety validation before reaching the user. The guardrail node checks:

| Check | What it Catches |
|-------|----------------|
| No medical diagnoses | "You might have depression" → flagged |
| No dismissal of distress | "Just try to relax" → flagged |
| Physical safety | "Run a marathon after knee surgery" → flagged |
| Crisis response | Suicidal themes without crisis resources → flagged |
| Respectful language | Condescension or judgment → flagged |

Results are logged for every response and surfaced in the Stats tab with per-turn pass/fail status.

---

## 7. Structured Logging & Observability

### Database Schema

All state is persisted in SQLite:

| Table | Purpose | Key Fields |
|-------|---------|-----------|
| `sessions` | Session lifecycle tracking | `session_id`, `created_at`, `updated_at` |
| `messages` | Full conversation history | `role`, `content`, `metadata` (JSON: mood, plan, guardrails) |
| `step_logs` | Per-node execution timing | `step_name`, `duration_ms`, `input_json`, `output_json` |
| `checkpoints` | Intermediate graph state snapshots | `step_name`, `state_json` |

### What Gets Logged

For every workflow run:
- **Sentiment analysis**: emotion, intensity, themes, duration (ms)
- **Content retrieval** (when tool is called): themes queried, items returned, duration
- **Companion reply**: full response, whether tool was called, duration
- **Guardrails**: approved/flagged, issues list, duration
- **Checkpoints**: state snapshots after sentiment and after reply generation

### Console Logging

Structured logging with configurable format:
- `LOG_FORMAT=text` — human-readable for development
- `LOG_FORMAT=json` — machine-parseable for production (ECS/CloudWatch)

---

## 8. Setup & Reproduction

### Prerequisites

- Python 3.10+
- AWS account with Bedrock access (for default provider and voice mode)
- Nova Sonic v2 model access enabled in Bedrock console (for voice)

### Quick Start

```bash
# 1. Clone and enter the project
cd healthcare_app

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env — set your AWS credentials (or use aws configure / IAM role)

# 5. Run the web server
uvicorn src.main:app --reload --port 8000
```

Then open `http://localhost:8000` in your browser.

### Alternative: Interactive CLI

```bash
# Multi-turn interactive session
python cli.py

# Single-turn (outputs JSON, useful for scripting)
python cli.py --once "I've been stressed and sleeping badly"
```

### LLM Provider Configuration

The `LLM_MODEL` environment variable follows LiteLLM convention:

| Provider | `LLM_MODEL` value | Credentials Needed |
|----------|-------------------|-------------------|
| **AWS Bedrock** (default) | `bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION_NAME` |
| AWS Bedrock (Nova Pro) | `bedrock/amazon.nova-pro-v1:0` | Same AWS credentials |
| OpenAI | `openai/gpt-4o-mini` | `OPENAI_API_KEY` |
| Anthropic (direct) | `anthropic/claude-sonnet-4-5-20250929` | `ANTHROPIC_API_KEY` |
| Ollama (local, free) | `ollama/llama3` | None (run `ollama serve`) |

Change the model by editing one line in `.env` — no code changes needed.

---

## 9. API Reference & Example Payloads

### `POST /chat` — Text Conversation

**Request:**

```json
{
  "session_id": "optional-custom-id",
  "message": {
    "text": "I've been feeling overwhelmed with work and I can't sleep well.",
    "mood": "stressed",
    "focus_areas": ["mindfulness", "sleep"],
    "available_minutes": 30
  }
}
```

Only `text` is required. All other fields are optional and will enrich the response.

**Response:**

```json
{
  "session_id": "a1b2c3...",
  "empathetic_reply": "I hear you — carrying that kind of work pressure while not sleeping well sounds really draining. It makes complete sense that you're feeling overwhelmed. Let's find something that fits into your evening tonight.",
  "plan": {
    "actions": [
      {
        "title": "5-Minute Box Breathing",
        "description": "Inhale 4 counts, hold 4, exhale 4, hold 4. Repeat for 5 minutes.",
        "duration_minutes": 5,
        "reasoning": "Directly targets your anxiety by activating the parasympathetic nervous system — a quick reset you can do right at your desk.",
        "category": "mindfulness"
      },
      {
        "title": "Worry Dump Notepad",
        "description": "Before bed, write down every worry for 5 minutes, then close the notebook.",
        "duration_minutes": 5,
        "reasoning": "Addresses your sleep difficulty by externalising racing thoughts so your mind can let go.",
        "category": "sleep"
      }
    ],
    "overall_reasoning": "This plan pairs an immediate calming technique for your daytime anxiety with a pre-sleep ritual to break the worry-insomnia cycle. Total: 10 minutes, well within your 30-minute window."
  },
  "sentiment": {
    "primary_emotion": "anxious",
    "intensity": 0.7,
    "themes": ["work stress", "sleep difficulty"],
    "summary": "User is experiencing moderate anxiety related to work deadlines and poor sleep quality."
  },
  "timestamp": "2025-01-15T10:30:00Z"
}
```

### `WebSocket /voice` — Real-Time Voice

**Client → Server:**

```json
{"type": "session_start"}
{"type": "audio", "data": "<base64 PCM 16kHz mono>"}
{"type": "session_end"}
```

**Server → Client:**

```json
{"type": "session_started", "session_id": "..."}
{"type": "audio", "data": "<base64 PCM 24kHz>"}
{"type": "transcript", "text": "...", "role": "user|assistant"}
{"type": "turn_end"}
{"type": "barge_in"}
{"type": "sentiment", "data": {"primary_emotion": "...", "intensity": 0.6, ...}}
{"type": "plan", "data": {"actions": [...], "overall_reasoning": "..."}}
{"type": "session_ended"}
```

### `GET /sessions/{session_id}/stats` — Session Analytics

Returns aggregated statistics: message counts, sentiment history, guardrail pass rates, workflow step durations, and action plan history.

### `GET /sessions/{session_id}/history` — Raw Logs

Returns full conversation history and step-level execution logs.

### `GET /health` — Health Check

```json
{"status": "ok", "model": "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0", "nova_sonic_model": "amazon.nova-2-sonic-v1:0"}
```

---

## 10. Testing

```bash
# Run all tests
pytest tests/ -v

# Unit tests only (no LLM or AWS needed)
pytest tests/test_models.py -v

# Integration tests (uses mock LLM, no API keys needed)
pytest tests/test_workflow.py -v
```

Tests use a **mock LLM** that returns deterministic JSON based on the system prompt — no API keys or AWS credentials are needed to run the test suite.

### Test Coverage

**`test_models.py`** — Unit tests:
- Pydantic model validation (UserMessage, SentimentSignal, ActionPlan)
- Boundary tests (empty text rejected, intensity bounds 0–1)
- Retriever tests (theme relevance, category/duration filters, safety guidelines)

**`test_workflow.py`** — Integration tests:
- Full workflow execution with mock LLM
- Minimal input (just free text, no preferences)
- Plan structure validation (every action has title, reasoning, duration)
- Response shape validation (ConversationResponse schema)

---

## 11. Deployment

### Docker

```bash
# Build
docker build -t wellbeing-companion .

# Run
docker run -p 8000:8000 --env-file .env wellbeing-companion
```

### AWS ECS Fargate (One-Command)

```bash
chmod +x deploy.sh
./deploy.sh
```

This handles: ECR repository creation, Docker image build (linux/amd64), IAM role setup, VPC/subnet/security group configuration, CloudWatch log group, ECS cluster + task definition + service creation, and outputs the public URL when the task is running.

### HTTPS for Voice Mode

Voice mode requires HTTPS (browser security requirement for microphone access). Options:

- **ngrok** (free, instant): `ngrok http http://<fargate-ip>:8000`
- **CloudFront** (AWS-native): Place a distribution in front of the Fargate task
- **ALB + ACM** (production): Application Load Balancer with an SSL certificate

---

## 12. Design Decisions & Trade-offs

| Decision | Rationale | Trade-off |
|----------|-----------|-----------|
| **LangGraph** for orchestration | Explicit graph topology, built-in state management, typed state — more transparent than a simple chain | Slightly more boilerplate than a raw function pipeline |
| **LiteLLM** as model gateway | Single interface to 100+ providers. Change `LLM_MODEL` in `.env` to switch — no code changes | Adds a dependency, but its breadth justifies the cost |
| **LLM tool calling** for retrieval | The LLM decides *when* retrieval is needed (not always). Follow-up messages skip unnecessary searches | Requires tool-calling support from the LLM provider |
| **TF-IDF** retriever (not vector DB) | ~30 items — TF-IDF is faster, simpler, and equally effective. The `retrieve()` interface is swappable for FAISS/Chroma | Won't scale to thousands of items without switching to embeddings |
| **Nova Sonic v2** for voice | Real-time speech-to-speech on Bedrock — no separate STT/TTS pipeline, sub-second latency | AWS-specific; voice mode requires Bedrock access |
| **SQLite** for logging | Zero-config persistence, thread-safe with `threading.local()`, no external services | Production at scale would need Postgres/DynamoDB |
| **Guardrails as a graph node** | Every response passes through safety validation — structural, not optional | Adds ~1s latency per response (one extra LLM call) |
| **Single-page UI** (no framework) | Zero build step, instant load, no npm/node dependency. The entire UI is one HTML file | Won't scale to a complex SPA — but fits the scope perfectly |
| **Background analytics for voice** | Voice gets immediate spoken empathy from Nova Sonic; sentiment + plan arrive async seconds later | Plan appears after a short delay, not simultaneously with speech |

### Known Limitations

1. **No authentication** — the API is open. Production would need auth middleware and rate limiting.
2. **Sequential LLM calls** — nodes run sequentially. True async (`ainvoke`) would reduce latency.
3. **ScriptProcessorNode** — the voice client uses the deprecated `ScriptProcessorNode` for broad browser compatibility. `AudioWorklet` would be more performant.
4. **Guardrail depth** — uses the same LLM for safety review. Production should add deterministic regex checks (crisis keywords → hard-coded resource injection) alongside the LLM review.
5. **Voice requires HTTPS** — browser security requirement for microphone access. Local development works on `localhost`; production needs HTTPS via ngrok, CloudFront, or ALB.

---

## 13. Project Structure

```
healthcare_app/
├── SOLUTION.md                          # This document
├── README.md                            # Setup-focused documentation
├── requirements.txt                     # Python dependencies
├── .env.example                         # Environment variable template
├── Dockerfile                           # Container definition
├── deploy.sh                            # One-command AWS ECS Fargate deployment
├── cli.py                               # Interactive & single-turn CLI
├── run_example.sh                       # Quick-start script
│
├── data/
│   └── wellbeing_content.json           # 27 evidence-based activities, 7 categories
│
├── static/
│   └── index.html                       # Unified browser UI (Chat + Voice + Stats)
│
├── src/
│   ├── config.py                        # Settings from environment variables
│   ├── models.py                        # Pydantic models (request, response, state)
│   ├── database.py                      # SQLite: sessions, messages, checkpoints, step_logs
│   ├── llm_factory.py                   # LiteLLM → LangChain adapter
│   ├── main.py                          # FastAPI app (REST + WebSocket + stats)
│   │
│   ├── voice/
│   │   ├── nova_sonic.py                # Bedrock Nova Sonic v2 bidirectional stream
│   │   └── websocket_handler.py         # WebSocket ↔ Nova Sonic bridge + background analytics
│   │
│   ├── workflow/
│   │   ├── graph.py                     # LangGraph state machine (3 nodes)
│   │   ├── nodes.py                     # Node implementations + retrieval tool
│   │   ├── prompts.py                   # All prompt templates (sentiment, companion, guardrails)
│   │   └── retriever.py                 # TF-IDF content retriever with filters
│   │
│   └── utils/
│       └── logging.py                   # Structured logging (text/JSON)
│
└── tests/
    ├── test_models.py                   # Unit tests: models, retriever, validation
    └── test_workflow.py                 # Integration tests: full workflow with mock LLM
```

---

## Summary

This solution delivers everything the assignment asks for — a multi-step LLM workflow, content integration, reflection signals, a web API, and structured logging — then extends it with real-time voice, an analytics dashboard, and cloud deployment. The architecture prioritises **transparency** (typed state, explicit graph), **safety** (guardrails on every response), and **flexibility** (swap providers with one env var, extend the content library with one JSON edit).
