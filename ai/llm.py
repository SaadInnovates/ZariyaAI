"""Chat model and tracing configuration from the environment (ADR-0007, LANGSMITH_EVALUATION §1).

No key or no model name -> `chat_model()` returns None and the analyst answers from deterministic templates;
nothing here ever raises because a credential is missing.

Several Groq keys (owner decision 2026-12-13: keys of the project team members, each from their own account, used
with their permission): `GROQ_API_KEYS=key1,key2,...` (and/or `GROQ_API_KEY`). The first key is used; when Groq answers
with a rate limit, a rejected key, a server error or no connection, the same request is sent with the next key, and
so on (failover). Keys are never logged.

Gemini fallback (owner decision 2026-12-27): with `GEMINI_API_KEY` set, a request that Groq could not answer goes to
Google Gemini (`GEMINI_MODEL`) through its OpenAI-compatible endpoint, and then to Cohere (`COHERE_API_KEY` +
`COHERE_MODEL`, one or more comma-separated model ids tried in order). A backup without its key or model is skipped.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel

log = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
COHERE_BASE_URL = "https://api.cohere.ai/compatibility/v1"
BACKUP_TIMEOUT_SECONDS = 20.0             # a hanging backup must not use up the whole web request


@dataclass(frozen=True)
class BackupModel:
    model: str
    api_key: str
    base_url: str


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str | None
    max_tokens: int
    timeout: float
    backup_keys: tuple[str, ...] = ()       # tried in order when the previous key fails (Groq only)
    backups: tuple[BackupModel, ...] = ()   # other providers, tried in order after every Groq key (Groq only)

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


def llm_config() -> LLMConfig | None:
    provider = os.environ.get("LLM_PROVIDER", "groq").strip().lower()
    model = os.environ.get("LLM_MODEL", "").strip()
    keys = groq_keys() if provider == "groq" else [os.environ.get("OPENROUTER_API_KEY", "").strip()]
    keys = [k for k in keys if k]
    if provider not in ("groq", "openrouter") or not model or not keys:
        return None
    return LLMConfig(provider=provider, model=model, api_key=keys[0], backup_keys=tuple(keys[1:]),
                     backups=backup_models() if provider == "groq" else (),
                     base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1") if provider == "openrouter" else None,
                     max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "800") or 800),
                     timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "30") or 30))


def backup_models() -> tuple[BackupModel, ...]:
    """Gemini, then the Cohere models; only those that have a key (and, for Cohere, a model id)."""
    out = []
    if key := os.environ.get("GEMINI_API_KEY", "").strip():
        out.append(BackupModel(os.environ.get("GEMINI_MODEL", "").strip() or GEMINI_DEFAULT_MODEL, key, GEMINI_BASE_URL))
    if key := os.environ.get("COHERE_API_KEY", "").strip():
        out += [BackupModel(m.strip(), key, COHERE_BASE_URL)
                for m in os.environ.get("COHERE_MODEL", "").split(",") if m.strip()]
    return tuple(out)


def groq_keys() -> list[str]:
    """`GROQ_API_KEYS` then `GROQ_API_KEY`, both may hold several comma-separated keys; blanks and duplicates
    removed, order kept."""
    raw = os.environ.get("GROQ_API_KEYS", "").split(",") + os.environ.get("GROQ_API_KEY", "").split(",")
    out: list[str] = []
    for k in (x.strip() for x in raw):
        if k and k not in out:
            out.append(k)
    return out


def chat_model(cfg: LLMConfig | None = None) -> BaseChatModel | None:
    cfg = cfg or llm_config()
    if cfg is None:
        return None
    if cfg.provider == "groq":
        import groq
        import openai
        from langchain_openai import ChatOpenAI

        ChatGroq = _groq_chat_class()
        keys = (cfg.api_key, *cfg.backup_keys)
        # with backups, a failing key hands over at once (no retry on the same key); the last client retries once
        clients = [ChatGroq(model=cfg.model, api_key=k, temperature=0, max_tokens=cfg.max_tokens, timeout=cfg.timeout,
                            max_retries=1 if i == len(keys) - 1 and not cfg.backups else 0) for i, k in enumerate(keys)]
        clients += [ChatOpenAI(model=b.model, api_key=b.api_key, base_url=b.base_url, temperature=0,
                               max_tokens=cfg.max_tokens, timeout=min(cfg.timeout, BACKUP_TIMEOUT_SECONDS), max_retries=0)
                    for b in cfg.backups]
        if len(clients) == 1:
            return clients[0]
        log.info("LLM failover: %d Groq key(s), then %s", len(keys), [b.model for b in cfg.backups])
        return clients[0].with_fallbacks(clients[1:],
                                         exceptions_to_handle=(*GROQ_FAILOVER_ERRORS(groq), openai.APIError))
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=cfg.model, api_key=cfg.api_key, base_url=cfg.base_url, temperature=0,
                      max_tokens=cfg.max_tokens, timeout=cfg.timeout, max_retries=1)


def _groq_chat_class():
    """ChatGroq that reports a restricted account as a rejected key. Groq answers it with a 400
    (`organization_restricted`), which would otherwise look like a bad request and stop the failover."""
    import groq
    from langchain_groq import ChatGroq

    class FailoverChatGroq(ChatGroq):
        def _generate(self, *args, **kwargs):
            try:
                return super()._generate(*args, **kwargs)
            except groq.BadRequestError as e:
                if "organization_restricted" not in f"{e} {e.body}":
                    raise
                log.warning("Groq account restricted, trying the next model client")
                raise groq.PermissionDeniedError("Groq organization restricted", response=e.response, body=e.body) from e

    return FailoverChatGroq


def GROQ_FAILOVER_ERRORS(groq) -> tuple[type[BaseException], ...]:  # noqa: N802 - a constant needing the import
    """Errors after which the next key is tried: rate limit, rejected / revoked key, Groq server error, no connection
    or timeout. A bad request (400) is not retried: another key would get the same answer."""
    return (groq.RateLimitError, groq.AuthenticationError, groq.PermissionDeniedError, groq.InternalServerError,
            groq.APIConnectionError)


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
