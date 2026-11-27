# ADR-0007 — LLM provider, agent hosting and tracing

- **Status:** Accepted (revised 2026-11-27 after the owner's decision) · **Date:** 2026-11-26, revised 2026-11-27
- **Supersedes:** the 2026-11-26 draft that proposed Anthropic Claude as the default provider.

## Context
The brief requires LangGraph for the AI Market Analyst and LangSmith for tracing/evaluation, with the LLM
provider configured through environment variables. The owner chose **free, open-weight models served by Groq or
OpenRouter** for Sprint 6. There is **no LangSmith API key** for now. The assistant needs reliable tool calling and
English + Urdu answers.

## Decision
- **Providers:** `LLM_PROVIDER=groq` (via `langchain-groq`) or `LLM_PROVIDER=openrouter` (via `langchain-openai`
  against OpenRouter's OpenAI-compatible API). Both resolve together with `langgraph 1.2.24` (checked on
  2026-11-27: `langchain-groq 1.2.1`, `langchain-openai 1.8.5`). A small factory function builds the chat model
  from `LLM_PROVIDER`, `LLM_MODEL`, the provider's API key and optional base URL. Swapping provider or model is a
  configuration change only.
- **Model choice is deferred to Sprint 6** and made from models *actually available* on the chosen provider at
  that time, using these criteria, tested in our evaluation set: (1) dependable tool/function calling,
  (2) acceptable Urdu output, (3) free-tier rate limits that fit the demo, (4) context length ≥ 32k.
  The chosen model id and the test evidence are recorded here.
- **Design for weaker tool calling:** routing and data retrieval are deterministic graph nodes; the LLM handles
  (a) intent/entity extraction with structured output, validated by Pydantic, with a deterministic fallback,
  and (b) writing the grounded answer. A number-verification node rejects any figure not present in tool results
  (see LANGGRAPH_DESIGN.md). This keeps answers trustworthy even with smaller open models.
- **Hosting:** the graph is a library in `ai/`, executed in-process by Django's `POST /api/v1/assistant/query/`.
- **Tracing:** LangSmith is configured (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`,
  `LANGSMITH_ENDPOINT`; names verified in the langsmith 0.16.2 source) but **disabled until a key exists**; the app
  logs "remote tracing disabled" and continues. Evaluators also run locally under pytest without LangSmith.
  Remote trace verification stays "awaiting credentials" — never claimed.

## Consequences
- Both providers need a (free) API key created by the owner before Sprint 6 live tests; without one, the endpoint
  returns "assistant not configured" and tests use a deterministic stub model.
- Free tiers have rate limits and model line-ups that change; the factory and env-based model id make switching cheap.
- Urdu quality varies between open models; it is measured, not assumed.

## Alternatives considered
- Anthropic Claude (previous draft): not chosen by the owner.
- Self-hosting an open model (e.g. via Ollama) on the VPS: no GPU and limited RAM make this impractical for the MVP.
