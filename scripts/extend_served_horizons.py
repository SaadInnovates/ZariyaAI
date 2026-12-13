"""Add the 8- and 12-week horizons to the production model's files, from results that already exist (owner decision
2026-12-13, ADR-0012 note): no model is retrained and nothing is estimated.

    uv run python scripts/extend_served_horizons.py            # the production model in artifacts/models
    uv run python scripts/extend_served_horizons.py --dry-run  # show what would change

Only zero-shot foundation models (one network for every horizon) qualify; models trained per horizon (XGBoost,
ARIMA, GRU/LSTM) would need a new fit and are refused. For the production model's snapshot it reads:
- model-level metrics at 8 / 12 weeks: notebook 05's `metrics_all.csv` (the same pairs as the stored 1 / 2 / 4);
- per-series MASE at 8 / 12 weeks: notebook 04b's walk-forward predictions scored with `evaluate.series_metrics`
  (the function notebook 05 uses), so the per-series check (MASE < 1, n >= 20) decides where they are shown;
- 80 % range coverage at 8 / 12 weeks: notebook 04b's `interval_coverage.csv`.
Every value is copied or computed from those files; the metadata records where they came from.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tarfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages")]

import pandas as pd  # noqa: E402

from pipelines.forecasting import config as C  # noqa: E402
from pipelines.forecasting import experiment as X  # noqa: E402
from pipelines.forecasting import registry  # noqa: E402
from pipelines.forecasting.data import read_snapshot  # noqa: E402
from pipelines.forecasting.evaluate import pairs_table, series_metrics  # noqa: E402
from pipelines.forecasting.features import build_frame  # noqa: E402
from pipelines.forecasting.splits import walk_forward  # noqa: E402
from zariya_common.config.settings import get_settings  # noqa: E402
from zariya_common.utilities import colab  # noqa: E402

NEW = (8, 12)
SOURCE_NB = {"foundation": "04b_chronos_zero_shot"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    colab.load_secrets()
    settings = get_settings()
    root = settings.artifacts_dir / "models"
    pointer = registry.production_pointer(root)
    if not pointer:
        sys.exit("no production model")
    name, version = pointer["name"], pointer["version"]
    d = registry.model_dir(root, name, version)
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    if meta["family"] not in SOURCE_NB:
        sys.exit(f"{name} is a {meta['family']} model (trained per horizon): 8 / 12 weeks need a new fit, not this script")
    snap_id = meta["data_snapshot_id"]
    print(f"production model {name}/{version} (snapshot {snap_id})")

    # model-level metrics from notebook 05 (same pairs as the stored horizons)
    s3, bucket = colab.s3_client()
    obj = s3.get_object(Bucket=bucket, Key=f"{colab.RESULTS_PREFIX}/{snap_id}/05_model_comparison_and_selection.tar.gz")
    tf = tarfile.open(fileobj=io.BytesIO(obj["Body"].read()), mode="r:gz")
    m05 = pd.read_csv(tf.extractfile(next(m for m in tf.getmembers() if m.name.endswith("metrics_all.csv"))))
    for h in C.GATE_HORIZONS:                       # the stored figures must be the ones in this file
        row = m05[(m05.model == name) & (m05.group == "all") & (m05.horizon == h)].iloc[0]
        stored = meta["metrics_by_horizon"][str(h)]
        if abs(stored["mae"] - row.mae) > 1e-6:
            sys.exit(f"notebook 05's metrics for h={h} differ from the stored model metrics - wrong run?")
    new_metrics = {}
    for h in NEW:
        row = m05[(m05.model == name) & (m05.group == "all") & (m05.horizon == h)].iloc[0]
        new_metrics[str(h)] = {k: float(row[k]) for k in ("mase", "mae", "rmse", "smape")} | {"n": int(row.n)}

    # per-series metrics from the model's own walk-forward predictions
    nb = SOURCE_NB[meta["family"]]
    res = settings.artifacts_dir / "ml" / snap_id / nb
    if not (res / "predictions.parquet").exists():
        colab.download_results(snap_id, nb)
    snap = read_snapshot(colab.fetch_snapshot(snap_id))
    frame = build_frame(snap.wide, wweather=snap.wweather)
    preds = X.align(frame, pd.read_parquet(res / "predictions.parquet"))
    pairs = pairs_table(frame, walk_forward(snap.wide.index), {"naive": frame.anchor, name: preds[name]})
    sm_new = series_metrics(pairs[pairs[name].notna()], name, horizons=NEW)
    cov = pd.read_csv(res / "interval_coverage.csv", index_col="model")

    sm_path, ic_path = d / "series_metrics.json", d / "interval_coverage.json"
    sm = json.loads(sm_path.read_text(encoding="utf-8")) if sm_path.exists() else {}
    for sid, per_h in sm_new.items():
        sm.setdefault(sid, {}).update(per_h)
    ic = json.loads(ic_path.read_text(encoding="utf-8")) if ic_path.exists() else {"level": 0.8, "model": name,
                                                                                    "source": nb, "by_horizon": {}}
    ic["by_horizon"].update({str(h): round(float(cov.loc[name, str(h)]), 3) for h in NEW})

    served = {str(h): sum(1 for v in sm.values() if (v.get(str(h)) or {}).get("mase", 9) < 1
                          and (v.get(str(h)) or {}).get("n", 0) >= C.SERIES_MIN_PAIRS) for h in NEW}
    print("model-level MASE:", {h: round(v["mase"], 3) for h, v in new_metrics.items()},
          "| series passing the per-series check:", served, f"of {len(sm_new)}",
          "| 80 % range held:", {str(h): ic["by_horizon"][str(h)] for h in NEW})
    if a.dry_run:
        print("dry run: nothing written")
        return 0
    meta["horizons"] = sorted({*map(int, meta["horizons"]), *NEW})
    meta["metrics_by_horizon"].update(new_metrics)
    meta["horizons_extended"] = {"on": date.today().isoformat(), "horizons": list(NEW), "by": "scripts/extend_served_horizons.py",
                                 "metrics_from": "notebook 05 metrics_all.csv", "series_metrics_from": f"notebook {nb} predictions",
                                 "coverage_from": f"notebook {nb} interval_coverage.csv"}
    (d / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    sm_path.write_text(json.dumps(sm, indent=1), encoding="utf-8")
    ic_path.write_text(json.dumps(ic, indent=1), encoding="utf-8")
    print("written:", d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
