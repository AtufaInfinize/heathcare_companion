"""Factory for creating a LangChain-compatible ChatModel via LiteLLM.

LiteLLM gives us a single interface to 100+ LLM providers (OpenAI, Anthropic,
Ollama, HuggingFace, Bedrock, etc.) while keeping our code provider-agnostic.

Default provider: AWS Bedrock (Claude Sonnet).
"""

from __future__ import annotations

import logging

from langchain_community.chat_models import ChatLiteLLM

from src.config import settings

logger = logging.getLogger(__name__)


def create_llm() -> ChatLiteLLM:
    """Build a ChatModel from the configured LLM_MODEL string.

    The model string follows LiteLLM convention:
      - "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0"  (default — AWS Bedrock)
      - "openai/gpt-4o-mini"
      - "anthropic/claude-sonnet-4-5-20250929"
      - "ollama/llama3"

    For Bedrock: set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION_NAME
    or use the default AWS credential chain (IAM roles, profiles, SSO).
    """
    model = settings.llm_model
    logger.info("Initialising LLM: model=%s temperature=%.2f", model, settings.llm_temperature)

    llm = ChatLiteLLM(
        model=model,
        temperature=settings.llm_temperature,
        max_tokens=1024,
    )
    return llm
