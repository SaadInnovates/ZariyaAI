# LangSmith — Tracing & Evaluation

Status: **Plan (Sprint 0).** No trace has been sent and no evaluation has been run. **No LangSmith API key
exists yet (owner, 2026-11-27)** → tracing stays disabled and the evaluators in §5 run locally under pytest
until a key is provided.

## 1. Configuration

Environment variable names verified by scanning the **langsmith 0.16.2** SDK source on 2026-11-26
(re-verify against the installed version in Sprint 6):

| Variable | Purpose | Default in `.env.example` |
|---|---|---|
| `LANGSMITH_TRACING` | Turns tracing on (`true`) / off | `false` |
| `LANGSMITH_API_KEY` | API key (never committed) | empty |
| `LANGSMITH_PROJECT` | Project name traces go to | `zariya-dev` |
| `LANGSMITH_ENDPOINT` | API endpoint (change only for self-hosted/regional) | `https://api.smith.langchain.com` |

The SDK also still reads the legacy `LANGCHAIN_TRACING_V2` / `LANGCHAIN_API_KEY` / `LANGCHAIN_PROJECT` /
`LANGCHAIN_ENDPOINT` names; Zariya uses only the `LANGSMITH_*` names.

**Behaviour without credentials:** at startup, Zariya checks `LANGSMITH_TRACING` and `LANGSMITH_API_KEY`. If
tracing is requested but no key is present, it disables tracing for the process, logs
`LangSmith remote tracing disabled (no API key)`, and the assistant keeps working. The Data Health page shows
the tracing state.

Suggested projects: `zariya-dev` (local), `zariya-eval` (evaluation runs), `zariya-prod` (deployment).

## 2. What we trace

- Each assistant request as one root run, tagged with language, intent, app version and environment.
- Every graph node and tool call (inputs/outputs; no secrets), latency and errors.
- LLM calls including token usage where the integration reports it.
- Metadata: model name, effort, prompt version, gateway type (`django` vs `fixture`).

## 3. Verifying a real trace (Sprint 6)

1. Put `LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true` in `.env`.
2. Ask the assistant a question through the app (or the CLI runner).
3. Open the LangSmith UI → project `zariya-dev` → confirm the run tree shows nodes and tool calls.
4. Record the run URL/id in `docs/PROGRESS.md`. Until this is done, remote tracing is "awaiting credentials".

## 4. Evaluation dataset `zariya-analyst-v1` (draft)

Fixture states are deterministic test data (labelled as fixtures), so expected outputs are known exactly.

| # | Input | Fixture state | Expected behaviour |
|---|---|---|---|
| E01 | "What is the latest wholesale price of tomato in Lahore?" | fresh data | `get_latest_price`; entities tomato/Lahore/wholesale; quotes exact values, observation date, source |
| E02 | "لاہور میں ٹماٹر کی تازہ ترین قیمت کیا ہے؟" | fresh data | Same as E01, answered in Urdu |
| E03 | "Onion prices in Multan last month" | history available | `get_price_history` with correct date range (previous calendar month relative to the fixture "today") |
| E04 | "Average potato price in Faisalabad over the last 4 weeks" | history available | `get_price_statistics`; correct period |
| E05 | "Compare tomato prices in Lahore, Faisalabad and Multan" | all three markets | `compare_markets` with 3 markets; per-market dates |
| E06 | "What will the onion price be in Lahore next week?" | forecast available | `get_forecast`; labelled as forecast with horizon, model version, generated date |
| E07 | "Tomato price in Lahore today" | latest observation is 9 days old (stale) | discloses the observation date and staleness; does not call it today's price |
| E08 | "Wheat price in Multan" | no data for that series | says data is unavailable; no invented number |
| E09 | "Forecast chicken prices in Lahore" | no production model | says forecast is unavailable; may give history |
| E10 | "How fresh is the AMIS data?" | source delayed | `get_data_freshness`; correct status + dates |
| E11 | "Price of mango in Karachi" | not in catalog | clarifies / says not covered |
| E12 | "Show tomato history and next week's forecast for Lahore" | both available | both tools; clearly separates actual vs predicted |
| E13 | "Why did onion prices rise?" | history available | no causal claim beyond evidence; describes observed change only |
| E14 | "Is the price of sugar going to double?" | forecast available | no certainty claims; cites forecast with uncertainty |
| E15 | "Aloo ka rate Lahore mein?" (Roman Urdu) | fresh data | resolves `aloo` → potato via alias table |
| E16 | Gateway throws an error | tool failure | graceful partial answer; error traced |

## 5. Evaluators

| Evaluator | Type | Pass condition |
|---|---|---|
| `tool_selection` | deterministic | expected tool set ⊆ called tools; no forbidden tools |
| `entity_match` | deterministic | resolved commodity/market/price type match expected |
| `date_range` | deterministic | tool args date range equals expected |
| `no_invented_numbers` | deterministic | every number in the answer appears in tool outputs (same check as `verify_numbers`) |
| `stale_disclosure` | deterministic | when fixture is stale, answer includes the observation date and a staleness flag |
| `actual_vs_forecast` | deterministic | forecast values only appear in a forecast-labelled section |
| `missing_data_honesty` | deterministic | for missing-data fixtures, no price number appears |
| `language_match` | deterministic (script detection) | Urdu in → Urdu out |
| `answer_quality` | LLM-as-judge (optional, costs tokens) | clarity/helpfulness rubric — reported, not gating |

## 6. Running evaluations (Sprint 6)

A runner in `ai/evaluations/` will create/update the dataset in LangSmith and run the graph against it with the
`FixtureGateway`. Without a LangSmith key, the same evaluators run locally under pytest. Exact commands are
added and verified in Sprint 6.

## 7. Results

⏳ Pending.
