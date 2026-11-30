"""Sprint 3 acceptance check: analytics API service results == notebook 05 results on the same real data.

    uv run python scripts/check_analytics_parity.py [--series tomato@lahore_amis,wheat@faisalabad_amis]

Reads the configured database (cloud) through the Django service layer, and the processed panel + latest
notebook-05 run folder from disk. Compares weekly means, the seasonal profile and the isolated-spike set for each
series, only over dates both sides contain (the database may have newer days than the panel).
Writes artifacts/metrics/analytics_parity.json. Exit code 1 if any difference exceeds 0.01 PKR/kg (or 0.1 index pts).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend" / "django_core"), str(ROOT / "packages"), str(ROOT)]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from apps.analytics import services as S  # noqa: E402
from zariya_common.analytics import series as A  # noqa: E402
from zariya_common.utilities.timeutils import utc_now  # noqa: E402

DEFAULT = "tomato@lahore_amis,onion@faisalabad_amis,potato@multan_amis,rice_basmati_super@lahore_amis,wheat@faisalabad_amis"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", default=DEFAULT)
    args = ap.parse_args()

    panel = pd.read_parquet(ROOT / "data" / "processed" / "amis_wholesale_daily.parquet")
    obs = panel[panel.observed].copy()
    obs["price"] = A.representative_price(obs)
    runs = sorted((ROOT / "artifacts" / "notebook_runs" / "05_feature_engineering_and_eda").glob("*/seasonal_profile.csv"))
    nb_prof = pd.read_csv(runs[-1]) if runs else None
    nb_spikes = pd.read_csv(runs[-1].parent / "isolated_spikes.csv", parse_dates=["price_date"]) if runs else None
    panel_end = obs.price_date.max()

    results, ok = [], True
    for item in args.series.split(","):
        c, m = item.split("@")
        key = S.SeriesKey(c, m, "wholesale", "amis")
        nb_full = A.to_series(obs[(obs.commodity == c) & (obs.market == m)], price_col="price")
        nb_s = nb_full[~A.isolated_spikes(nb_full)]
        api_data = S.load_series(key, date_to=panel_end.date())
        # weekly means on complete weeks both sides have
        api_w = A.resample(api_data.series, "W").value
        nb_w = A.resample(nb_s, "W").value
        both = pd.DataFrame({"api": api_w, "nb": nb_w}).dropna()
        both = both[both.index < panel_end]                       # last (possibly partial) week excluded
        wk_diff = float((both.api - both.nb).abs().max()) if len(both) else None
        # history endpoint (weekly) gives the same numbers as the service series
        hist = S.history(key, "W", date_to=panel_end.date())
        hist_vals = pd.Series({pd.Timestamp(p["period_end"]): p["price"] for p in hist["points"]}).dropna()
        hist_diff = float((hist_vals.reindex(both.index) - both.nb).abs().max())
        # seasonal profile
        api_prof = pd.DataFrame(S.seasonality(key)["months"])
        prof_diff = None
        if nb_prof is not None and len(api_prof):
            nbp = nb_prof[(nb_prof.commodity == c) & (nb_prof.market == m)].set_index("month").index_mean
            prof_diff = float((api_prof.set_index("month").index_mean - nbp.round(1)).abs().max())
        # spikes (as dates, up to panel end)
        api_sp = set(api_data.rows.loc[api_data.rows.isolated_spike, "price_date"])
        nb_sp = set(nb_spikes[(nb_spikes.commodity == c) & (nb_spikes.market == m)].price_date) if nb_spikes is not None else set()
        r = {"series": item, "weeks_compared": int(len(both)), "max_abs_weekly_diff": wk_diff,
             "max_abs_history_endpoint_diff": hist_diff, "max_abs_seasonal_index_diff": prof_diff,
             "spikes_api": len(api_sp), "spikes_notebook": len(nb_sp), "spike_sets_equal": api_sp == nb_sp,
             "db_rows_used": int(len(api_data.rows)), "panel_rows": int(len(nb_full))}
        r["match"] = bool(len(both) and wk_diff <= 0.01 and hist_diff <= 0.01 and (prof_diff is None or prof_diff <= 0.1)
                          and r["spike_sets_equal"])
        ok &= r["match"]
        results.append(r)
        print(json.dumps(r))

    out = ROOT / "artifacts" / "metrics" / "analytics_parity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"checked_at_utc": utc_now().isoformat(), "notebook05_run": runs[-1].parent.name if runs else None,
                               "panel_end": str(panel_end.date()), "all_match": ok, "results": results}, indent=2), encoding="utf-8")
    print("ALL MATCH" if ok else "MISMATCH", "->", out.relative_to(ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
