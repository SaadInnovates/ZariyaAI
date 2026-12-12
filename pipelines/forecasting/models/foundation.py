"""Pretrained time-series foundation models used zero-shot (no training on our data): Chronos (Amazon), TimesFM
(Google) and TiRex-2 (NX-AI). Only checkpoints whose weights are Apache-2.0 are candidates (`MODELS`). TimesFM 3.0
weights are non-commercial / non-production (checked on Hugging Face 2026-12-10 and 2026-12-12): it is listed in
`BENCHMARK_ONLY`, may be scored for comparison, and can never be promoted (ADR-0014).

How a forecast is made for (series, origin week t, horizon h):
- context = the observed weekly prices of that series up to and including week t (at most CONTEXT_WEEKS weeks);
  weeks without an AMIS price stay NaN — Chronos reads them as missing; TimesFM interpolates internally;
- trailing weeks without a price are cut off, so the context ends at the last observation (lag k weeks before t,
  k <= MAX_ANCHOR_AGE_WEEKS, the same anchor rule as every other model); the model forecasts k + h steps and
  step k + h is the forecast for week t + h;
- the median of the predicted distribution is the point forecast; the 10 % / 90 % quantiles are kept for interval
  coverage (they are not served yet).

Leakage: the context never contains a week after the origin, and the models never see our targets (zero-shot).
torch / chronos / timesfm are imported only inside the loaders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.splits import Fold

CONTEXT_WEEKS = 512
QUANTILES = (0.1, 0.5, 0.9)
# TiRex-2 pads every context to 2,048 steps by default; our contexts are <= 512 weeks. Without padding it is ~2.5x
# faster on CPU (measured 2026-12-12) at a small accuracy cost (NX-AI docs). Evaluation and serving use the same value.
TIREX_PAD_CONTEXT = False

# name -> library family + Hugging Face checkpoint (all Apache-2.0)
MODELS: dict[str, dict[str, str]] = {
    "chronos3_mini": {"library": "chronos", "repo": "amazon/chronos-3-mini"},
    "chronos3_small": {"library": "chronos", "repo": "amazon/chronos-3-small"},
    "chronos2": {"library": "chronos", "repo": "amazon/chronos-2"},
    "timesfm25": {"library": "timesfm", "repo": "google/timesfm-2.5-200m-pytorch"},
    "tirex2": {"library": "tirex2", "repo": "NX-AI/TiRex-2"},
}

# Scored for comparison only - never written as candidate predictions, never promoted (licence, ADR-0014).
BENCHMARK_ONLY: dict[str, dict[str, str]] = {
    "timesfm3": {"library": "timesfm3", "repo": "google/timesfm-3.0-pytorch",
                 "licence": "timesfm-non-commercial-license-v1.0"},
}
ALL_MODELS = {**MODELS, **BENCHMARK_ONLY}


def models_of(library: str) -> list[str]:
    return [n for n, m in ALL_MODELS.items() if m["library"] == library]


def cuda_ok(library: str) -> bool:
    """TiRex-2's CUDA kernels need compute capability >= 8.0 (Ampere: A100, L4); a Colab T4 (7.5) runs it on CPU."""
    import torch

    if not torch.cuda.is_available():
        return False
    return library != "tirex2" or torch.cuda.get_device_capability(0) >= (8, 0)


class Predictor(Protocol):
    """contexts (1-d float arrays, NaN = missing) -> quantiles of shape (n, steps, len(QUANTILES))."""
    def __call__(self, contexts: list[np.ndarray], steps: int) -> np.ndarray: ...


def resolve_revision(repo: str) -> str | None:
    """The current commit of the checkpoint on Hugging Face (pinned in the model metadata); None when offline."""
    try:
        from huggingface_hub import model_info

        return model_info(repo).sha
    except Exception:                                # noqa: BLE001 - offline: load whatever is cached
        return None


def load_predictor(name: str, revision: str | None = None, device: str | None = None, batch_size: int = 256) -> Predictor:
    spec = ALL_MODELS[name]
    import torch

    device = device or ("cuda" if cuda_ok(spec["library"]) else "cpu")
    if device == "cuda" and not cuda_ok(spec["library"]):
        device = "cpu"
    if spec["library"] == "chronos":
        from chronos import BaseChronosPipeline

        pipe = BaseChronosPipeline.from_pretrained(spec["repo"], revision=revision, device_map=device,
                                                   dtype=torch.float32)

        def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
            # cross_learning=False: Chronos-3 defaults to sharing information between all series of a batch. In a
            # walk-forward batch that could leak later weeks; in serving it would make a forecast depend on which other
            # series were requested with it. Every series is forecast on its own, exactly as the ML service does.
            q, _ = pipe.predict_quantiles([torch.tensor(c, dtype=torch.float32) for c in contexts],
                                          prediction_length=steps, quantile_levels=list(QUANTILES),
                                          batch_size=batch_size, cross_learning=False)
            # Chronos-2/3 return one (n_variates=1, steps, q) tensor per series
            return np.stack([np.asarray(t.float().cpu()).reshape(steps, len(QUANTILES)) for t in q])

        return predict

    if spec["library"] == "tirex2":
        import os

        if os.name == "nt":
            # TiRex-2 lets PyTorch compile kernels at run time, which needs the MSVC compiler on Windows; eager mode
            # gives the same numbers (checked 2026-12-12) without it
            import torch._dynamo

            torch._dynamo.config.disable = True
        from tirex2 import TimeseriesType, load_model

        tx = load_model(spec["repo"], device=device, hf_kwargs={"revision": revision} if revision else None)
        levels = [round(float(q), 2) for q in tx._quantile_levels()]
        idx = [levels.index(q) for q in QUANTILES]

        def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
            ts = [TimeseriesType(target=torch.tensor(c, dtype=torch.float32).unsqueeze(0), past_covariates=None,
                                 future_covariates=None) for c in contexts]
            out = tx.forecast(ts, prediction_length=steps, output_type="numpy", batch_size=batch_size,
                              pad_context=TIREX_PAD_CONTEXT)
            # one (n_targets=1, quantiles, steps) array per series; NaN in the context = missing (left as is)
            return np.stack([np.asarray(o)[0][idx].T for o in out])

        return predict

    if spec["library"] == "timesfm3":
        from timesfm3 import TimesFM3Forecaster

        fc = TimesFM3Forecaster.from_pretrained(spec["repo"], device=device, revision=revision,
                                                per_core_batch_size=min(batch_size, 64))
        levels = [round(float(q), 2) for q in fc.config.quantiles]
        idx = [levels.index(q) for q in QUANTILES]

        def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
            # one 1-d context per series: no variate attention across series (each is forecast on its own)
            outs = fc.predict_batch([c.astype("float32") for c in contexts], horizon=steps, return_quantiles=True,
                                    make_positive=True, use_symmetric_averaging=True)
            return np.stack([np.asarray(o.quantiles)[:steps, idx] for o in outs])

        return predict

    import timesfm

    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(spec["repo"], revision=revision)
    model.compile(timesfm.ForecastConfig(max_context=CONTEXT_WEEKS, max_horizon=128, normalize_inputs=True,
                                         use_continuous_quantile_head=True, force_flip_invariance=True,
                                         infer_is_positive=True, fix_quantile_crossing=True,
                                         per_core_batch_size=min(batch_size, 128)))
    levels = [round(0.1 * i, 1) for i in range(1, 10)]          # quantile head: [mean, 0.1 ... 0.9]
    idx = [1 + levels.index(q) for q in QUANTILES]

    def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
        _, qf = model.forecast(horizon=steps, inputs=[c.astype("float32") for c in contexts])
        return np.asarray(qf)[:, :steps, idx]

    return predict


def context_at(series: pd.Series, origin: pd.Timestamp, context_weeks: int = CONTEXT_WEEKS) -> tuple[np.ndarray, int] | None:
    """Weekly values up to `origin` ending at the last observation, and that observation's lag (weeks) before
    `origin`; None if there is no observation within MAX_ANCHOR_AGE_WEEKS."""
    past = series.loc[:origin]
    observed = np.flatnonzero(past.notna().to_numpy())
    if len(observed) == 0:
        return None
    lag = len(past) - 1 - observed[-1]
    if lag > C.MAX_ANCHOR_AGE_WEEKS:
        return None
    values = past.to_numpy(dtype="float64")[: observed[-1] + 1][-context_weeks:]
    return values, int(lag)


@dataclass
class _Job:
    series: str
    origin: pd.Timestamp
    lag: int
    context: np.ndarray


def forecast_many(predictor: Predictor, wide: pd.DataFrame, origins: list[pd.Timestamp], horizons,
                  context_weeks: int = CONTEXT_WEEKS) -> pd.DataFrame:
    """Long table [series, origin, horizon, q10, q50, q90] for every (series, origin) with a usable anchor."""
    jobs = []
    for origin in origins:
        for sid in wide.columns:
            got = context_at(wide[sid], origin, context_weeks)
            if got is not None:
                jobs.append(_Job(sid, origin, got[1], got[0]))
    cols = ["series", "origin", "horizon"] + [f"q{int(q * 100)}" for q in QUANTILES]
    if not jobs:
        return pd.DataFrame(columns=cols)
    steps = max(horizons) + max(j.lag for j in jobs)
    q = predictor([j.context for j in jobs], steps)
    rows = []
    for j, qj in zip(jobs, q):
        for h in horizons:
            rows.append([j.series, j.origin, h, *map(float, qj[j.lag + h - 1])])
    return pd.DataFrame(rows, columns=cols)


def walk_forward_foundation(wide: pd.DataFrame, folds: list[Fold], predictor: Predictor, horizons=C.EVALUATED_HORIZONS,
                            context_weeks: int = CONTEXT_WEEKS,
                            progress: Callable[[int, int], None] | None = None) -> pd.DataFrame:
    """Zero-shot forecasts for every test origin of every fold. One predictor call per ORIGIN, so a model that
    shares information inside a batch can never see a week after the origin (second guard next to
    cross_learning=False)."""
    parts = []
    for n, fold in enumerate(folds):
        for origin in fold.test_origins:
            parts.append(forecast_many(predictor, wide, [origin], horizons, context_weeks))
        if progress:
            progress(n + 1, len(folds))
    return pd.concat(parts, ignore_index=True)


def save_config(directory, name: str, revision: str | None, context_weeks: int = CONTEXT_WEEKS) -> dict:
    import json
    from pathlib import Path

    cfg = {"model": name, **MODELS[name], "revision": revision, "context_weeks": context_weeks,
           "quantiles": list(QUANTILES), "zero_shot": True}
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    (d / "foundation_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def load_config(directory) -> dict:
    import json
    from pathlib import Path

    return json.loads((Path(directory) / "foundation_config.json").read_text(encoding="utf-8"))
