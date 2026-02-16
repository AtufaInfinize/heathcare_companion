# Wellbeing Companion

A personalised wellbeing conversation service that combines user state, curated wellbeing content, and multi-step LLM orchestration to produce an empathetic response paired with an actionable day plan. Supports both **text chat** and **real-time voice** conversations powered by Amazon Nova Sonic.

---

## Architecture Overview

### Design Philosophy

The system is built around a **LangGraph state machine** — a directed acyclic graph where each node performs a focused task and passes enriched state to the next. This gives us:

- **Explicit data flow**: every piece of context (sentiment, retrieved content, user preferences) is visible in the graph state.
- **Parallelism where it matters**: the empathetic reply and action planner run concurrently after content retrieval, cutting wall-clock latency.
- **Provider agnosticism**: [LiteLLM](https://github.com/BerriAI/litellm) wraps 100+ model providers behind a single interface. Default is **AWS Bedrock** (Claude Sonnet), swappable by changing one env var.
- **Multimodal interaction**: text chat via REST API + real-time voice via WebSocket (Amazon Nova Sonic on Bedrock).

### Text Workflow Graph

```
┌──────────────────┐
│  Analyse         │   Extracts primary emotion, intensity (0-1),
│  Sentiment       │   themes, and a clinical summary from user input.
└────────┬─────────┘
         │
┌────────▼─────────┐
│  Retrieve        │   TF-IDF keyword search over the wellbeing
│  Content         │   knowledge base, filtered by user preferences.
└────────┬─────────┘
         │
    ┌────┴────┐        Fan-out — these run in parallel:
    ▼         ▼
┌────────┐ ┌──────────┐
│Empathy │ │ Action   │   Empathy: warm conversational reply.
│Reply   │ │ Planner  │   Planner: 1-2 actions with explainability.
└───┬────┘ └────┬─────┘
    └─────┬─────┘
          │                Fan-in:
   ┌──────▼───────┐
   │  Guardrails  │   Safety review — no medical advice, no
   │  Validator   │   dismissal of distress, crisis detection.
   └──────────────┘
```

### Voice Architecture (Nova Sonic)

```
Browser Mic ──▶ WebSocket ──▶ FastAPI ──▶ Bedrock Nova Sonic v2
Browser Spk ◀── WebSocket ◀── FastAPI ◀── (bidirectional stream)
                                  │
                                  └──▶ Text planner workflow
                                       (runs async on transcript)
```

When a voice turn completes, the system also runs the text-based planner
workflow on the transcript to generate a structured action plan.
This gives users **immediate spoken empathy** plus a **structured plan** they can reference later.

### Key Design Choices

| Decision | Rationale |
|---|---|
| **AWS Bedrock** as default provider | Unified access to Claude (text) and Nova Sonic (voice) under one credential set. |
| **LangGraph** for orchestration | Provides explicit graph topology, built-in state management, and easy parallelism — more transparent than a simple chain. |
| **LiteLLM** as model gateway | Lets users point at OpenAI, Anthropic, Ollama, or any compatible endpoint without code changes. |
| **Nova Sonic v2** for voice | Real-time speech-to-speech on Bedrock — low latency, no separate STT/TTS pipeline needed. |
| **TF-IDF retriever** (not vector DB) | The knowledge base has ~30 items. A lightweight keyword scorer is faster, simpler, and equally effective at this scale. The interface is swappable for FAISS/Chroma. |
| **SQLite** for logging | Zero-config persistence for conversation history, step-level logs with timing, and graph checkpoints. Production-ready swap to Postgres is trivial. |
| **Guardrails as a graph node** | Every response passes through safety validation before reaching the user — this is structural, not optional. |
| **Structured JSON outputs** from LLM | Sentiment and action plan nodes demand JSON conforming to Pydantic schemas, enabling downstream validation and type safety. |

### Content Integration

The curated knowledge base (`data/wellbeing_content.json`) contains 27 evidence-based wellbeing activities across 7 categories (mindfulness, exercise, sleep, nutrition, social, productivity, relaxation). Each entry includes:

- Duration estimates for time-budget filtering
- Semantic tags for retrieval matching
- Source citations (Harvard Health, WHO, peer-reviewed journals)
- Safety guidelines and crisis resources

The retriever uses TF-IDF scoring with category and duration filters. When keyword matching returns no results (e.g., unusual themes), it broadens the search by dropping filters.

---

## Setup Instructions

### Prerequisites

- Python 3.10+
- An **AWS account** with Bedrock access (for default provider + voice)
- Nova Sonic model access enabled in your Bedrock console (for voice)

### 1. Install Dependencies

```bash
cd healthcare_app
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env — set your AWS credentials and model preferences
```

**AWS credentials** can be provided via:
- Environment variables (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION_NAME`)
- AWS CLI profile (`aws configure`)
- IAM role (if running on EC2/ECS/Lambda)

**Provider examples:**

| Provider | `LLM_MODEL` | Credentials |
|---|---|---|
| **AWS Bedrock** (default) | `bedrock/anthropic.claude-sonnet-4-5-v2-20250514` | AWS credentials |
| AWS Bedrock (Nova Pro) | `bedrock/amazon.nova-pro-v1:0` | AWS credentials |
| OpenAI | `openai/gpt-4o-mini` | `OPENAI_API_KEY` |
| Anthropic (direct) | `anthropic/claude-sonnet-4-5-20250929` | `ANTHROPIC_API_KEY` |
| Ollama (local) | `ollama/llama3` | None (run `ollama serve`) |

### 3. Run

#### Option A: Web API + Voice UI (FastAPI)

```bash
uvicorn src.main:app --reload --port 8000
```

- REST API at `http://localhost:8000` (interactive docs at `/docs`)
- Voice client at `http://localhost:8000/static/voice.html`

#### Option B: Interactive CLI

```bash
python cli.py
```

#### Option C: Single-turn CLI (outputs JSON)

```bash
python cli.py --once "I've been stressed and sleeping badly"
```

#### Option D: Example script

```bash
./run_example.sh
```

---

## API Reference

### `POST /chat`

Run the full text-based wellbeing workflow.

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

**Response:**

```json
{
  "session_id": "a1b2c3...",
  "empathetic_reply": "I hear you — carrying that kind of work pressure while not sleeping well sounds really draining...",
  "plan": {
    "actions": [
      {
        "title": "5-Minute Box Breathing",
        "description": "Inhale 4 counts, hold 4, exhale 4, hold 4.",
        "duration_minutes": 5,
        "reasoning": "Directly targets your anxiety by activating the parasympathetic nervous system.",
        "category": "mindfulness"
      },
      {
        "title": "Worry Dump Notepad",
        "description": "Write down your worries before bed.",
        "duration_minutes": 5,
        "reasoning": "Addresses your sleep difficulty by externalising racing thoughts.",
        "category": "sleep"
      }
    ],
    "overall_reasoning": "This plan pairs an immediate calming technique with an evening sleep ritual."
  },
  "sentiment": {
    "primary_emotion": "anxious",
    "intensity": 0.7,
    "themes": ["work stress", "sleep difficulty"],
    "summary": "User is experiencing moderate anxiety related to work deadlines and poor sleep."
  },
  "timestamp": "2025-01-15T10:30:00Z"
}
```

### `WebSocket /voice`

Real-time bidirectional voice session via Amazon Nova Sonic.

**Client → Server messages:**

```json
{"type": "session_start"}                    // Start a voice session
{"type": "audio", "data": "<base64 PCM>"}   // Stream mic audio (16kHz, 16-bit, mono)
{"type": "end_turn"}                         // User stopped speaking
{"type": "start_turn"}                       // User started speaking again
{"type": "session_end"}                      // Close the session
```

**Server → Client messages:**

```json
{"type": "session_started", "session_id": "..."}
{"type": "audio", "data": "<base64 PCM>"}   // Nova Sonic response (24kHz, 16-bit, mono)
{"type": "transcript", "text": "...", "role": "user|assistant"}
{"type": "turn_end"}                         // Nova Sonic finished speaking
{"type": "plan", "data": {...}}              // Action plan from text workflow
{"type": "error", "message": "..."}
{"type": "session_ended"}
```

Open `http://localhost:8000/static/voice.html` for a ready-made browser client.

### `GET /sessions/{session_id}/history`

Retrieve full conversation history and step-level execution logs for a session.

### `GET /health`

Health check — returns configured model names.

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run only model/retriever unit tests (no LLM or AWS needed)
pytest tests/test_models.py -v

# Run workflow integration tests (uses mock LLM, no AWS needed)
pytest tests/test_workflow.py -v
```

Tests use a mock LLM that returns deterministic JSON, so **no API key or AWS credentials are needed** to run the test suite.

---

## Project Structure

```
healthcare_app/
├── README.md
├── requirements.txt
├── .env.example
├── cli.py                        # Interactive & single-turn CLI
├── run_example.sh                # Quick-start script
├── data/
│   └── wellbeing_content.json    # Curated knowledge base (27 activities)
├── static/
│   └── voice.html                # Browser-based voice client
├── src/
│   ├── config.py                 # Settings from environment
│   ├── models.py                 # Pydantic models (request, response, state)
│   ├── database.py               # SQLite logger (sessions, messages, checkpoints)
│   ├── llm_factory.py            # LiteLLM → LangChain adapter (Bedrock default)
│   ├── main.py                   # FastAPI app (REST + WebSocket)
│   ├── voice/
│   │   ├── nova_sonic.py         # Bedrock Nova Sonic bidirectional stream
│   │   └── websocket_handler.py  # WebSocket ↔ Nova Sonic bridge
│   ├── workflow/
│   │   ├── graph.py              # LangGraph state machine definition
│   │   ├── nodes.py              # Node implementations (5 nodes)
│   │   ├── prompts.py            # All prompt templates
│   │   └── retriever.py          # TF-IDF content retriever
│   └── utils/
│       └── logging.py            # Structured logging (text/JSON)
└── tests/
    ├── test_models.py            # Unit tests for models & retriever
    └── test_workflow.py          # Integration tests with mock LLM
```

---

## Logging & Observability

Every workflow run logs:

- **Step-level timing** (milliseconds per node) → `step_logs` table
- **Conversation history** with metadata → `messages` table
- **Graph checkpoints** after key nodes → `checkpoints` table
- **Structured console logs** (set `LOG_FORMAT=json` for machine-readable output)

Voice sessions log both transcripts and action plans to the same database.

Inspect a session's logs via the API:

```bash
curl http://localhost:8000/sessions/{session_id}/history | python -m json.tool
```

---

## Known Trade-offs

1. **Retrieval simplicity**: The TF-IDF retriever is intentionally lightweight. For a production system with hundreds of content items, I'd add a vector store (FAISS or Chroma) with embedding-based retrieval.

2. **Sequential LLM calls**: While empathy and planning fan out, each still makes a synchronous LLM call. True async (`ainvoke`) would reduce latency further.

3. **Guardrail depth**: The safety node uses the same LLM for review. A production system should add deterministic regex checks (crisis keywords → hard-coded resource injection) alongside the LLM review.

4. **Multi-turn context**: Conversation history is stored and passed to prompts, but the current implementation re-runs the full graph per turn rather than resuming from a checkpoint. LangGraph's built-in checkpointing could enable mid-graph resumption.

5. **No authentication**: The API is open. Production would need auth middleware and rate limiting.

6. **Voice browser compatibility**: The voice client uses `ScriptProcessorNode` for audio capture (broad compatibility). An `AudioWorklet`-based implementation would be more performant in production.

7. **Nova Sonic event format**: The bidirectional stream event schema may vary by boto3/Bedrock version. The `NovaSonicSession` class encapsulates all event construction, so adjustments are localised.

---

## Extending the System

- **Add a new content category**: Add entries to `data/wellbeing_content.json` under a new category key — the retriever picks them up automatically.
- **Switch LLM provider**: Change `LLM_MODEL` in `.env`. No code changes.
- **Change voice**: Set `NOVA_SONIC_VOICE_ID` in `.env` (e.g., `matthew`, `amy`, `tiffany`).
- **Add a vector retriever**: Implement the same `retrieve()` interface in a new class, swap it in `graph.py`.
- **Add Streamlit UI**: Import `run_workflow` from `src.workflow.graph` and wrap it in `st.chat_input` / `st.chat_message`.
