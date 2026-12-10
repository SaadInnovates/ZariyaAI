"""Chat model and tracing configuration from the environment (ADR-0007, LANGSMITH_EVALUATION §1).

No key or no model name -> `chat_model()` returns None and the analyst answers from deterministic templates;
nothing here ever raises because a credential is missing.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str | None
    max_tokens: int
    timeout: float

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


def llm_config() -> LLMConfig | None:
    provider = os.environ.get("LLM_PROVIDER", "groq").strip().lower()
    model = os.environ.get("LLM_MODEL", "").strip()
    key = os.environ.get("GROQ_API_KEY" if provider == "groq" else "OPENROUTER_API_KEY", "").strip()
    if provider not in ("groq", "openrouter") or not model or not key:
        return None
    return LLMConfig(provider=provider, model=model, api_key=key,
                     base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1") if provider == "openrouter" else None,
                     max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "800") or 800),
                     timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "30") or 30))


def chat_model(cfg: LLMConfig | None = None) -> BaseChatModel | None:
    cfg = cfg or llm_config()
    if cfg is None:
        return None
    if cfg.provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=cfg.model, api_key=cfg.api_key, temperature=0, max_tokens=cfg.max_tokens,
                        timeout=cfg.timeout, max_retries=1)
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=cfg.model, api_key=cfg.api_key, base_url=cfg.base_url, temperature=0,
                      max_tokens=cfg.max_tokens, timeout=cfg.timeout, max_retries=1)


def configure_tracing() -> bool:
    """Remote LangSmith tracing only when requested AND a key exists; otherwise it is switched off for this process
    (the SDK would otherwise try to send traces and log errors). Returns whether tracing is on."""
    wanted = os.environ.get("LANGSMITH_TRACING", "").strip().lower() == "true"
    has_key = bool(os.environ.get("LANGSMITH_API_KEY", "").strip())
    if wanted and not has_key:
        os.environ["LANGSMITH_TRACING"] = "false"
        log.info("LangSmith remote tracing disabled (no API key)")
        return False
    return wanted and has_key
