# artifacts/ — generated outputs (contents are not in Git)

| Folder | Contents |
|---|---|
| `models/` | Model registry: `<model_name>/<version>/` with the serialised model + `metadata.json` (ADR-0006) |
| `metrics/` | Evaluation metrics, data quality reports, Pandas-vs-PySpark comparisons |
| `figures/` | Plots from EDA and model evaluation |
| `notebook_runs/` | Executed notebook copies, logs and `run_summary.json` per run: `<notebook>/<run_id>/` |

Production model artifacts are backed up separately (see `docs/DEPLOYMENT.md`); large binaries never go into Git.
