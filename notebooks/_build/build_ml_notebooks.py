"""Generates the Sprint 4 ML notebooks in notebooks/machine_learning/ (outputs empty). Re-run after editing:
    uv run python notebooks/_build/build_ml_notebooks.py

They run on Google Colab (owner decision 2026-12-03) and locally. Data comes from the dataset snapshot in the PRIVATE
bucket (workflow ml-dataset.yml); results go back to the same bucket (exports/ml_runs/<snapshot id>/<notebook>).
All modelling code lives in pipelines/forecasting — the notebooks only call it and show the results.

    01_dataset_and_baselines            snapshot, gate, coverage, folds, naive / seasonal naive / MA4
    02_arima_baseline                   per-series SARIMA(1,1,1) + Fourier seasonality, walk-forward
    03_xgboost_global                   global XGBoost: plain, + weather anomalies, + 2008-2018 history (ablation)
    04_gru_lstm_global                  small global GRU and LSTM (GPU runtime recommended)
    04b_chronos_zero_shot               pretrained Chronos-3 (mini, small) and Chronos-2, zero-shot
    04c_timesfm_zero_shot               pretrained TimesFM 2.5, zero-shot
    04e_timesfm3_benchmark              pretrained TimesFM 3.0, zero-shot - BENCHMARK ONLY (non-commercial weights)
    04f_tirex2_zero_shot                pretrained TiRex-2 (NX-AI), zero-shot
    04g_chronos2_lora_v2                Chronos-2 + LoRA v2: all series from 2015, yearly adapters, validation-picked
    04h_chronos3_correction             Chronos-3 small + a trained XGBoost correction (stacking), evaluation only
    04i_chronos3_small_lora             Chronos-3 small + LoRA via the model's own loss (experimental), evaluation only
    04j_chronos3_small_ensemble         candidate for 05: zero-shot + LoRA-tuned Chronos-3 small, weighted average
    05_model_comparison_and_selection   same-pairs comparison, gate, final fit, registry + promotion
"""
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

OUT = Path(__file__).resolve().parents[1] / "machine_learning"
META = {"kernelspec": {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"},
        "language_info": {"name": "python"}, "colab": {"provenance": []}}
REPO_URL = "https://github.com/SaadInnovates/ZariyaAI.git"
FOUNDATION_PIP = '"chronos-forecasting>=3.0", "timesfm[torch]>=3.0.2", "peft>=0.17", "tirex-2>=0.5"'
PIP = '"pandas>=3.1.1", "pyarrow>=26", "python-dotenv>=1.2", "boto3>=1.35", "xgboost>=3", "statsmodels>=0.14", "scikit-learn>=1.5"'


def colab_badge(name: str) -> str:
    return (f"[Open in Colab](https://colab.research.google.com/github/SaadInnovates/ZariyaAI/blob/main/"
            f"notebooks/machine_learning/{name}.ipynb) — or run locally: "
            f"`uv run --group ml jupyter lab notebooks/machine_learning/{name}.ipynb`")


SETUP = f'''
# ---- Settings for this run --------------------------------------------------------------------------
BRANCH = "forecast-all-commodities"   # git branch with the code (ADR-0015; switch to "main" after it is merged)
SNAPSHOT = "latest"      # dataset snapshot id from ml-dataset.yml, or "latest"
QUICK = False            # True = small smoke run (few folds, tiny models) to test the notebook end to end
# ------------------------------------------------------------------------------------------------------
import os, subprocess, sys
if "google.colab" in sys.modules:
    REPO = "/content/ZariyaAI"
    if not os.path.isdir(REPO):
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", BRANCH, "{REPO_URL}", REPO], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", {PIP}], check=True)
    os.chdir(REPO)
    sys.path[:0] = [REPO, f"{{REPO}}/packages"]
QUICK = QUICK or os.environ.get("ZARIYA_ML_QUICK") == "1"
SNAPSHOT = os.environ.get("ZARIYA_ML_SNAPSHOT") or SNAPSHOT     # set by scripts/train_models.py

from zariya_common.utilities import colab
print(colab.ensure_runtime())          # restarts Colab once if an old pandas was already loaded
print("bucket keys found:", colab.load_secrets())
'''


def common_start(notebook: str, extra_packages: str = "") -> str:
    return f'''
import json, time
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt

from pipelines.forecasting import config as C
from pipelines.forecasting import experiment as X
from pipelines.forecasting.data import read_snapshot
from pipelines.forecasting.features import build_frame
from pipelines.forecasting.splits import walk_forward
from zariya_common.config.settings import get_settings
from zariya_common.utilities.notebook_runs import environment_info, start_run, write_summary
from zariya_common.utilities.timeutils import PKT

pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30); pd.set_option("display.max_rows", 100)
settings = get_settings()
ctx = start_run("{notebook}")
print("Run id:", ctx.run_id, "| started", ctx.started_at.astimezone(PKT).strftime("%Y-%m-%d %H:%M PKT"), "| QUICK =", QUICK)
print(json.dumps(environment_info(("pandas", "numpy", "pyarrow"{extra_packages})), indent=2))

snap = read_snapshot(colab.fetch_snapshot(SNAPSHOT))
TAG = colab.results_tag("{notebook}", QUICK)          # QUICK results are kept apart from full runs
OUTDIR = X.results_dir(settings.artifacts_dir, snap.id, TAG)
wide, wweather = snap.wide, snap.wweather
print("snapshot", snap.id, "| as of", snap.manifest["as_of"], "| code", snap.manifest.get("code_commit"))
print(f"weekly panel: {{wide.shape[1]}} in-scope series x {{len(wide)}} weeks ({{wide.index[0].date()}} -> {{wide.index[-1].date()}})")
folds = walk_forward(wide.index)
if QUICK:
    folds = folds[-3:]
print(f"walk-forward: {{len(folds)}} folds, refit every {{C.REFIT_EVERY_WEEKS}} weeks, origins {{folds[0].start.date()}} -> {{folds[-1].test_origins[-1].date()}}")
'''


def finish(notebook: str, summary_expr: str) -> str:
    return f'''
summary = {summary_expr}
summary.update({{"snapshot_id": snap.id, "quick": QUICK, "results_dir": str(OUTDIR)}})
write_summary(ctx, summary)
print(json.dumps(summary, indent=2, default=str))
(OUTDIR / "DONE.json").write_text(json.dumps({{"run_id": ctx.run_id, "quick": QUICK}}), encoding="utf-8")
colab.upload_results(snap.id, TAG, [OUTDIR, ctx.run_dir])
'''


def header(title: str, name: str, purpose: str, inputs: str, outputs: str, runtime: str) -> str:
    return f"""
# {title}

{colab_badge(name)}

| | |
|---|---|
| **Purpose** | {purpose} |
| **Inputs** | {inputs} |
| **Outputs** | {outputs} |
| **Runtime** | {runtime} |

**Colab, first time:** add the bucket keys as Colab Secrets (key icon in the left bar; switch *Notebook access* on):
`RAW_S3_ENDPOINT`, `RAW_S3_REGION`, `RAW_S3_BUCKET`, `RAW_S3_ACCESS_KEY_ID`, `RAW_S3_SECRET_ACCESS_KEY` (same values as
in `.env`). Then *Runtime → Run all*. If the first cell restarts the runtime (new pandas), run all again.

Rules: walk-forward only (every model is fitted on targets known at the fold start — no leakage), every model is
compared with the naive baseline on the same pairs, weeks without AMIS prices stay missing (ADR-0012).
"""


NB = {}

# ================================================================================================ 00
NB["00_run_all_on_colab"] = [
    ("md", f"""
# 00 — Run the whole ML pipeline (one click)

{colab_badge("00_run_all_on_colab")}

Runs notebooks **01 → 04, 04b–04g → 05** one after another on the newest dataset snapshot. After each notebook its results and
its executed copy (all cell outputs) go to the private bucket (`exports/ml_runs/<snapshot>/`), so they can be
reviewed without downloading anything by hand. Stops at the first notebook that fails.

**Resume:** if Colab disconnects, just open this notebook again and *Run all* — notebooks already finished for this
snapshot are skipped; once one notebook runs, all later ones run too, so 05 always compares the newest results
(`FORCE = True` in the second code cell runs everything again).

**Before *Run all*:**
1. *Runtime → Change runtime type → **T4 GPU*** (GRU/LSTM in 04, Chronos/TimesFM in 04b/04c, LoRA fine-tuning in 04d).
2. Once only: Colab Secrets (key icon, left bar) `RAW_S3_ENDPOINT`, `RAW_S3_REGION`, `RAW_S3_BUCKET`,
   `RAW_S3_ACCESS_KEY_ID`, `RAW_S3_SECRET_ACCESS_KEY` (values from `.env`), *Notebook access* ON.

Then *Runtime → Run all*. If the first cell restarts the runtime (new pandas), *Run all* once more.
Full run: about 60–100 minutes (04b/04c download ~2 GB of pretrained weights from Hugging Face). `QUICK = True` = 2-minute smoke test (never promotes a model).
"""),
    ("code", SETUP),
    ("code", """
import time
from zariya_common.config.settings import REPO_ROOT
REPO_DIR = str(REPO_ROOT)
os.environ["PYTHONPATH"] = os.pathsep.join([REPO_DIR, os.path.join(REPO_DIR, "packages")])   # child kernels import the repo
os.environ["ZARIYA_ML_QUICK"] = "1" if QUICK else "0"
snap_dir = colab.fetch_snapshot(SNAPSHOT)
os.environ["ZARIYA_ML_SNAPSHOT"] = snap_dir.name
print("snapshot:", snap_dir.name, "| QUICK =", QUICK)

FORCE = False     # True = run every notebook again, even those already finished for this snapshot

STEPS = ["01_dataset_and_baselines", "02_arima_baseline", "03_xgboost_global", "04_gru_lstm_global",
         "04b_chronos_zero_shot", "04c_timesfm_zero_shot", "04d_chronos2_lora", "04e_timesfm3_benchmark",
         "04f_tirex2_zero_shot", "04g_chronos2_lora_v2", "05_model_comparison_and_selection"]
from zariya_common.config.settings import get_settings
RESULTS = get_settings().artifacts_dir / "ml" / snap_dir.name
status, ran = {}, False
for nb in STEPS:
    tag = colab.results_tag(nb, QUICK)
    # once a notebook has run in this session every later one runs too, so 05 always compares the newest results
    if not FORCE and not ran and ((RESULTS / tag / "DONE.json").exists() or colab.results_exist(snap_dir.name, tag)):
        status[nb] = {"ok": True, "skipped": "already finished for this snapshot"}
        print(f"{nb}: already finished - skipped (resume)")
        continue
    ran = True
    t0 = time.time()
    r = subprocess.run([sys.executable, "scripts/run_notebook.py", f"notebooks/machine_learning/{nb}.ipynb",
                        "--timeout", "7200"], capture_output=True, text=True, cwd=REPO_DIR)
    status[nb] = {"ok": r.returncode == 0, "minutes": round((time.time() - t0) / 60, 1)}
    print(f"{nb}: {'OK' if r.returncode == 0 else 'FAILED'} in {status[nb]['minutes']} min")
    # the executed copy (all cell outputs) goes up right away, so a disconnect later loses nothing
    colab.upload_results(snap_dir.name, f"executed-{tag}", [REPO_ROOT / "artifacts" / "notebook_runs" / nb])
    if r.returncode != 0:
        print(r.stdout[-1500:]); print(r.stderr[-3000:])
        break
"""),
    ("code", """
import json; print(json.dumps(status, indent=2))
print("ALL DONE" if len(status) == len(STEPS) and all(v["ok"] for v in status.values()) else "NOT COMPLETE - see the error above")
"""),
]

# ================================================================================================ 01
NB["01_dataset_and_baselines"] = [
    ("md", header("01 — Dataset, folds and baselines", "01_dataset_and_baselines",
                  "Check the snapshot, the serving gate and the coverage of the 21 series; define the walk-forward folds; "
                  "score the three baselines every model must beat",
                  "dataset snapshot `data/ml_snapshots/<id>/` (weekly panel, weather, gate status, manifest with sha256)",
                  "`artifacts/ml/<snapshot>/01_dataset_and_baselines/`: `predictions.parquet` (baselines), "
                  "`metrics_baselines.csv`, `coverage.csv`, `gate.csv`, `folds.csv`; run summary",
                  "< 1 minute")),
    ("code", SETUP),
    ("code", common_start("01_dataset_and_baselines")),
    ("md", "## 1. Snapshot provenance\nCounts and hashes only — no prices are printed."),
    ("code", '''
m = snap.manifest
print(json.dumps({k: m.get(k) for k in ("snapshot_id", "as_of", "code_commit", "weekly", "weather", "rules")}, indent=2))
print("files verified (sha256):", ", ".join(m["files_sha256"]))
'''),
    ("md", "## 2. Serving gate (ADR-0012 §8) as of the snapshot date\nOnly series that pass are forecast in the app; "
           "all 21 are used for training and evaluation."),
    ("code", '''
gate = snap.gate[["series", "passes", "last_obs_date", "weeks_with_obs", "recent_share", "reason"]]
gate.to_csv(OUTDIR / "gate.csv", index=False)
print(f"{int(gate.passes.sum())} of {len(gate)} series pass the serving gate")
gate
'''),
    ("md", "## 3. Coverage per series (training window 2019+ and evaluation window)"),
    ("code", '''
rows = []
for sid in wide.columns:
    s = wide[sid]
    train, evalw = s.loc[C.TRAIN_FROM:C.FIRST_ORIGIN], s.loc[C.FIRST_ORIGIN:]
    obs = s.dropna()
    gaps = s.isna().astype(int).groupby(s.notna().cumsum()).sum()
    rows.append({"series": sid, "group": C.group_of(C.split_series_id(sid)[0]),
                 "first_week": obs.index.min().date() if len(obs) else None, "last_week": obs.index.max().date() if len(obs) else None,
                 "weeks_observed": int(s.notna().sum()), "train_share_2019_2022": round(float(train.notna().mean()), 3),
                 "eval_share_2023_on": round(float(evalw.notna().mean()), 3), "longest_gap_weeks": int(gaps.max())})
coverage = pd.DataFrame(rows)
coverage.to_csv(OUTDIR / "coverage.csv", index=False)
coverage
'''),
    ("md", "## 4. Walk-forward folds\nA fold = refit date + the next 4 weekly origins. A model in a fold only sees targets "
           "that were known at the refit date (`splits.train_mask`)."),
    ("code", '''
pd.DataFrame([{"fold": f.number, "refit_date": f.start.date(), "first_origin": f.test_origins[0].date(),
               "last_origin": f.test_origins[-1].date()} for f in folds]).to_csv(OUTDIR / "folds.csv", index=False)
frame = build_frame(wide, wweather=wweather)
from pipelines.forecasting.splits import train_mask
for f in folds:                                                        # leakage self-check
    for h in C.EVALUATED_HORIZONS:
        tm = (frame.horizon == h) & train_mask(frame.origin, h, f)
        assert (frame.loc[tm, "target_week"] <= f.start).all()
print("leakage check passed: no training target after its fold's refit date")
test_origins = {o for f in folds for o in f.test_origins}
scorable = frame[frame.origin.isin(test_origins) & frame.y_true.notna()]
scorable.groupby(["horizon", "group"]).size().unstack().rename_axis(None, axis=1)
'''),
    ("md", "## 5. Baselines\n- **naive**: last observed weekly price (the anchor)\n- **seasonal naive**: the price 52 weeks "
           "before the target week\n- **MA4**: mean of the last 4 weeks\n\nMASE uses the naive forecast as the scale, so "
           "naive = 1.00 by definition; the promotion gate needs MASE < 1 at h = 1, 2 and 4."),
    ("code", '''
from pipelines.forecasting.baselines import baseline_predictions
from pipelines.forecasting.evaluate import metrics_table, pairs_table

base = baseline_predictions(frame, wide)
X.store_predictions(frame, {c: base[c] for c in base.columns}, OUTDIR / "predictions.parquet")
pairs = pairs_table(frame, folds, {c: base[c] for c in base.columns})
metrics = metrics_table(pairs, ["seasonal_naive", "ma4"])
metrics.to_csv(OUTDIR / "metrics_baselines.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("code", '''
metrics[metrics.group == "all"].pivot_table(index="horizon", columns="model", values=["mae", "smape"]).round(2)
'''),
    ("md", "## 6. Run summary and upload"),
    ("code", finish("01_dataset_and_baselines", '''{
    "series_in_scope": int(wide.shape[1]), "series_passing_gate": int(snap.gate.passes.sum()),
    "weeks": [str(wide.index[0].date()), str(wide.index[-1].date())], "folds": len(folds),
    "scorable_pairs": {str(h): int((scorable.horizon == h).sum()) for h in C.EVALUATED_HORIZONS},
    "naive_mae_by_horizon": {str(int(r.horizon)): round(float(r.mae), 3) for r in metrics[(metrics.group == "all") & (metrics.model == "naive")].itertuples()},
}''')),
]

# ================================================================================================ 02
NB["02_arima_baseline"] = [
    ("md", header("02 — ARIMA (per series)", "02_arima_baseline",
                  "Classical statistical model per series: SARIMAX(1,1,1) on log price with 2 Fourier pairs for yearly "
                  "seasonality, refitted every 4 weeks, re-filtered (not refitted) for the origins in between",
                  "dataset snapshot", "`artifacts/ml/<snapshot>/02_arima_baseline/predictions.parquet`, `metrics.csv`, "
                  "`coverage.csv`", "about 5–15 minutes on Colab CPU (QUICK: < 1 minute)")),
    ("code", SETUP),
    ("code", common_start("02_arima_baseline", ', "statsmodels"')),
    ("md", "## 1. Walk-forward ARIMA"),
    ("code", '''
from pipelines.forecasting.models.arima import attach, walk_forward_arima

t0 = time.time()
cols = wide.columns[:3] if QUICK else wide.columns
arima_long = walk_forward_arima(wide[cols], folds)
print(f"{len(arima_long):,} predictions in {time.time() - t0:.0f} s")
frame = build_frame(wide, wweather=wweather)
pred = attach(frame, arima_long, "arima")
X.store_predictions(frame, {"arima": pred}, OUTDIR / "predictions.parquet")
cov = arima_long.groupby("series").origin.nunique().reindex(wide.columns).fillna(0).astype(int).rename("origins_predicted")
cov.to_csv(OUTDIR / "coverage.csv"); cov.to_frame().T
'''),
    ("md", "## 2. Scores against the naive baseline (same pairs)"),
    ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, "arima": pred})
metrics = metrics_table(pairs, ["arima"])
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("md", "## 3. Run summary and upload"),
    ("code", finish("02_arima_baseline", '''{
    "model": "arima", "order": [1, 1, 1], "fourier_k": 2, "series_with_predictions": int((cov > 0).sum()),
    "mase_all_by_horizon": X.gate_metrics(metrics, "arima", C.EVALUATED_HORIZONS),
    "seconds": round(time.time() - t0),
}''')),
]

# ================================================================================================ 03
NB["03_xgboost_global"] = [
    ("md", header("03 — Global XGBoost (direct, one model per horizon)", "03_xgboost_global",
                  "One XGBoost model per horizon over all series, predicting log(price[t+h] / anchor). Three variants: "
                  "`xgb` (price features, 2019+), `xgb_weather` (+ weather anomalies vs a climatology fitted before "
                  "2023 — ADR-0013), `xgb_from2008` (+ the 2008–2018 Wednesday sample: ADR-0012 §4 ablation)",
                  "dataset snapshot", "`artifacts/ml/<snapshot>/03_xgboost_global/predictions.parquet`, `metrics.csv`, "
                  "`feature_importance.csv`", "about 10–25 minutes on Colab CPU (QUICK: ~1 minute)")),
    ("code", SETUP),
    ("code", common_start("03_xgboost_global", ', "xgboost"')),
    ("md", "## 1. Walk-forward for the three variants"),
    ("code", '''
from pipelines.forecasting.evaluate import walk_forward_predict
from pipelines.forecasting.features import feature_columns
from pipelines.forecasting.models.xgb import XGBDirect

frame = build_frame(wide, wweather=wweather)
params = {"n_estimators": 40} if QUICK else {}
preds, seconds = {}, {}
for name, v in X.XGB_VARIANTS.items():
    if v["weather"] and wweather is None:
        print("skip", name, "(snapshot has no weather)"); continue
    t0 = time.time()
    preds[name] = walk_forward_predict(frame, folds, lambda h: XGBDirect(h, **params), feature_columns(v["weather"]),
                                       train_from=v["train_from"])
    seconds[name] = round(time.time() - t0)
    print(f"{name}: {int(preds[name].notna().sum()):,} predictions in {seconds[name]} s")
X.store_predictions(frame, preds, OUTDIR / "predictions.parquet");
'''),
    ("md", "## 2. Scores (all variants and the naive baseline on identical pairs)"),
    ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds})
metrics = metrics_table(pairs, list(preds))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("md", "## 3. What the model uses (gain importance, h = 1 model fitted on all data before the last fold)\n"
           "Importance shows what the model relies on, not cause and effect."),
    ("code", '''
from pipelines.forecasting.splits import train_mask

best_var = "xgb_weather" if "xgb_weather" in preds else "xgb"
feats = feature_columns(X.XGB_VARIANTS[best_var]["weather"])
rows = frame[(frame.horizon == 1) & train_mask(frame.origin, 1, folds[-1]) & frame.target.notna()]
imp = XGBDirect(1, **params).fit(rows[feats], rows.target.to_numpy()).importance()
imp.rename("importance").to_csv(OUTDIR / "feature_importance.csv")
imp.head(15).iloc[::-1].plot.barh(figsize=(6, 4), title=f"{best_var}, h=1: top features"); plt.tight_layout(); plt.show()
'''),
    ("md", "## 4. Run summary and upload"),
    ("code", finish("03_xgboost_global", '''{
    "variants": list(preds), "seconds": seconds,
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in preds},
    "top_features_h1": imp.head(10).round(4).to_dict(),
}''')),
]

# ================================================================================================ 04
NB["04_gru_lstm_global"] = [
    ("md", header("04 — Global GRU and LSTM", "04_gru_lstm_global",
                  "Small recurrent networks over all series: input = the last 52 weeks of log(price / anchor) with an "
                  "observed-mask channel (gaps are never filled with invented prices), plus commodity and city one-hot; "
                  "output = log ratio at every horizon. Early stopping on the last 10 % of training origins",
                  "dataset snapshot", "`artifacts/ml/<snapshot>/04_gru_lstm_global/predictions.parquet`, `metrics.csv`, "
                  "`training_log.csv`",
                  "GPU runtime recommended (*Runtime → Change runtime type → T4 GPU*): about 10–20 minutes; CPU: much "
                  "longer (refits every 3rd fold there)")),
    ("code", SETUP),
    ("code", common_start("04_gru_lstm_global", ', "torch"')),
    ("md", "## 1. Walk-forward GRU and LSTM\nSeeded; GPU kernels are not bit-for-bit deterministic, so a re-run can "
           "differ slightly in the last digits."),
    ("code", '''
import torch
from pipelines.forecasting.models.rnn import walk_forward_rnn

device = "cuda" if torch.cuda.is_available() else "cpu"
refit_every = 1 if device == "cuda" else 3
epochs = 3 if QUICK else 60
print("device:", device, "| refit every", refit_every, "fold(s) | max epochs", epochs)
frame = build_frame(wide, wweather=wweather)
from pipelines.forecasting.models.arima import attach
preds, logs, seconds = {}, [], {}
for kind in ("gru", "lstm"):
    t0 = time.time()
    long, log = walk_forward_rnn(wide, folds, kind=kind, epochs=epochs, refit_every=refit_every, device=device)
    preds[kind] = attach(frame, long, kind)
    logs += [{"model": kind, **r} for r in log]
    seconds[kind] = round(time.time() - t0)
    print(f"{kind}: {len(long):,} predictions, {len(log)} fits in {seconds[kind]} s")
pd.DataFrame(logs).to_csv(OUTDIR / "training_log.csv", index=False)
X.store_predictions(frame, preds, OUTDIR / "predictions.parquet");
pd.DataFrame(logs).tail()
'''),
    ("md", "## 2. Scores against the naive baseline (same pairs)"),
    ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds})
metrics = metrics_table(pairs, list(preds))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("md", "## 3. Run summary and upload"),
    ("code", finish("04_gru_lstm_global", '''{
    "device": device, "refit_every": refit_every, "max_epochs": epochs, "seconds": seconds,
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in preds},
}''')),
]

# ================================================================================================ 04b / 04c
FOUNDATION_SETUP = f'''
# pretrained foundation-model libraries (Colab only; locally: uv sync --group dl)
if "google.colab" in sys.modules:
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", {FOUNDATION_PIP}], check=True)
'''

FOUNDATION_RUN = '''
import gc
import torch
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.models.arima import attach

device = "cuda" if F.cuda_ok(LIBRARY) else "cpu"
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0), "| compute capability", torch.cuda.get_device_capability(0),
          "| used" if device == "cuda" else "| NOT used by this model (needs >= 8.0): running on CPU")
names = F.models_of(LIBRARY)
if QUICK:
    names = names[:1]
print("device:", device, "| models:", names, "| context:", F.CONTEXT_WEEKS, "weeks")
frame = build_frame(wide, wweather=wweather)
preds, quantiles, revisions, seconds = {}, [], {}, {}
for name in names:
    t0 = time.time()
    revisions[name] = F.resolve_revision(F.ALL_MODELS[name]["repo"])
    predictor = F.load_predictor(name, revisions[name], device=device)
    load_s = time.time() - t0
    long = F.walk_forward_foundation(wide, folds, predictor)
    preds[name] = attach(frame, long.rename(columns={"q50": name}), name)
    quantiles.append(long.assign(model=name))
    seconds[name] = round(time.time() - t0)
    print(f"{name}: {int(preds[name].notna().sum()):,} forecasts in {seconds[name]} s (load {load_s:.0f} s), "
          f"revision {(revisions[name] or 'unknown')[:10]}")
    del predictor; gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
X.store_predictions(frame, preds, OUTDIR / PREDICTIONS_FILE)
qtab = pd.concat(quantiles, ignore_index=True)
qtab.to_parquet(OUTDIR / "quantiles.parquet", index=False);
'''


INDEPENDENCE_CHECK = '''
# Each series must be forecast on its own: a model that mixes the series of one batch could read later weeks of
# other series (the Chronos-3 look-ahead of 2026-12-10). Forecast 3 contexts alone and together - must be identical.
probe = [c for c in (F.context_at(wide[s], folds[-1].test_origins[-1]) for s in wide.columns[:8]) if c is not None][:3]
check = F.load_predictor(names[0], revisions[names[0]], device=device)
together = check([c for c, _ in probe], 8)
alone = np.stack([check([c], 8)[0] for c, _ in probe])
diff = float(np.nanmax(np.abs(together - alone)))
print(f"largest difference alone vs together: {diff:.2e}")
assert diff < 1e-2 * float(np.nanmax(np.abs(alone))), "series influence each other - results would leak"
del check; _ = gc.collect()
'''

BENCHMARK_COMPARE = '''
# Same pairs as the production candidate (Chronos-3 small from notebook 04b, if it ran for this snapshot)
ref = settings.artifacts_dir / "ml" / snap.id / colab.results_tag("04b_chronos_zero_shot", QUICK) / "predictions.parquet"
if not ref.exists():
    try:
        colab.download_results(snap.id, colab.results_tag("04b_chronos_zero_shot", QUICK))
    except Exception as e:
        print("04b not run for this snapshot:", type(e).__name__)
if ref.exists():
    other = X.align(frame, pd.read_parquet(ref))
    both = {"naive": frame.anchor, **{k: v for k, v in other.items() if k == "chronos3_small"}, **preds}
    cmp_pairs = pairs_table(frame, folds, both)
    cmp = metrics_table(cmp_pairs, [m for m in both if m != "naive"])
    cmp.to_csv(OUTDIR / "comparison_with_chronos3_small.csv", index=False)
    display(cmp.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3))
'''


def foundation_notebook(notebook: str, title: str, library: str, about: str, runtime: str,
                        benchmark: bool = False) -> list:
    out_file = "benchmark_predictions.parquet" if benchmark else "predictions.parquet"
    licence = ("pretrained weights from Hugging Face under a **non-commercial, non-production** licence: scored for "
               "comparison only, saved as `benchmark_predictions.parquet` so notebook 05 never sees them, and blocked "
               "by `registry.promote` (ADR-0014)" if benchmark else
               "pretrained weights from Hugging Face (Apache-2.0; the exact revision is recorded in the run summary)")
    cells = [
        ("md", header(title, notebook,
                      about + " **Zero-shot**: the model is NOT trained on our data. For every walk-forward origin "
                      "it reads the series' own weekly prices up to that week (weeks without a price stay missing) "
                      "and forecasts the next weeks — same origins, horizons and pairs as every other model",
                      "dataset snapshot; " + licence,
                      f"`artifacts/ml/<snapshot>/{notebook}/{out_file}` (median forecast), "
                      "`quantiles.parquet` (10 % / 50 % / 90 %), `metrics.csv`, `interval_coverage.csv`",
                      runtime)),
        ("code", SETUP),
        ("code", FOUNDATION_SETUP),
        ("code", common_start(notebook, ', "torch", "transformers", "chronos-forecasting", "timesfm"')),
        ("md", "## 1. Zero-shot walk-forward\nOne batch per fold: every series with an observed price in the 5 weeks "
               "up to the origin. The context ends at the last observation and never contains a later week."),
        ("code", f'LIBRARY = "{library}"\nPREDICTIONS_FILE = "{out_file}"\n' + FOUNDATION_RUN),
        ("md", "### Check: every series is forecast on its own"),
        ("code", INDEPENDENCE_CHECK),
        ("md", "## 2. Scores against the naive baseline (same pairs)"),
        ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds})
metrics = metrics_table(pairs, list(preds))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
        ("md", "## 3. Do the 80 % ranges hold?\nShare of actual prices inside [q10, q90] per horizon; a well-calibrated "
               "model is close to 0.80. (Ranges are evaluated only; the app does not show them yet.)"),
        ("code", '''
scored = pairs[["series", "origin", "horizon", "y_true"]].merge(qtab, on=["series", "origin", "horizon"])
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
'''),
        ("md", "## 4. Run summary and upload"),
        ("code", finish(notebook, '''{
    "device": device, "models": {n: F.ALL_MODELS[n] for n in preds}, "revisions": revisions, "seconds": seconds,
    "context_weeks": F.CONTEXT_WEEKS, "independence_check_max_diff": diff,
    "predictions_file": PREDICTIONS_FILE, "benchmark_only": [n for n in preds if n in F.BENCHMARK_ONLY],
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in preds},
    "interval_coverage_80": {m: {str(h): float(v) for h, v in row.items()} for m, row in coverage.iterrows()},
}''')),
    ]
    if benchmark:
        cells[-2:-2] = [("md", "## 3b. Against Chronos-3 small (the model in production), same pairs"),
                        ("code", BENCHMARK_COMPARE)]
    return cells


NB["04b_chronos_zero_shot"] = foundation_notebook(
    "04b_chronos_zero_shot", "04b — Chronos (pretrained, zero-shot)", "chronos",
    "Amazon's pretrained forecasting models: Chronos-3 mini (46 M parameters), Chronos-3 small (156 M) and "
    "Chronos-2 (120 M).",
    "GPU recommended (T4): about 5–15 minutes incl. ~1 GB download; CPU: much longer")
NB["04c_timesfm_zero_shot"] = foundation_notebook(
    "04c_timesfm_zero_shot", "04c — TimesFM (pretrained, zero-shot)", "timesfm",
    "Google's pretrained TimesFM 2.5 (200 M parameters). TimesFM 3.0 is not a candidate: its weights are licensed "
    "for non-commercial, non-production use only (benchmark: notebook 04e).",
    "GPU recommended (T4): about 5–10 minutes incl. ~0.9 GB download; CPU: much longer")
NB["04e_timesfm3_benchmark"] = foundation_notebook(
    "04e_timesfm3_benchmark", "04e — TimesFM 3.0 (pretrained, zero-shot) — benchmark only", "timesfm3",
    "Google's TimesFM 3.0 (20-layer transformer, model width 1,280). **Benchmark only**: its weights are licensed for "
    "non-commercial, non-production use, so it can never serve the app; this notebook shows how it compares with "
    "the model in production on the same pairs.",
    "GPU required in practice (T4): about 15–30 minutes incl. ~2 GB download", benchmark=True)
NB["04f_tirex2_zero_shot"] = foundation_notebook(
    "04f_tirex2_zero_shot", "04f — TiRex-2 (pretrained, zero-shot)", "tirex2",
    "NX-AI's TiRex-2 (xLSTM-based, 38 M active parameters in univariate mode, Apache-2.0). Its CUDA kernels need a "
    "GPU with compute capability 8.0+ (A100, L4); on a T4 it runs on the CPU automatically. Contexts are not padded "
    "to 2,048 steps (`TIREX_PAD_CONTEXT = False`, the same in serving).",
    "T4 runtime: runs on CPU, about 40–60 minutes; L4 / A100 runtime: a few minutes. Download ~0.2 GB")

# ================================================================================================ 04d
NB["04d_chronos2_lora"] = [
    ("md", header("04d — Chronos-2 fine-tuned with LoRA", "04d_chronos2_lora",
                  "Adapt Amazon's pretrained Chronos-2 (120 M parameters) to our weekly AMIS prices with **LoRA** "
                  "(low-rank adapters: the pretrained weights stay frozen, ~1 % new parameters are trained). Two "
                  "variants: `chronos2_lora` (prices only) and `chronos2_lora_wx` (+ past weekly temperature and "
                  "rainfall of the city as covariates). **Leak-free**: ONE fine-tune on the prices up to the first "
                  "walk-forward origin (2023-01-04); every scored forecast is after it. Same origins, horizons and "
                  "pairs as every other model; zero-shot Chronos-2 is scored next to it as the reference",
                  "dataset snapshot; pretrained `amazon/chronos-2` weights from Hugging Face (Apache-2.0, pinned "
                  "revision recorded)",
                  "`artifacts/ml/<snapshot>/04d_chronos2_lora/`: `predictions.parquet` (median, both LoRA variants), "
                  "`quantiles.parquet`, `metrics.csv`, `interval_coverage.csv`, `training_loss.csv`, "
                  "`lora_adapters/` (evaluation adapters, a few MB each — not the served model)",
                  "**T4 GPU required**: about 15–30 minutes (2 fine-tunes of 1000 steps + walk-forward); "
                  "QUICK: a few minutes. CPU: not practical")),
    ("code", SETUP),
    ("code", FOUNDATION_SETUP),
    ("code", common_start("04d_chronos2_lora", ', "torch", "transformers", "chronos-forecasting", "peft"')),
    ("md", "## 1. Training data: only weeks up to the first test origin\nEvery series' weekly prices up to and "
           "including the cutoff (gaps stay missing). Nothing after the cutoff is given to the fine-tune."),
    ("code", '''
import gc
import torch
from pipelines.forecasting.models import finetune as FT
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.models.arima import attach

FT.require_peft()                       # without peft the library would silently do FULL fine-tuning
device = "cuda" if torch.cuda.is_available() else "cpu"
if device == "cpu" and not QUICK:
    print("WARNING: no GPU - Runtime -> Change runtime type -> T4 GPU (CPU would take many hours)")
CUTOFF = walk_forward(wide.index)[0].start          # = first walk-forward origin (C.FIRST_ORIGIN)
assert CUTOFF <= min(o for f in folds for o in f.test_origins)
revision = F.resolve_revision(F.MODELS[FT.BASE]["repo"])
inputs, used = FT.training_inputs(wide, CUTOFF)
print("device:", device, "| base:", F.MODELS[FT.BASE]["repo"], "revision", (revision or "unknown")[:10])
print(f"cutoff {CUTOFF.date()} | {len(used)} series | {sum(int(np.isfinite(i['target']).sum()) for i in inputs):,} observed weeks")
print("LoRA:", FT.LORA); print("training:", FT.QUICK_TRAINING if QUICK else FT.TRAINING)
'''),
    ("md", "## 2. Fine-tune (LoRA) and walk-forward\nOne fine-tune per variant, then one forecast call per test "
           "origin (context = the series' own prices up to the origin; weather only for past weeks). "
           "Zero-shot Chronos-2 runs on the same origins as the reference."),
    ("code", '''
frame = build_frame(wide, wweather=wweather)
preds, quantiles, losses, info = {}, [], [], {}
variants = ["chronos2_lora", "chronos2_lora_wx"]          # 04d's own variants (v2 lives in notebook 04g)
for name in variants:
    weather = FT.VARIANTS[name]["weather"]
    if weather and wweather is None:
        print(name, ": skipped, the snapshot has no weather"); continue
    t0 = time.time()
    res = FT.finetune(name, wide, CUTOFF, wweather, revision=revision, device=device, quick=QUICK,
                      work_dir=OUTDIR / "_trainer")
    FT.save(res, OUTDIR / "lora_adapters" / name, name, revision)
    predict = FT.make_predict(res.pipeline)
    long = FT.walk_forward_finetuned(predict, wide, folds, weather, wweather)
    preds[name] = attach(frame, long.rename(columns={"q50": name}), name)
    quantiles.append(long.assign(model=name))
    losses += [{"model": name, **l} for l in res.losses]
    info[name] = {"fine_tune_seconds": res.seconds, "total_seconds": round(time.time() - t0),
                  "trainable_parameters": res.trainable_parameters, "total_parameters": res.total_parameters,
                  "series_trained": len(res.series)}
    print(f"{name}: {info[name]} | {int(preds[name].notna().sum()):,} forecasts")
    del res, predict; gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
import shutil; shutil.rmtree(OUTDIR / "_trainer", ignore_errors=True)

# reference: the same base checkpoint zero-shot (scored here only; notebook 04b stores it for notebook 05)
zs = F.load_predictor(FT.BASE, revision, device=device)
ref_long = F.walk_forward_foundation(wide, folds, zs)
reference = {"chronos2_zero_shot": attach(frame, ref_long.rename(columns={"q50": "z"}), "z")}
quantiles.append(ref_long.assign(model="chronos2_zero_shot"))
del zs; gc.collect()

X.store_predictions(frame, preds, OUTDIR / "predictions.parquet")      # LoRA variants only (candidates for 05)
qtab = pd.concat(quantiles, ignore_index=True)
qtab.to_parquet(OUTDIR / "quantiles.parquet", index=False)
loss_tab = pd.DataFrame(losses); loss_tab.to_csv(OUTDIR / "training_loss.csv", index=False)
if len(loss_tab):
    ax = loss_tab.pivot_table(index="step", columns="model", values="loss").plot(figsize=(7, 3), title="LoRA training loss")
    plt.tight_layout(); plt.show()
'''),
    ("md", "## 3. Scores against the naive baseline and zero-shot Chronos-2 (same pairs)\nMASE < 1 = better than "
           "naive. If the LoRA rows are not below the zero-shot row, fine-tuning did not help on our data."),
    ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds, **reference})
metrics = metrics_table(pairs, list(preds) + list(reference))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("md", "## 4. Do the 80 % ranges hold?\nShare of actual prices inside [q10, q90]; well calibrated = close to 0.80."),
    ("code", '''
scored = pairs[["series", "origin", "horizon", "y_true"]].merge(qtab, on=["series", "origin", "horizon"])
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
'''),
    ("md", "## 5. Run summary and upload"),
    ("code", finish("04d_chronos2_lora", '''{
    "device": device, "base": F.MODELS[FT.BASE], "revision": revision, "cutoff": str(CUTOFF.date()),
    "lora": FT.LORA, "training": FT.QUICK_TRAINING if QUICK else FT.TRAINING, "variants": info,
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in list(preds) + list(reference)},
    "interval_coverage_80": {m: {str(h): float(v) for h, v in row.items()} for m, row in coverage.iterrows()},
}''')),
]

# ================================================================================================ 04g
NB["04g_chronos2_lora_v2"] = [
    ("md", header("04g — Chronos-2 fine-tuned with LoRA, version 2 (yearly adapters)", "04g_chronos2_lora_v2",
                  "A second, better-planned LoRA fine-tune of Chronos-2 (04d did not beat zero-shot). Changes, each "
                  "from a lesson of 04d: (1) trained on **every in-scope series** (122, not 20) and only on prices "
                  "**from 2015** (daily AMIS era); (2) **one adapter per year**: the folds of 2023 are scored with an "
                  "adapter trained up to the first week of 2023, the folds of 2024 with one trained up to 2024, and so "
                  "on - still leak-free, but each year's forecasts come from a model that has seen the latest price "
                  "levels; (3) the loss targets the **served horizons** (8 steps = up to 4 weeks ahead + an anchor up to "
                  "4 weeks old); (4) the last 8 weeks before each cutoff are held out and the **best checkpoint on "
                  "them** is kept (04d over-fitted). Scored on the same pairs as Chronos-3 small (production) and "
                  "zero-shot Chronos-2 from notebook 04b; an average of v2 and Chronos-3 small is shown as a "
                  "diagnostic only (not a candidate)",
                  "dataset snapshot; pretrained `amazon/chronos-2` (Apache-2.0, pinned revision); notebook 04b's "
                  "predictions for the same snapshot (downloaded from the bucket) for the comparison",
                  "`artifacts/ml/<snapshot>/04g_chronos2_lora_v2/`: `predictions.parquet` (median, the candidate for "
                  "05), `quantiles.parquet`, `metrics.csv`, `interval_coverage.csv`, `training_loss.csv`, "
                  "`lora_adapters/<year>/` (evaluation adapters, not the served model)",
                  "**T4 GPU required**: about 2 hours (4 yearly fine-tunes of 800 steps + walk-forward); A100: "
                  "under 1 hour; QUICK: a few minutes. CPU: not practical")),
    ("code", SETUP),
    ("code", FOUNDATION_SETUP),
    ("code", common_start("04g_chronos2_lora_v2", ', "torch", "transformers", "chronos-forecasting", "peft"')),
    ("md", "## 1. Plan: one adapter per year\nEach adapter sees prices from 2015 up to its cutoff only (the last 8 "
           "weeks of that are its validation block) and scores only the folds that start on or after its cutoff."),
    ("code", """
import gc
import torch
from pipelines.forecasting.models import finetune as FT
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.models.arima import attach

NAME = "chronos2_lora_v2"
FT.require_peft()                       # without peft the library would silently do FULL fine-tuning
device = "cuda" if torch.cuda.is_available() else "cpu"
if device == "cpu" and not QUICK:
    print("WARNING: no GPU - Runtime -> Change runtime type -> T4 GPU (CPU would take many hours)")
revision = F.resolve_revision(F.MODELS[FT.BASE]["repo"])
CUTS = FT.yearly_cutoffs(folds)
spec = FT.VARIANTS[NAME]
plan = pd.DataFrame([{"adapter": c.year, "trained_on_prices": f"{spec['train_from']} -> {(c - pd.Timedelta(weeks=spec['validation_weeks'])).date()}",
                      "validation_weeks_up_to": str(c.date()), "folds_scored": len(FT.folds_of(folds, CUTS, k))}
                     for k, c in enumerate(CUTS)])
print("device:", device, "| base:", F.MODELS[FT.BASE]["repo"], "revision", (revision or "unknown")[:10])
print("LoRA:", FT.LORA, "| training:", FT.training_settings(NAME, QUICK), "| prediction length:", FT.prediction_length(NAME))
plan
"""),
    ("md", "## 2. Fine-tune each year's adapter and forecast its folds"),
    ("code", """
frame = build_frame(wide, wweather=wweather)
parts, losses, info = [], [], {}
for k, cut in enumerate(CUTS):
    mine = FT.folds_of(folds, CUTS, k)
    t0 = time.time()
    res = FT.finetune(NAME, wide, cut, None, revision=revision, device=device, quick=QUICK, work_dir=OUTDIR / "_trainer")
    FT.save(res, OUTDIR / "lora_adapters" / str(cut.year), NAME, revision)
    predict = FT.make_predict(res.pipeline)
    long = FT.walk_forward_finetuned(predict, wide, mine, False, None)
    parts.append(long)
    losses += [{"adapter": cut.year, **l} for l in res.losses]
    info[str(cut.year)] = {"cutoff": str(cut.date()), "series_trained": len(res.series), "validation": res.validation,
                           "fine_tune_seconds": res.seconds, "total_seconds": round(time.time() - t0),
                           "folds": len(mine), "forecasts": len(long)}
    print(f"adapter {cut.year}: {info[str(cut.year)]}")
    del res, predict; gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
import shutil; shutil.rmtree(OUTDIR / "_trainer", ignore_errors=True)

long = pd.concat(parts, ignore_index=True)
preds = {NAME: attach(frame, long.rename(columns={"q50": NAME}), NAME)}
X.store_predictions(frame, preds, OUTDIR / "predictions.parquet")        # the candidate for notebook 05
qtab = long.assign(model=NAME)
loss_tab = pd.DataFrame(losses); loss_tab.to_csv(OUTDIR / "training_loss.csv", index=False)
if "eval_loss" in loss_tab:
    fig, ax = plt.subplots(1, 2, figsize=(10, 3))
    loss_tab.dropna(subset=["loss"]).pivot_table(index="step", columns="adapter", values="loss").plot(ax=ax[0], title="training loss")
    loss_tab.dropna(subset=["eval_loss"]).pivot_table(index="step", columns="adapter", values="eval_loss").plot(ax=ax[1], title="validation loss (best step is kept)")
    plt.tight_layout(); plt.show()
"""),
    ("md", "## 3. Same pairs as Chronos-3 small (production) and zero-shot Chronos-2\nMASE < 1 = better than "
           "naive. v2 is worth promoting only if it is below **chronos3_small**; notebook 05 decides."),
    ("code", """
from pipelines.forecasting.evaluate import metrics_table, pairs_table

ref = {}
tag04b = colab.results_tag("04b_chronos_zero_shot", QUICK)
p04b = settings.artifacts_dir / "ml" / snap.id / tag04b / "predictions.parquet"
if not p04b.exists():
    try:
        colab.download_results(snap.id, tag04b)
    except Exception as e:
        print("04b not run for this snapshot:", type(e).__name__)
if p04b.exists():
    got = X.align(frame, pd.read_parquet(p04b))
    ref = {k: v for k, v in got.items() if k in ("chronos3_small", "chronos2")}
diagnostic = {}
if "chronos3_small" in ref:      # average of the two medians: a diagnostic only, never a candidate
    diagnostic["avg_v2_chronos3_small"] = (preds[NAME] + ref["chronos3_small"]) / 2
pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds, **ref, **diagnostic})
metrics = metrics_table(pairs, list(preds) + list(ref) + list(diagnostic))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
"""),
    ("md", "## 4. Do the 80 % ranges hold?\nShare of actual prices inside [q10, q90]; well calibrated = close to 0.80 "
           "(04d's adapters held only 0.72-0.78)."),
    ("code", """
scored = pairs[["series", "origin", "horizon", "y_true"]].merge(qtab, on=["series", "origin", "horizon"])
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
"""),
    ("md", "## 5. Run summary and upload"),
    ("code", finish("04g_chronos2_lora_v2", """{
    "device": device, "base": F.MODELS[FT.BASE], "revision": revision, "variant": FT.VARIANTS[NAME],
    "lora": FT.LORA, "training": FT.training_settings(NAME, QUICK), "adapters": info,
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in list(preds) + list(ref) + list(diagnostic)},
    "interval_coverage_80": {m: {str(h): float(v) for h, v in row.items()} for m, row in coverage.iterrows()},
}""")),
]

# ================================================================================================ 04h
NB["04h_chronos3_correction"] = [
    ("md", header("04h — Chronos-3 small + a trained correction model", "04h_chronos3_correction",
                  "Chronos-3 cannot be fine-tuned (the library and the model card say so, checked 2026-12-13), so a "
                  "small model is **trained on our prices to correct it**: one global XGBoost per horizon learns how "
                  "far Chronos-3 small's median usually is from the real weekly price, from what is known at the "
                  "origin (recent prices, momentum, volatility, the season of the target week, commodity, city) plus "
                  "what Chronos said (its forecast move and its uncertainty). Corrected forecast = Chronos x the "
                  "learnt factor. **Leak-free**: the correction for each fold is trained only on weeks that ended "
                  "before that fold starts. This notebook only measures; it is not yet a candidate for notebook 05 "
                  "(serving it needs code that is written only if it wins)",
                  "dataset snapshot; notebook 04b's Chronos-3 small forecasts and quantiles for the same snapshot "
                  "(downloaded from the bucket)",
                  "`artifacts/ml/<snapshot>/04h_chronos3_correction/`: `evaluation_predictions.parquet`, `metrics.csv`, "
                  "`metrics_by_year.csv`, `interval_coverage.csv`, `fit_log.csv`, `feature_importance.csv`",
                  "**CPU is enough** (no GPU needed): about 10–20 minutes (52 folds x 5 horizons of small XGBoost fits)")),
    ("code", SETUP),
    ("code", common_start("04h_chronos3_correction", ', "xgboost"')),
    ("md", "## 1. Chronos-3 small's walk-forward forecasts (from notebook 04b)"),
    ("code", """
from pipelines.forecasting.models import correction as K

tag04b = colab.results_tag("04b_chronos_zero_shot", QUICK)
d04b = settings.artifacts_dir / "ml" / snap.id / tag04b
if not (d04b / "quantiles.parquet").exists():
    colab.download_results(snap.id, tag04b)
q = pd.read_parquet(d04b / "quantiles.parquet")
q = q[q.model == K.BASE_MODEL].drop(columns=["model"])
frame = build_frame(wide, wweather=wweather)
cf = K.correction_frame(frame, q)
print(f"{K.BASE_MODEL}: {int(cf.q50.notna().sum()):,} forecasts on {cf.loc[cf.q50.notna(), 'origin'].nunique()} origins "
      f"({cf.loc[cf.q50.notna(), 'origin'].min().date()} -> {cf.loc[cf.q50.notna(), 'origin'].max().date()})")
print("correction features:", K.FEATURES)
"""),
    ("md", "## 2. Train the correction fold by fold (walk-forward)\nAt every fold: one XGBoost per horizon on all "
           "earlier pairs whose target week has already happened. The first months have too little history "
           f"(< {2000} pairs per horizon) and keep Chronos unchanged."),
    ("code", """
t0 = time.time()
corrected, fit_log = K.walk_forward_correction(cf, folds)
fit_log = pd.DataFrame(fit_log); fit_log.to_csv(OUTDIR / "fit_log.csv", index=False)
seconds = round(time.time() - t0)
print(f"{len(fit_log)} fits in {seconds} s; corrected folds per horizon:",
      fit_log[fit_log.corrected].groupby("horizon").fold.count().to_dict())
preds = {K.NAME: corrected.q50, K.BASE_MODEL: cf.q50}
X.store_predictions(frame, {K.NAME: corrected.q50}, OUTDIR / "evaluation_predictions.parquet")   # not read by 05
fit_log[fit_log.corrected].pivot_table(index="fold", columns="horizon", values="median_factor").round(3).tail(8)
"""),
    ("md", "## 3. Same pairs: corrected vs Chronos-3 small (production) vs naive\nMASE < 1 = better than naive. The "
           "correction is worth serving only if its row is below chronos3_small at 1, 2 and 4 weeks."),
    ("code", """
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds})
pairs = pairs[pairs[K.BASE_MODEL].notna()]
metrics = metrics_table(pairs, list(preds))
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
"""),
    ("md", "### Is the gain the same every year? (a correction that only helps in one year is luck)"),
    ("code", """
from pipelines.forecasting.metrics import summarise

by_year = summarise(pairs[pairs.horizon.isin(C.SERVED_HORIZONS)].assign(year=pairs.origin.dt.year), list(preds), by=("year", "horizon"))
by_year.to_csv(OUTDIR / "metrics_by_year.csv", index=False)
by_year.pivot_table(index=["year", "horizon"], columns="model", values="mase").round(3)
"""),
    ("md", "## 4. Do the 80 % ranges hold? (target 0.80)"),
    ("code", """
qtab = pd.concat([cf.loc[pairs.index, ["series", "origin", "horizon", "q10", "q90"]].assign(model=K.BASE_MODEL),
                  pd.concat([cf.loc[pairs.index, ["series", "origin", "horizon"]], corrected.loc[pairs.index, ["q10", "q90"]]], axis=1).assign(model=K.NAME)])
scored = pairs[["series", "origin", "horizon", "y_true"]].merge(qtab, on=["series", "origin", "horizon"])
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
"""),
    ("md", "## 5. What does the correction look at? (feature importance, fitted on all pairs, 1 week ahead)"),
    ("code", """
final = K.fit_final(cf, [1])
imp = final[1].importance().rename("importance").to_frame()
imp.to_csv(OUTDIR / "feature_importance.csv")
imp.head(12).round(3)
"""),
    ("md", "## 6. Verdict and run summary"),
    ("code", """
m = metrics[metrics.group == "all"].pivot_table(index="horizon", columns="model", values="mase")
served = [h for h in C.SERVED_HORIZONS if h in m.index]
better = {int(h): bool(m.loc[h, K.NAME] < m.loc[h, K.BASE_MODEL]) for h in served}
gain = {int(h): round(float(1 - m.loc[h, K.NAME] / m.loc[h, K.BASE_MODEL]) * 100, 2) for h in served}
print("corrected better than Chronos-3 small at", better, "| error change % (positive = better):", gain)
print("VERDICT:", "worth building into serving" if all(better.values()) and min(gain.values()) >= 1
      else "not worth it - keep Chronos-3 small alone")
"""),
    ("code", finish("04h_chronos3_correction", """{
    "base_model": K.BASE_MODEL, "features": K.FEATURES, "params": K.PARAMS, "min_train_pairs": K.MIN_TRAIN_PAIRS,
    "seconds": seconds, "better_than_base": better, "error_change_pct": gain,
    "mase_all_by_horizon": {mm: X.gate_metrics(metrics, mm, C.EVALUATED_HORIZONS) for mm in preds},
    "interval_coverage_80": {mm: {str(h): float(v) for h, v in row.items()} for mm, row in coverage.iterrows()},
}""")),
]

# ================================================================================================ 04i
NB["04i_chronos3_small_lora"] = [
    ("md", header("04i — Chronos-3 small fine-tuned with LoRA (experimental)", "04i_chronos3_small_lora",
                  "The library does not offer fine-tuning for Chronos-3 (`fit` raises an error; the model card says "
                  "'coming soon'), but the model computes its own training loss when given the future values. This "
                  "notebook trains **LoRA adapters** (rank 8 on the attention projections, ~1.3 M of 157 M "
                  "parameters) with that loss in our own training loop - **not an official recipe**, so it is only "
                  "measured here. Same plan as 04g: all in-scope series from 2015, **one adapter per year** (each "
                  "scores only the folds after its cutoff - leak-free), targets 8 weeks ahead, gaps stay missing, the "
                  "last 8 weeks before each cutoff are held out and the best step is kept (step 0 = the untouched "
                  "model, so training can only be kept if it helped on unseen weeks). Compared on the same pairs with "
                  "zero-shot Chronos-3 small (production, from notebook 04b)",
                  "dataset snapshot; pretrained `amazon/chronos-3-small` (Apache-2.0, pinned revision); notebook "
                  "04b's predictions for the same snapshot (downloaded from the bucket)",
                  "`artifacts/ml/<snapshot>/04i_chronos3_small_lora/`: `evaluation_predictions.parquet` (not read by "
                  "05 - serving code is written only if it wins), `quantiles.parquet`, `metrics.csv`, "
                  "`metrics_by_year.csv`, `interval_coverage.csv`, `training_log.csv`",
                  "**T4 GPU required**: about 30–60 minutes (4 yearly fine-tunes of 600 steps + walk-forward); "
                  "QUICK: a few minutes")),
    ("code", SETUP),
    ("code", FOUNDATION_SETUP),
    ("code", common_start("04i_chronos3_small_lora", ', "torch", "transformers", "chronos-forecasting", "peft"')),
    ("md", "## 1. Plan: one adapter per year"),
    ("code", """
import gc
import torch
from pipelines.forecasting.models import chronos3_ft as T
from pipelines.forecasting.models import finetune as FT
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.models.arima import attach

FT.require_peft()
device = "cuda" if torch.cuda.is_available() else "cpu"
if device == "cpu" and not QUICK:
    print("WARNING: no GPU - Runtime -> Change runtime type -> T4 GPU")
revision = F.resolve_revision(F.MODELS[T.BASE_MODEL]["repo"])
CUTS = FT.yearly_cutoffs(folds)
cfg = T.QUICK_TRAINING if QUICK else T.TRAINING
print("device:", device, "| base:", F.MODELS[T.BASE_MODEL]["repo"], "revision", (revision or "unknown")[:10])
print("LoRA:", T.LORA, "| training:", cfg, "| prediction length:", T.PREDICTION_LENGTH)
pd.DataFrame([{"adapter": c.year, "train_targets_until": str((c - pd.Timedelta(weeks=T.VALIDATION_WEEKS)).date()),
               "validation_until": str(c.date()), "folds_scored": len(FT.folds_of(folds, CUTS, k))}
              for k, c in enumerate(CUTS)])
"""),
    ("md", "## 2. Fine-tune each year's adapter and forecast its folds"),
    ("code", """
frame = build_frame(wide, wweather=wweather)
parts, logs, info = [], [], {}
for k, cut in enumerate(CUTS):
    mine = FT.folds_of(folds, CUTS, k)
    t0 = time.time()
    res = T.finetune(wide, cut, revision=revision, device=device, quick=QUICK)
    long = F.walk_forward_foundation(wide, mine, T.make_predictor(res.pipeline))
    parts.append(long)
    logs += [{"adapter": cut.year, **l} for l in res.log]
    info[str(cut.year)] = {"cutoff": str(cut.date()), "train_examples": res.train_examples,
                           "validation_examples": res.validation_examples, "best_step": res.best_step,
                           "trainable_parameters": res.trainable_parameters, "fine_tune_seconds": res.seconds,
                           "total_seconds": round(time.time() - t0), "folds": len(mine), "forecasts": len(long)}
    print(f"adapter {cut.year}: {info[str(cut.year)]}")
    del res; gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()

long = pd.concat(parts, ignore_index=True)
preds = {T.NAME: attach(frame, long.rename(columns={"q50": T.NAME}), T.NAME)}
X.store_predictions(frame, preds, OUTDIR / "evaluation_predictions.parquet")      # not read by notebook 05
long.assign(model=T.NAME).to_parquet(OUTDIR / "quantiles.parquet", index=False)
log_tab = pd.DataFrame(logs); log_tab.to_csv(OUTDIR / "training_log.csv", index=False)
if "eval_loss" in log_tab:
    ax = log_tab.dropna(subset=["eval_loss"]).pivot_table(index="step", columns="adapter", values="eval_loss").plot(
        figsize=(7, 3), marker="o", title="validation loss on held-out weeks (step 0 = untouched model)")
    plt.tight_layout(); plt.show()
"""),
    ("md", "## 3. Same pairs as zero-shot Chronos-3 small (production)\nWorth serving only if the fine-tuned row "
           "is below `chronos3_small` at 1, 2 and 4 weeks, in most years."),
    ("code", """
from pipelines.forecasting.evaluate import metrics_table, pairs_table
from pipelines.forecasting.metrics import summarise

tag04b = colab.results_tag("04b_chronos_zero_shot", QUICK)
d04b = settings.artifacts_dir / "ml" / snap.id / tag04b
if not (d04b / "predictions.parquet").exists():
    try:
        colab.download_results(snap.id, tag04b)
    except Exception as e:
        print("04b not run for this snapshot:", type(e).__name__)
ref = {}
if (d04b / "predictions.parquet").exists():
    ref = {k: v for k, v in X.align(frame, pd.read_parquet(d04b / "predictions.parquet")).items() if k == T.BASE_MODEL}
pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds, **ref})
if ref:
    pairs = pairs[pairs[T.BASE_MODEL].notna() & pairs[T.NAME].notna()]
models = list(preds) + list(ref)
metrics = metrics_table(pairs, models)
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
display(metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3))
by_year = summarise(pairs[pairs.horizon.isin(C.SERVED_HORIZONS)].assign(year=pairs.origin.dt.year), models, by=("year", "horizon"))
by_year.to_csv(OUTDIR / "metrics_by_year.csv", index=False)
by_year.pivot_table(index=["year", "horizon"], columns="model", values="mase").round(3)
"""),
    ("md", "## 4. Do the 80 % ranges hold? (target 0.80)"),
    ("code", """
qtab = long.assign(model=T.NAME)
scored = pairs[["series", "origin", "horizon", "y_true"]].merge(qtab, on=["series", "origin", "horizon"])
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
"""),
    ("md", "## 5. Verdict and run summary"),
    ("code", """
m = metrics[metrics.group == "all"].pivot_table(index="horizon", columns="model", values="mase")
verdict = None
if T.BASE_MODEL in m:
    served = [h for h in C.SERVED_HORIZONS if h in m.index]
    gain = {int(h): round(float(1 - m.loc[h, T.NAME] / m.loc[h, T.BASE_MODEL]) * 100, 2) for h in served}
    verdict = "worth building into serving" if min(gain.values()) >= 1 else "not worth it - keep zero-shot Chronos-3 small"
    print("error change vs zero-shot Chronos-3 small, % (positive = better):", gain)
    print("VERDICT:", verdict)
"""),
    ("code", finish("04i_chronos3_small_lora", """{
    "device": device, "base": F.MODELS[T.BASE_MODEL], "revision": revision, "lora": T.LORA, "training": cfg,
    "prediction_length": T.PREDICTION_LENGTH, "train_from": T.TRAIN_FROM, "adapters": info, "verdict": verdict,
    "mase_all_by_horizon": {mm: X.gate_metrics(metrics, mm, C.EVALUATED_HORIZONS) for mm in models},
    "interval_coverage_80": {mm: {str(h): float(v) for h, v in row.items()} for mm, row in coverage.iterrows()},
}""")),
]

# ================================================================================================ 04j
NB["04j_chronos3_small_ensemble"] = [
    ("md", header("04j — Ensemble: zero-shot + fine-tuned Chronos-3 small", "04j_chronos3_small_ensemble",
                  "Builds the candidate `chronos3_small_ens` for notebook 05 from the walk-forward forecasts already "
                  "made: zero-shot Chronos-3 small (notebook 04b) and its LoRA-tuned copy (notebook 04i), averaged "
                  "with a fixed weight (`chronos3_ft.ENSEMBLE_WEIGHT`, the share of the tuned model). The weight is "
                  "re-checked here on the **2023-2024 folds only** and the result shown on 2025-2026, so it is not "
                  "picked on the years it is judged on. The 10 % / 50 % / 90 % quantiles are averaged the same way. "
                  "Notebook 05 then compares it with every other candidate, applies the promotion gate and, if it "
                  "wins, fine-tunes the adapter on all data (needs a GPU there)",
                  "notebook 04b's and 04i's predictions and quantiles for the same snapshot (downloaded from the bucket)",
                  "`artifacts/ml/<snapshot>/04j_chronos3_small_ensemble/`: `predictions.parquet` (the candidate for 05), "
                  "`quantiles.parquet`, `weight_choice.csv`, `metrics.csv`, `interval_coverage.csv`",
                  "**CPU is enough**: about 2 minutes")),
    ("code", SETUP),
    ("code", common_start("04j_chronos3_small_ensemble")),
    ("md", "## 1. The two models' walk-forward forecasts"),
    ("code", """
from pipelines.forecasting.models import chronos3_ft as T
from pipelines.forecasting.evaluate import metrics_table, pairs_table

def fetch(nb):
    tag = colab.results_tag(nb, QUICK)
    d = settings.artifacts_dir / "ml" / snap.id / tag
    if not (d / "quantiles.parquet").exists():
        colab.download_results(snap.id, tag)
    return d

d04b, d04i = fetch("04b_chronos_zero_shot"), fetch("04i_chronos3_small_lora")
frame = build_frame(wide, wweather=wweather)
zs = X.align(frame, pd.read_parquet(d04b / "predictions.parquet"))[T.BASE_MODEL]
ft = X.align(frame, pd.read_parquet(d04i / "evaluation_predictions.parquet"))[T.NAME]
print(f"zero-shot: {int(zs.notna().sum()):,} forecasts | fine-tuned: {int(ft.notna().sum()):,} forecasts")
"""),
    ("md", "## 2. Re-check the weight on 2023-2024 only, show 2025-2026\nMean MASE at 1, 2 and 4 weeks for each share "
           "of the fine-tuned model (0 = zero-shot only, 1 = fine-tuned only)."),
    ("code", """
grid = [round(0.1 * i, 1) for i in range(11)]
mix = {f"w{w}": (1 - w) * zs + w * ft for w in grid}
def served_mase(fs):
    p = pairs_table(frame, fs, {"naive": frame.anchor, **mix})
    p = p[p["w0.0"].notna() & p["w1.0"].notna()]
    m = metrics_table(p, list(mix))
    t = m[(m.group == "all") & m.horizon.isin(C.SERVED_HORIZONS)].pivot_table(index="model", columns="horizon", values="mase")
    t["mean"] = t.mean(axis=1)
    return t.loc[list(mix)]
choose = served_mase([f for f in folds if f.start.year <= 2024])
check = served_mase([f for f in folds if f.start.year >= 2025])
weight_choice = choose.join(check, lsuffix="_2023_24", rsuffix="_2025_26").round(4)
weight_choice.to_csv(OUTDIR / "weight_choice.csv")
best = float(choose["mean"].idxmin().removeprefix("w"))
print(f"best share on 2023-2024: {best} | configured ENSEMBLE_WEIGHT: {T.ENSEMBLE_WEIGHT}")
if abs(best - T.ENSEMBLE_WEIGHT) > 1e-9:
    print("NOTE: the data now prefers a different weight - review chronos3_ft.ENSEMBLE_WEIGHT before promoting")
weight_choice
"""),
    ("md", "## 3. The candidate: forecasts, ranges and scores (all folds)"),
    ("code", """
w = T.ENSEMBLE_WEIGHT
preds = {T.ENSEMBLE: (1 - w) * zs + w * ft}
X.store_predictions(frame, preds, OUTDIR / "predictions.parquet")           # read by notebook 05
qz = pd.read_parquet(d04b / "quantiles.parquet"); qz = qz[qz.model == T.BASE_MODEL]
qf = pd.read_parquet(d04i / "quantiles.parquet")
keys = ["series", "origin", "horizon"]
q = qz[keys + ["q10", "q50", "q90"]].merge(qf[keys + ["q10", "q50", "q90"]], on=keys, suffixes=("_z", "_f"))
for c in ("q10", "q50", "q90"):
    q[c] = (1 - w) * q[f"{c}_z"] + w * q[f"{c}_f"]
q = q[keys + ["q10", "q50", "q90"]].assign(model=T.ENSEMBLE)
q.to_parquet(OUTDIR / "quantiles.parquet", index=False)
pairs = pairs_table(frame, folds, {"naive": frame.anchor, **preds, T.BASE_MODEL: zs, T.NAME: ft})
pairs = pairs[pairs[T.BASE_MODEL].notna() & pairs[T.NAME].notna()]
metrics = metrics_table(pairs, [T.ENSEMBLE, T.BASE_MODEL, T.NAME])
metrics.to_csv(OUTDIR / "metrics.csv", index=False)
display(metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3))
scored = pairs[keys + ["y_true"]].merge(q, on=keys)
scored["inside"] = (scored.y_true >= scored.q10) & (scored.y_true <= scored.q90)
coverage = scored.groupby(["model", "horizon"]).inside.mean().unstack("horizon").round(3)
coverage.to_csv(OUTDIR / "interval_coverage.csv")
coverage
"""),
    ("md", "## 4. Run summary and upload"),
    ("code", finish("04j_chronos3_small_ensemble", """{
    "weight_finetuned": T.ENSEMBLE_WEIGHT, "best_weight_2023_2024": best,
    "mase_all_by_horizon": {m: X.gate_metrics(metrics, m, C.EVALUATED_HORIZONS) for m in [T.ENSEMBLE, T.BASE_MODEL, T.NAME]},
    "interval_coverage_80": {m: {str(h): float(v) for h, v in row.items()} for m, row in coverage.iterrows()},
}""")),
]

# ================================================================================================ 05
NB["05_model_comparison_and_selection"] = [
    ("md", header("05 — Model comparison, selection and promotion", "05_model_comparison_and_selection",
                  "Score every model on the SAME pairs (rows where all models and the naive forecast exist), per "
                  "horizon, group and series; pick the best model that passes the promotion gate (MASE < 1 vs naive at "
                  "h = 1, 2, 4 — ADR-0012 §6); refit it on all data; write it to the model registry and promote it. "
                  "If no model passes, nothing is promoted and the app keeps showing 'no model promoted yet'",
                  "dataset snapshot + the results of notebooks 01–04d for the same snapshot (downloaded from the bucket)",
                  "`artifacts/ml/<snapshot>/05_model_comparison_and_selection/` (`metrics_all.csv`, `metrics_by_series.csv`, "
                  "`ranking.csv`); `artifacts/models/<model>/<snapshot>/` + `artifacts/models/production.json`",
                  "about 2–10 minutes (final fit of one model)")),
    ("code", SETUP),
    ("code", FOUNDATION_SETUP),
    ("code", common_start("05_model_comparison_and_selection", ', "xgboost", "statsmodels"')),
    ("md", "## 1. Collect the predictions of notebooks 01–04d"),
    ("code", '''
STEPS = ["01_dataset_and_baselines", "02_arima_baseline", "03_xgboost_global", "04_gru_lstm_global",
         "04b_chronos_zero_shot", "04c_timesfm_zero_shot", "04d_chronos2_lora", "04f_tirex2_zero_shot",
         "04g_chronos2_lora_v2", "04j_chronos3_small_ensemble"]
# 04e (TimesFM 3.0) writes benchmark_predictions.parquet only: non-commercial weights are never a candidate
frame = build_frame(wide, wweather=wweather)
preds, found = {}, {}
for nb in STEPS:
    tag = colab.results_tag(nb, QUICK)
    path = settings.artifacts_dir / "ml" / snap.id / tag / "predictions.parquet"
    if not path.exists():
        try:
            colab.download_results(snap.id, tag)
        except Exception as e:                    # not run yet for this snapshot
            print(f"{nb}: no results for snapshot {snap.id} ({type(e).__name__})")
    if path.exists():
        got = X.align(frame, pd.read_parquet(path))
        preds.update(got); found[nb] = list(got)
print(json.dumps(found, indent=2))
assert "naive" in preds, "run notebook 01 for this snapshot first"
from pipelines.forecasting.models.foundation import BENCHMARK_ONLY
candidates = [m for m in preds if m not in X.BASELINES and m not in BENCHMARK_ONLY]
print("candidates:", candidates)
'''),
    ("md", "## 2. Same-pairs comparison\nEvery number below is computed on exactly the same (series, origin, horizon) "
           "rows for all models. Rows a model could not predict (e.g. ARIMA on short series) are dropped for everyone."),
    ("code", '''
from pipelines.forecasting.evaluate import metrics_table, pairs_table

pairs = pairs_table(frame, folds, preds)
metrics = metrics_table(pairs, candidates)          # baselines other than naive are scored separately below:
metrics.to_csv(OUTDIR / "metrics_all.csv", index=False)   # seasonal naive has gaps and would shrink the common pairs
print("pairs used per horizon:", metrics[(metrics.group == "all") & (metrics.model == "naive")].set_index("horizon").n.to_dict())
metrics.pivot_table(index=["group", "horizon"], columns="model", values="mase").round(3)
'''),
    ("code", '''
fig, ax = plt.subplots(figsize=(8, 4))
mm = metrics[(metrics.group == "all")].pivot_table(index="horizon", columns="model", values="mase")
mm.plot(marker="o", ax=ax); ax.axhline(1, color="grey", lw=1, ls="--"); ax.set_ylabel("MASE (naive = 1)")
ax.set_title("Walk-forward MASE by horizon (lower is better)"); plt.tight_layout(); plt.show()
base_metrics = metrics_table(pairs, [b for b in X.BASELINES if b != "naive" and b in preds])
print("Baselines on their own pairs (reference):")
base_metrics[base_metrics.group == "all"].pivot_table(index="horizon", columns="model", values="mase").round(3)
'''),
    ("md", "## 3. Per series (served horizons): where does each model beat naive?"),
    ("code", '''
from pipelines.forecasting.metrics import summarise

served = pairs[pairs.horizon.isin(C.SERVED_HORIZONS)]
by_series = summarise(served, candidates, by=("series",))
by_series.to_csv(OUTDIR / "metrics_by_series.csv", index=False)
by_series.pivot_table(index="series", columns="model", values="mase").round(2)
'''),
    ("md", "Per-series accuracy check (ADR-0015): after selection, the winner's MASE per series and horizon (over every "
           "pair where it and the naive forecast exist) is saved as `series_metrics.json` next to the model. The app "
           "serves a horizon of a series only if that MASE is < 1 with at least 20 pairs."),
    ("md", "## 4. Ranking and the promotion gate"),
    ("code", '''
from pipelines.forecasting import registry

MODEL_ROOT = settings.artifacts_dir / "models"
if registry.production_pointer(MODEL_ROOT) is None and not QUICK:
    try:                         # fresh Colab machine: fetch the model promoted earlier for this snapshot (if any)
        colab.download_results(snap.id, "models")
    except Exception as e:
        print("no earlier promoted model for this snapshot", f"({type(e).__name__})")
current = registry.production_pointer(MODEL_ROOT)
prod_metrics = None
if current and current["name"] in candidates:
    # fair comparison: the production model's method re-scored on exactly these pairs
    prod_metrics = X.gate_metrics(metrics, current["name"])
    print("current production model:", current["name"], current["version"], "- re-scored on the same pairs")
elif current:
    prod_metrics = registry.load_metadata(MODEL_ROOT, current["name"], current["version"])["metrics_by_horizon"]
    print("current production model:", current["name"], current["version"], "- its stored metrics (other pairs)")
else:
    print("no production model yet")
ranking = X.rank_candidates(metrics, candidates, prod_metrics)
ranking.to_csv(OUTDIR / "ranking.csv", index=False)
ranking
'''),
    ("md", "## 5. Final fit, registry and promotion\nThe chosen model is refitted on every target known at the last "
           "complete week of the snapshot, saved under `artifacts/models/<model>/<snapshot id>/` with its metadata "
           "(data snapshot + sha256, code commit, walk-forward metrics), then `registry.promote` applies the gate "
           "again and writes `production.json`. A QUICK run never promotes."),
    ("code", '''
from pipelines.forecasting.evaluate import series_metrics, series_served_count
from pipelines.forecasting.inference import load_forecaster

winner = ranking[ranking.passes_gate].head(1)
promoted, gate_result, series_served = None, None, None
if winner.empty:
    print("No model passed the gate — nothing is promoted. Reasons:"); print(ranking[["model", "reasons"]].to_string(index=False))
else:
    name = winner.model.iloc[0]
    version = snap.id + ("-quick" if QUICK else "")
    t0 = time.time()
    d = registry.model_dir(MODEL_ROOT, name, version)
    extra = X.fit_final(name, wide, wweather, d, quick=QUICK)
    meta = {"name": name, "version": version, "family": X.family_of(name), "horizons": list(C.SERVED_HORIZONS),
            "data_snapshot_id": snap.id, "data_snapshot_sha256": snap.manifest["files_sha256"]["weekly.parquet"],
            "trained_until": str(wide.index[-1].date()), "code_commit": environment_info()["git_commit"],
            "metrics_by_horizon": X.gate_metrics(metrics, name), "metrics_scope": "all in-scope series, same pairs as all candidates",
            "evaluation": {"folds": len(folds), "first_origin": C.FIRST_ORIGIN, "refit_every_weeks": C.REFIT_EVERY_WEEKS,
                           "candidates": candidates, "notebook_run": ctx.run_id},
            **extra}
    registry.save_metadata(MODEL_ROOT, meta)
    sm = series_metrics(pairs, name)
    (d / "series_metrics.json").write_text(json.dumps(sm, indent=1), encoding="utf-8")
    # how often the winner's 80 % range [q10, q90] held in its own notebook's walk-forward (models with quantiles)
    src_nb = next((nb for nb, ms in found.items() if name in ms), None)
    cov_csv = settings.artifacts_dir / "ml" / snap.id / colab.results_tag(src_nb, QUICK) / "interval_coverage.csv" if src_nb else None
    if cov_csv is not None and cov_csv.exists():
        cov = pd.read_csv(cov_csv, index_col="model")
        if name in cov.index:
            ic = {"level": 0.8, "model": name, "source": src_nb, "snapshot": snap.id,
                  "by_horizon": {str(h): round(float(cov.loc[name, str(h)]), 3) for h in C.SERVED_HORIZONS
                                 if str(h) in cov.columns}}
            (d / "interval_coverage.json").write_text(json.dumps(ic, indent=1), encoding="utf-8")
            print("80 % range held in", ic["by_horizon"], "of past forecasts")
    series_served = series_served_count(sm)
    print(f"saved {name} {version} in {time.time() - t0:.0f} s ->", d)
    print(f"series passing the per-series check (MASE < 1, n >= {C.SERIES_MIN_PAIRS}) by horizon:", series_served,
          f"of {len(sm)} evaluated")
    if QUICK:
        print("QUICK run: saved for testing, NOT promoted")
    else:
        gate_result = registry.promote(MODEL_ROOT, name, version, by=f"notebook 05 run {ctx.run_id}",
                                       production_metrics=prod_metrics)
        print("promotion gate passed:", gate_result.passed, gate_result.reasons)
        promoted = name if gate_result.passed else None
'''),
    ("md", "## 6. Smoke test: load the production model exactly as the ML service does"),
    ("code", '''
fc = load_forecaster(MODEL_ROOT)
if fc is None or promoted is None:
    print("no newly promoted model to test")
else:
    ok = snap.gate[snap.gate.passes].series.tolist()
    sample = {}
    for sid in ok[:5]:
        out = fc.forecast(wide, sid, list(C.SERVED_HORIZONS), wweather)
        sample[sid] = {h: round(v / wide[sid].dropna().iloc[-1], 3) for h, v in out.items()}
    print("forecast / last observed price, h = 1, 2, 4 (ratios only):"); print(json.dumps(sample, indent=2))
'''),
    ("md", "## 7. Run summary and upload\nThe model files go to the private bucket as "
           "`exports/ml_runs/<snapshot>/models.tar.gz`; download them on the PC with the command printed below."),
    ("code", finish("05_model_comparison_and_selection", '''{
    "candidates": candidates, "ranking": ranking.drop(columns=["reasons"]).round(4).to_dict("records"),
    "gate_reasons": dict(zip(ranking.model, ranking.reasons)),
    "promoted": promoted, "version": (snap.id if promoted else None),
    "pairs_per_horizon": metrics[(metrics.group == "all") & (metrics.model == "naive")].set_index("horizon").n.astype(int).to_dict(),
    "scope_commodities": len(snap.scope), "series_in_scope": int(wide.shape[1]),
    "series_served_count": series_served,
}''') + '''
if promoted:
    colab.upload_results(snap.id, "models", [MODEL_ROOT])
    print("\\nOn the PC (repo folder):\\n  uv run python scripts/cloud_results.py download models --prefix exports/ml_runs/" + snap.id)
'''),
]


def main() -> None:
    """Write every notebook, or only those named on the command line (so finished notebooks are not rewritten):
    uv run python notebooks/_build/build_ml_notebooks.py 00_run_all_on_colab 04d_chronos2_lora"""
    import sys

    wanted = sys.argv[1:] or list(NB)
    unknown = set(wanted) - set(NB)
    if unknown:
        raise SystemExit(f"unknown notebooks: {sorted(unknown)}")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, cells in ((n, NB[n]) for n in wanted):
        nb_cells = [new_markdown_cell(src.strip()) if kind == "md" else new_code_cell(src.strip()) for kind, src in cells]
        nbformat.write(new_notebook(cells=nb_cells, metadata=META), OUT / f"{name}.ipynb")
        print("wrote", f"{name}.ipynb", len(nb_cells), "cells")


if __name__ == "__main__":
    main()
