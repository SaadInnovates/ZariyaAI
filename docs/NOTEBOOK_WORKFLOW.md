# Notebook Workflow

How we create, run, submit, review and update notebooks for Data Engineering, PySpark and ML.

## 1. What notebooks are (and are not)

- **Jupyter** is the interactive environment where we write and run code step by step.
- **Pandas** and **PySpark** are data-processing libraries that both run *inside* notebooks.
- Notebooks are for **exploration, validation, experiments and evidence**. They are **not** the production
  scheduler or runtime. Production code lives in `pipelines/`, `packages/` and the services; notebooks
  `import` it instead of copying it, so what we validate is what we ship.

## 2. Notebook inventory

### Data engineering — `notebooks/data_engineering/`
| Notebook | Sprint | Purpose | Main outputs |
|---|---|---|---|
| `01_source_audit.ipynb` | S1 | Inspect sources: fields, history, frequency, access method, terms, limitations | Audit table → `DATA_SOURCES.md`; raw samples in `data/raw/` |
| `02_historical_data_ingestion.ipynb` | S2 | Collect permitted history / import official files; immutable raw copies with metadata | `data/raw/**`, record counts, date coverage |
| `03_data_quality_profiling.ipynb` | S2 | Missing values, duplicates, unit/name inconsistencies, suspicious values | `artifacts/metrics/data_quality_report.*` |
| `04_cleaning_and_normalization.ipynb` | S2 | Standardise names/units/locations; keep wholesale vs retail separate; no invented prices | `data/processed/*.parquet` |
| `05_feature_engineering_and_eda.ipynb` | S3 | Temporal features, trends, seasonality, gaps, market/commodity behaviour | `artifacts/figures/eda/*`, summary |
| `06_pyspark_etl_experiment.ipynb` | S2 | Same transformations in local PySpark; compare with Pandas; timing/memory notes | `data/processed/spark/*.parquet`, comparison report |

### Machine learning — `notebooks/machine_learning/`
| Notebook | Sprint | Purpose | Priority |
|---|---|---|---|
| `01_forecasting_problem_and_data_audit.ipynb` | S4 | Series inventory, frequency, length, gaps → feasible horizons | P0 |
| `02_temporal_splitting_and_baselines.ipynb` | S4 | Chronological splits, walk-forward, naive / seasonal naive / moving average | P0 |
| `03_statistical_forecasting.ipynb` | S4 | ARIMA / SARIMA / SARIMAX / ETS as data supports | P0 |
| `04_xgboost_lightgbm_forecasting.ipynb` | S4 | Gradient-boosted models with leakage-safe lag features | P0 (XGBoost) / P1 (LightGBM) |
| `05_lstm_gru_forecasting.ipynb` | S4 | At least one executed LSTM or GRU (CPU); compare both if time permits | P0 / P1 |
| `06_tcn_nhits_forecasting.ipynb` | S4 | Stretch — only if data supports | P2 |
| `07_tft_advanced_forecasting.ipynb` | S4 | Stretch — only if data supports | P2 |
| `08_model_comparison_and_selection.ipynb` | S4 | Metrics by model × horizon, plots, selection rationale | P0 |
| `09_model_serialization_and_inference.ipynb` | S4 | Save selected model to registry, reload, test FastAPI-equivalent inference | P0 |

If a stretch notebook is skipped, it is created with a single markdown cell explaining why (evidence-based).

## 2a. How notebooks are generated

Notebook code lives in plain Python generator scripts under `notebooks/_build/` (reviewable diffs, no hidden
state). After editing a generator, regenerate with e.g. `uv run python notebooks/_build/build_de_notebooks.py`.
Never edit a generated notebook by hand without telling me — the next regeneration would overwrite it.

Notebook 06 needs the optional Spark packages: `uv sync --group spark` and run it with
`uv run --group spark python scripts/run_notebook.py notebooks/data_engineering/06_pyspark_etl_experiment.ipynb`.

## 3. Conventions every notebook follows

1. **Header cell (markdown):** purpose, inputs, outputs, prerequisites, expected runtime.
2. **Run-metadata cell:** run id, timestamp (UTC + PKT), git commit, Python/package versions, machine info.
3. **Parameters cell:** all tunables in one place (source codes, date ranges, paths) — no magic numbers later.
4. **Imports from project code** (`pipelines`, `zariya_common`), not copy-pasted logic.
5. **Data provenance cell:** which source files were used, their observation date range, and when they were
   collected (from `.meta.json`). Required by the brief for every notebook.
6. **Assertions** for critical expectations (e.g. no duplicates after dedup, min ≤ max), so failures are loud.
7. **Run-summary cell (last):** writes `run_summary.json` (inputs, row counts, date coverage, outputs, warnings,
   metrics if any) to `artifacts/notebook_runs/<notebook>/<run_id>/`.
8. **Restart-and-run-all clean:** no reliance on hidden state or manual cell order.
9. Committed notebooks have **outputs cleared**; executed copies (with outputs) live in
   `artifacts/notebook_runs/` (not in Git, because they can contain data).

## 4. Running notebooks (you)

The project environment is created in Sprint 1. Once it exists:

**Interactive (JupyterLab)**

```powershell
# PowerShell
cd C:\Users\<you>\Dev\ZariyaAI\Zariya
uv sync                        # create/update the .venv from the lockfile
uv run jupyter lab             # opens JupyterLab in your browser
```

```bat
:: CMD
cd /d C:\Users\<you>\Dev\ZariyaAI\Zariya
uv sync --group notebooks --group ingest
uv run jupyter lab
```

In JupyterLab choose the kernel **"Python 3 (ipykernel)"** (because JupyterLab was started with `uv run`, this
kernel is the project's Python 3.12 environment), then *Kernel → Restart Kernel and Run All Cells*. Interactive
runs write their outputs to `artifacts/notebook_runs/<notebook>/<timestamp>-interactive/`.

**Headless (recommended for evidence)** — verified on 2026-11-27:

```powershell
uv run python scripts/run_notebook.py notebooks/data_engineering/01_source_audit.ipynb
```

It executes the notebook top-to-bottom **without modifying the source notebook** and writes
`<name>.executed.ipynb`, `run.log` and the notebook's own outputs to
`artifacts/notebook_runs/<notebook>/<UTC-timestamp>/`. Exit code 0 = all cells ran; 1 = a cell failed (the
executed copy still shows which one). Harmless console warnings from the Jupyter kernel on Windows (`Proactor
event loop…`, `Kernel is running over TCP…`) can be ignored.

## 5. Submitting results

Because Claude Code runs on the same machine, you don't need to upload anything. When a run finishes, tell me:

- which notebook(s) you ran and whether it was interactive or headless;
- any error text or warnings you saw (copy-paste is fine);
- anything you changed manually (parameters, edited cells).

I then read the executed notebook, `run_summary.json`, logs and artifacts directly from disk.

## 6. Review protocol (me)

1. Read the actual outputs, warnings, errors and generated artifacts — **never assume success**.
2. Check provenance cell, assertions and the run summary against expectations.
3. Fix problems in reusable code/notebook, then ask for a re-run of the affected notebooks only.
4. Record evidence in `docs/PROGRESS.md` (evidence log), and update the relevant doc
   (`DATA_SOURCES.md`, `ML_EXPERIMENTS.md`, `PYSPARK_ETL_DECISION.md`, …).
5. Results become "verified" only after this review.

## 7. Rules

- Never overwrite a notebook you have executed or edited without your permission; I create a new version
  (`*_v2.ipynb`) or ask first.
- Real data and large outputs stay out of Git (`data/`, `artifacts/` are gitignored).
- Long-running cells print progress; expected runtime is stated in the header.
- With 7.4 GB RAM, close other heavy apps (and stop unneeded containers) before running ML or Spark notebooks.
