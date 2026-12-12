"""File-based model registry and the promotion gate (ADR-0006, ADR-0012 §6).

    artifacts/models/<name>/<version>/model.<ext>      serialised model (never committed - rule 10)
    artifacts/models/<name>/<version>/metadata.json    what it is, what it was trained on, how it scored
    artifacts/models/production.json                   pointer to the production version (changed only by `promote`)

Promotion is explicit: `promote()` refuses a candidate that fails the gate unless `force_reason` is given, and the
pointer file records who/why/when.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipelines.forecasting import config as C

REQUIRED_METADATA = ("name", "version", "family", "horizons", "features", "data_snapshot_sha256",
                     "train_from", "trained_until", "metrics_by_horizon", "code_commit")


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)


def promotion_gate(candidate: dict[int, dict[str, float]], production: dict[int, dict[str, float]] | None = None,
                   horizons=C.SERVED_HORIZONS, tolerance: float = C.PROMOTION_TOLERANCE) -> GateResult:
    """`candidate` / `production`: {horizon: {"mase": .., "mae": ..}} on the SAME folds and pairs."""
    reasons = []
    for h in horizons:
        m = candidate.get(h) or candidate.get(str(h))
        if not m or m.get("mase") is None or math.isnan(m["mase"]):
            reasons.append(f"h={h}: no metrics")
            continue
        if m["mase"] >= 1:
            reasons.append(f"h={h}: MASE {m['mase']:.3f} >= 1 (not better than the naive forecast)")
        if production:
            p = production.get(h) or production.get(str(h))
            if p and m["mae"] > p["mae"] * (1 + tolerance):
                reasons.append(f"h={h}: MAE {m['mae']:.3f} worse than production {p['mae']:.3f} by > {tolerance:.0%}")
    return GateResult(not reasons, reasons)


def model_dir(root: Path, name: str, version: str) -> Path:
    return Path(root) / name / version


def save_metadata(root: Path, metadata: dict[str, Any]) -> Path:
    missing = [k for k in REQUIRED_METADATA if k not in metadata]
    if missing:
        raise ValueError(f"metadata missing: {missing}")
    d = model_dir(root, metadata["name"], metadata["version"])
    d.mkdir(parents=True, exist_ok=True)
    meta = {**metadata, "saved_at_utc": datetime.now(timezone.utc).isoformat()}
    path = d / "metadata.json"
    path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return path


def load_metadata(root: Path, name: str, version: str) -> dict[str, Any]:
    return json.loads((model_dir(root, name, version) / "metadata.json").read_text(encoding="utf-8"))


def production_pointer(root: Path) -> dict[str, Any] | None:
    p = Path(root) / "production.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def promote(root: Path, name: str, version: str, *, by: str, force_reason: str | None = None,
            production_metrics: dict | None = None) -> GateResult:
    """Make <name>/<version> the production model if it passes the gate against the current production model.
    `production_metrics`: the production model re-scored on the candidate's own pairs (preferred - the metrics stored
    with the production model come from other folds/pairs and are only the fallback)."""
    from pipelines.forecasting.models.foundation import BENCHMARK_ONLY

    if name in BENCHMARK_ONLY:      # licence forbids production use (ADR-0014): not even an owner override
        raise ValueError(f"{name} is benchmark-only ({BENCHMARK_ONLY[name]['licence']}) and can never be promoted")
    cand = load_metadata(root, name, version)
    current = production_pointer(root)
    prod_metrics = None
    if current:
        prod_metrics = production_metrics or load_metadata(root, current["name"], current["version"])["metrics_by_horizon"]
    gate = promotion_gate(cand["metrics_by_horizon"], prod_metrics)
    if not gate.passed and not force_reason:
        return gate
    pointer = {"name": name, "version": version, "promoted_at_utc": datetime.now(timezone.utc).isoformat(),
               "promoted_by": by, "gate_passed": gate.passed, "gate_reasons": gate.reasons,
               "forced_reason": force_reason, "previous": current}
    (Path(root) / "production.json").write_text(json.dumps(pointer, indent=2), encoding="utf-8")
    return gate
