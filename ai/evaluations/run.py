"""Run the evaluation set: `uv run python -m ai.evaluations.run [--no-llm] [--langsmith] [--only E01,E07] [--pause 20]`.

Without `--no-llm`, the model from LLM_PROVIDER/LLM_MODEL is used (if a key is set); otherwise answers come from
templates. Results are printed and saved to artifacts/evaluations/<timestamp>.json (gitignored). `--langsmith`
also uploads the dataset and runs it as a LangSmith experiment (needs LANGSMITH_API_KEY).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[2]


def output_record(answer, state) -> dict:
    """What evaluators see: the public answer plus the resolved entities and raw tool results."""
    resolved = state.get("resolved")
    return {**answer.model_dump(mode="json"),
            "resolved": resolved.model_dump(mode="json") if resolved else None,
            "tool_results": [r.model_dump(mode="json") for r in state.get("tool_results", [])]}


def evaluate_case(case: dict, llm=None, model_label=None) -> dict:
    from ai.evaluations.dataset import gateway_for
    from ai.evaluations.evaluators import EVALUATORS
    from ai.graphs.analyst import Analyst

    t0 = time.perf_counter()
    answer, state = Analyst(gateway_for(case), llm, model_label).run(case["query"])
    out = output_record(answer, state)
    scores = [ev(out, case["expect"]) for ev in EVALUATORS]
    return {"id": case["id"], "query": case["query"], "mode": out["mode"], "seconds": round(time.perf_counter() - t0, 2),
            "passed": all(s["score"] != 0 for s in scores), "scores": scores, "answer": out["text"],
            "errors": state.get("errors", [])}


def run_langsmith(cases: list[dict], llm, model_label) -> str:
    """Upload the dataset (once) and run an experiment with the same evaluators."""
    from langsmith import Client, evaluate

    from ai.evaluations.dataset import DATASET_NAME, gateway_for
    from ai.evaluations.evaluators import EVALUATORS
    from ai.graphs.analyst import Analyst

    from ai.evaluations.dataset import CASES

    client = Client()
    if not client.has_dataset(dataset_name=DATASET_NAME):
        client.create_dataset(DATASET_NAME, description="Zariya AI Market Analyst — fixture-backed evaluation cases")
    # keep the LangSmith dataset in step with ALL cases in dataset.py (not only the ones run now): add new cases,
    # update changed ones. A dataset created by an `--only` run used to hold just those cases (bug, 2026-12-13).
    record = lambda c: ({"id": c["id"], "query": c["query"], "fixture": c["fixture"]}, {"expect": c["expect"]})  # noqa: E731
    have = {ex.inputs.get("id"): ex for ex in client.list_examples(dataset_name=DATASET_NAME)}
    new = [c for c in CASES if c["id"] not in have]
    if new:
        client.create_examples(dataset_name=DATASET_NAME, examples=[
            {"inputs": record(c)[0], "outputs": record(c)[1]} for c in new])
    for c in CASES:
        ex = have.get(c["id"])
        if ex is not None and (ex.inputs != record(c)[0] or ex.outputs != record(c)[1]):
            client.update_example(ex.id, inputs=record(c)[0], outputs=record(c)[1])
    by_id = {c["id"]: c for c in cases}
    examples = [ex for ex in client.list_examples(dataset_name=DATASET_NAME) if ex.inputs.get("id") in by_id]

    def target(inputs: dict) -> dict:
        answer, state = Analyst(gateway_for(by_id[inputs["id"]]), llm, model_label).run(inputs["query"])
        return output_record(answer, state)

    def wrap(fn):
        def ls_eval(outputs: dict, reference_outputs: dict) -> dict:
            r = fn(outputs, reference_outputs["expect"])
            return {"key": r["key"], "score": r["score"], "comment": r["comment"]}
        ls_eval.__name__ = fn.__name__
        return ls_eval

    res = evaluate(target, data=examples, evaluators=[wrap(f) for f in EVALUATORS],
                   experiment_prefix=f"analyst-{model_label or 'template'}", max_concurrency=1,
                   metadata={"model": model_label or "none"})
    return getattr(res, "experiment_name", str(res))


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv(REPO / ".env", override=False)
    p = argparse.ArgumentParser()
    p.add_argument("--no-llm", action="store_true", help="template answers only (no model calls)")
    p.add_argument("--langsmith", action="store_true", help="also run as a LangSmith experiment")
    p.add_argument("--only", help="comma-separated case ids")
    p.add_argument("--pause", type=float, default=0.0,
                   help="seconds between cases (free LLM tiers limit tokens per minute; Groq free = 8000/min)")
    a = p.parse_args(argv)

    from ai.evaluations.dataset import CASES
    from ai.llm import chat_model, llm_config

    cfg = None if a.no_llm else llm_config()
    llm, label = (chat_model(cfg), cfg.label) if cfg else (None, None)
    cases = [c for c in CASES if not a.only or c["id"] in a.only.split(",")]
    print(f"model: {label or 'none (template answers)'}  cases: {len(cases)}")

    results = []
    for i, c in enumerate(cases):
        if i and a.pause and llm is not None:
            time.sleep(a.pause)
        r = evaluate_case(c, llm, label)
        results.append(r)
        failed = [s["key"] for s in r["scores"] if s["score"] == 0]
        print(f"{r['id']} {'PASS' if r['passed'] else 'FAIL'} mode={r['mode']:<8} {r['seconds']:>5}s "
              + (f"failed: {failed}" if failed else ""))
        for s in r["scores"]:
            if s["score"] == 0:
                print(f"     - {s['key']}: {s['comment']}")

    keys = [s["key"] for s in results[0]["scores"]] if results else []
    summary = {k: f"{sum(s['score'] for r in results for s in r['scores'] if s['key'] == k and s['score'] is not None)}"
                  f"/{sum(1 for r in results for s in r['scores'] if s['key'] == k and s['score'] is not None)}"
               for k in keys}
    n_pass = sum(r["passed"] for r in results)
    print(f"\ncases passed: {n_pass}/{len(results)}")
    for k, v in summary.items():
        print(f"  {k:<22} {v}")

    out_dir = REPO / "artifacts" / "evaluations"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"analyst_{stamp}.json"
    path.write_text(json.dumps({"model": label, "cases_passed": n_pass, "cases": len(results), "summary": summary,
                                "results": results}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"saved {path.relative_to(REPO)}")

    if a.langsmith:
        from ai.llm import configure_tracing
        if not configure_tracing():
            print("LangSmith: no API key / tracing off; skipped the upload.")
        else:
            print(f"LangSmith experiment: {run_langsmith(cases, llm, label)}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
