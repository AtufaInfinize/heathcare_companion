"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    """Immutable application settings resolved once at startup."""

    # -- LLM provider (LiteLLM model string) ----------------------------------
    # Examples: "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0" (default),
    #           "openai/gpt-4o-mini", "ollama/llama3"
    llm_model: str = field(
        default_factory=lambda: os.getenv(
            "LLM_MODEL", "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0"
        )
    )
    llm_temperature: float = field(
        default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.7"))
    )

    # -- AWS Bedrock -----------------------------------------------------------
    aws_region: str = field(
        default_factory=lambda: os.getenv("AWS_REGION_NAME", "us-east-1")
    )
    aws_access_key_id: str = field(
        default_factory=lambda: os.getenv("AWS_ACCESS_KEY_ID", "")
    )
    aws_secret_access_key: str = field(
        default_factory=lambda: os.getenv("AWS_SECRET_ACCESS_KEY", "")
    )

    # -- Nova Sonic (real-time voice) ------------------------------------------
    nova_sonic_model_id: str = field(
        default_factory=lambda: os.getenv(
            "NOVA_SONIC_MODEL_ID", "amazon.nova-2-sonic-v1:0"
        )
    )
    nova_sonic_voice_id: str = field(
        default_factory=lambda: os.getenv("NOVA_SONIC_VOICE_ID", "tiffany")
    )

    # -- API keys (optional, for non-Bedrock providers) ------------------------
    openai_api_key: str = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )
    anthropic_api_key: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )

    # -- Ollama (local models) -------------------------------------------------
    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    )

    # -- Data / DB paths -------------------------------------------------------
    wellbeing_content_path: str = field(
        default_factory=lambda: os.getenv(
            "WELLBEING_CONTENT_PATH", "data/wellbeing_content.json"
        )
    )
    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///wellbeing.db")
    )

    # -- Server ----------------------------------------------------------------
    host: str = field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8000")))


settings = Settings()
