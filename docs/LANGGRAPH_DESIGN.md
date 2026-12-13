# LangGraph Design — Zariya AI Market Analyst

Status: **Implemented (Sprint 6, `ai/`).** Runs on real tools; answers come from templates until an LLM key is set.

## 1. Goals and non-goals

**Goals:** answer natural-language questions (English/Urdu) about latest prices, history, statistics, market
comparisons, forecasts and data freshness — using only values returned by Zariya tools.

**Non-goals (MVP):** multi-agent systems, free-form web search, RAG over reports (P2 only if real citable
documents exist), giving trading advice as certainty.

## 2. Graph

One `StateGraph`. The LLM does two jobs — understanding the question and writing the answer. Data retrieval,
validation and number checking are deterministic and testable.

```mermaid
flowchart TD
    A[intake<br/>normalise query, detect language] --> B[understand<br/>LLM structured output:<br/>intent + entities]
    B --> C[resolve_entities<br/>map names/aliases to catalog ids]
    C -->|ambiguous or unknown| K[clarify<br/>ask a precise follow-up]
    C --> D[plan_tools<br/>LLM tool calling, tool_choice=auto,<br/>validated; intent-based fallback]
    D --> E[execute_tools<br/>call gateway, collect typed results]
    E --> F[validate_evidence<br/>missing data, staleness, forecast vs actual]
    F --> G[generate_answer<br/>LLM grounded only in tool results]
    G --> H[verify_numbers<br/>every number must appear in tool results]
    H -->|fail, first time| G
    H -->|fail again| T[template_answer<br/>deterministic fallback]
    H -->|pass| I[format_response<br/>sources, observation dates, model metadata]
    T --> I
    K --> I
```

Errors in any node route to `format_response` with a user-facing explanation (see §6).

## 3. State (typed)

```python
class AnalystState(TypedDict):
    query: str
    language: Literal["en", "ur"]
    intent: Literal["latest_price", "history", "statistics", "compare_markets",
                    "forecast", "freshness", "summary", "out_of_scope"] | None
    entities: Entities | None          # commodity, market/city, price_type, date_range, horizon
    resolved: ResolvedEntities | None  # catalog ids + canonical names
    tool_calls: list[ToolCall]         # planned (name + validated args)
    tool_results: list[ToolResult]     # typed outputs incl. provenance
    evidence: EvidenceReport | None    # missing / stale / partial flags
    draft_answer: str | None
    answer: AnalystAnswer | None       # text + citations + flags
    errors: list[AnalystError]
    attempts: int                      # regeneration counter
```

## 4. Tools (all read-only, through `ZariyaDataGateway`)

Every tool output carries **provenance**: `source`, `observation_date(s)`, `fetched_at`, `freshness_status`,
`price_type`, `unit`, and `is_forecast`.

| Tool | Input (Pydantic, strict) | Output |
|---|---|---|
| `get_latest_price` | commodity, market? / city?, price_type (default wholesale) | latest observation(s): min/max/avg as available + provenance |
| `get_price_history` | commodity, market/city, price_type, date_from, date_to, freq (D/W/M) | series points + coverage stats (count, gaps) |
| `get_price_statistics` | commodity, market/city, price_type, period | mean/min/max/std, % change, moving averages — computed by Django analytics |
| `compare_markets` | commodity, markets[] or cities[], price_type, date or period | per-market latest/average values + dates |
| `get_forecast` | commodity, market, price_type, horizon | stored forecast points (+ intervals if available), model version, generated_at, based_on_last_observation_date |
| `get_data_freshness` | source? / commodity? / market? | freshness status, latest observation date, last successful fetch |
| `get_market_overview` (added 2026-12-13, prompt v5) | city, commodity? | the Market report's past growth per year (5 y), risk (size of weekly moves, 3 y), cheapest/dearest month and seasonal swing; ranked top 3 by growth, steadiness and swing (current series only), or one commodity with its best storage record (≥ 5 years); a fixed disclaimer (past prices only, not investment advice, before inflation, no costs) that every answer ends with |

Intent `market_overview` covers "which commodity did well / is risky", "what should I buy, store or invest in",
"best month to buy or sell" (English, Roman Urdu and Urdu keywords; also the LLM). With no city named it answers for
the first catalog city (Lahore) and names it. The assistant describes the past only and never tells the user to buy,
sell, store or invest (prompt rule 5); numbers are verified like every other answer.

Gateway implementations:
- `DjangoServiceGateway` — calls the same Django service functions as the REST API (in-process).
- `FixtureGateway` — deterministic fixtures for tests/evaluation, **labelled as fixtures**; never used in production.

## 5. Grounding rules (system prompt + code guardrails)

1. Use only numbers and dates present in tool results; if a value is missing, say so.
2. Always state the observation date and source for prices; for stale/delayed data, say it's not current.
3. Label forecasts as forecasts, with horizon, model version and generation date; never mix them with actuals.
4. No causal claims from correlations; no guarantees about future prices.
5. Answer in the user's language (Urdu if the query is in Urdu script or Urdu is requested); keep numbers in
   Western digits with "PKR" and the unit.
6. `verify_numbers` extracts numbers from the draft and checks each against tool outputs (allowing formatting
   differences and simple derived values that a tool itself returned, e.g. % change). Unknown numbers → regenerate
   once → otherwise deterministic template answer.

## 6. Error handling

| Situation | Behaviour |
|---|---|
| Commodity/market not in catalog | Clarify with closest catalog matches |
| No data for the requested range | Say so; offer the available date range |
| Stale or delayed source | Answer with latest observation date and an explicit staleness note |
| Forecast unavailable (no production model / ML down) | Say so; return historical context only |
| Tool exception | Logged + traced; user gets a clear partial answer |
| LLM error / refusal / not configured | Deterministic template answer from tool results, or "assistant not configured" |

## 7. LLM configuration (ADR-0007)

Free open-weight models via **Groq** (`langchain-groq`) or **OpenRouter** (`langchain-openai` with OpenRouter's
OpenAI-compatible base URL), selected by `LLM_PROVIDER` / `LLM_MODEL`. The concrete model is chosen in Sprint 6 from
the provider's current line-up by testing tool calling and Urdu on our evaluation set. Because smaller open models
can be less reliable at tool calling, `plan_tools` falls back to a deterministic intent→tool plan whenever the
model's proposal is missing or fails validation, and `verify_numbers` guards every figure in the answer.

## 8. Code layout

```
ai/
  graphs/analyst.py        # StateGraph assembly
  nodes/                   # one module per node
  tools/                   # tool functions + Pydantic schemas
  schemas/                 # state, entities, answer types
  prompts/                 # versioned prompt templates (en/ur)
  evaluations/             # LangSmith dataset + evaluators + runner
```

## 9. Tests

- Node unit tests (deterministic nodes fully; LLM nodes with a stub chat model).
- Graph tests with `FixtureGateway` for each intent, stale data, missing data, unknown entities, tool failure.
- Evaluation suite in LangSmith ([LANGSMITH_EVALUATION.md](LANGSMITH_EVALUATION.md)).
