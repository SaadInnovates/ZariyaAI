"""Generates notebooks/data_engineering/05_feature_engineering_and_eda.ipynb (outputs empty). Re-run after editing:
    uv run python notebooks/_build/build_eda_notebook.py
Input is the processed daily panel written by notebook 04 (no database connection needed).
"""
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

OUT = Path(__file__).resolve().parents[1] / "data_engineering"
META = {"kernelspec": {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"},
        "language_info": {"name": "python"}}

CELLS = [
    ("md", """
# 05 — Feature engineering & exploratory data analysis (EDA)

| | |
|---|---|
| **Purpose** | Understand the real AMIS wholesale series before forecasting: coverage, gaps, data errors, trends, seasonality, volatility, market behaviour — and decide the **forecast frequency and horizons** from evidence |
| **Inputs** | `data/processed/amis_wholesale_daily.parquet` (notebook 04 daily panel; gaps are empty rows, never filled) |
| **Outputs** | run folder: `series_coverage.csv`, `isolated_spikes.csv`, `jump_rule_comparison.csv`, `weekday_profile.csv`, `seasonal_profile.csv`, `volatility.csv`, `market_correlation.csv`, `weekly_definition_check.csv`, `naive_errors.csv`, `forecast_eligibility.csv`, `run_summary.json`; figures in `artifacts/figures/eda/` |
| **Runtime** | < 1 minute |

Price used everywhere: AMIS **FQP** ("fair quality price") in PKR/kg — `zariya_common.analytics.series.representative_price`.
All analytics come from `zariya_common.analytics.series`, the same functions the Django API uses.
"""),
    ("code", """
import hashlib, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from zariya_common.analytics import series as A
from zariya_common.config.settings import REPO_ROOT, get_settings
from zariya_common.utilities.notebook_runs import start_run, environment_info, write_summary
from zariya_common.utilities.timeutils import PKT

pd.set_option("display.width", 200); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 200)
settings = get_settings()
ctx = start_run("05_feature_engineering_and_eda")
FIG = settings.artifacts_dir / "figures" / "eda"; FIG.mkdir(parents=True, exist_ok=True)
print("Run id:", ctx.run_id, "| folder:", ctx.run_dir)
print("Started:", ctx.started_at.astimezone(PKT).strftime("%Y-%m-%d %H:%M PKT"))
print(json.dumps(environment_info(), indent=2))
"""),
    ("md", "## 1. Load the panel and record provenance"),
    ("code", """
PANEL = settings.data_dir / "processed" / "amis_wholesale_daily.parquet"
panel_sha256 = hashlib.sha256(PANEL.read_bytes()).hexdigest()
runs04 = sorted((settings.artifacts_dir / "notebook_runs" / "04_cleaning_and_normalization").glob("*/run_summary.json"))
nb04 = json.loads(runs04[-1].read_text(encoding="utf-8")) if runs04 else {}
panel = pd.read_parquet(PANEL)
obs = panel[panel.observed].copy()
obs["price"] = A.representative_price(obs)
print(f"panel {PANEL.name}: {len(panel):,} rows, {len(obs):,} observed | sha256 {panel_sha256[:16]}…")
print("built by notebook 04 run:", nb04.get("run_id"), "| finished", nb04.get("finished_at_pkt"))
print("observation dates:", obs.price_date.min().date(), "->", obs.price_date.max().date(),
      "| distinct raw pages behind the rows:", obs.raw_sha256.nunique())
SERIES = sorted(obs.groupby(["commodity", "market"]).groups)
seed = json.loads((REPO_ROOT / "packages" / "zariya_common" / "config" / "catalog_seed.json").read_text(encoding="utf-8"))
CATEGORY = {c["code"]: c["category"] for c in seed["commodities"]}
print(len(SERIES), "series,", obs.commodity.nunique(), "commodities:", obs.groupby(obs.commodity.map(CATEGORY)).commodity.nunique().to_dict())
def series_of(c, m):
    return A.to_series(obs[(obs.commodity == c) & (obs.market == m)], price_col="price")
END = obs.price_date.max()
"""),
    ("md", """
## 2. Data errors: isolated spikes vs. the notebook-03 jump flags

Notebook 03 flagged 1,650 day-over-day moves with a robust z-score > 5. The z-score is computed per series from the
median absolute change — for sticky series (basmati, wheat, rice, sugar: the price is unchanged on most days) that
scale is ~0, so ordinary small moves get huge z-scores, while for perishables 30-50 % daily swings are normal.
The **isolated-spike** rule looks for the pattern a data-entry error leaves instead: one value far from *both*
neighbours, which agree with each other (see `SPIKE_RATIO`, `NEIGHBOUR_RATIO`). Flagged values are **not changed**;
they are excluded from the analysis series below and will be excluded from model training.
"""),
    ("code", """
print(f"rule: >{A.SPIKE_RATIO}x from both neighbours, neighbours within {A.NEIGHBOUR_RATIO}x of each other, gaps <= {A.SPIKE_MAX_GAP_DAYS} days")
spike_rows = []
for c, m in SERIES:
    s = series_of(c, m)
    f = A.isolated_spikes(s)
    for d in s.index[f.to_numpy()]:
        i = s.index.get_loc(d)
        spike_rows.append({"commodity": c, "market": m, "price_date": d.date(), "prev": s.iloc[i - 1], "value": s.iloc[i],
                           "next": s.iloc[i + 1], "ratio_vs_prev": round(s.iloc[i] / s.iloc[i - 1], 3)})
spikes = pd.DataFrame(spike_rows)
spikes = spikes.merge(obs[["commodity", "market", "price_date", "raw_sha256"]].assign(price_date=obs.price_date.dt.date),
                      on=["commodity", "market", "price_date"], how="left")
spikes.to_csv(ctx.path("isolated_spikes.csv"), index=False)
print(f"{len(spikes)} isolated spikes ({len(spikes) / len(obs):.3%} of observations)")
spikes.sort_values("ratio_vs_prev").head(12)
"""),
    ("code", """
# Compare with the notebook-03 robust-z flags, when that run's file is present.
runs03 = sorted((settings.artifacts_dir / "notebook_runs" / "03_data_quality_profiling").glob("*/suspicious_jumps.csv"))
if runs03:
    j = pd.read_csv(runs03[-1], parse_dates=["price_date"])
    j = j[j.source == "amis"]
    key = ["commodity", "market", "price_date"]
    sp = spikes.assign(price_date=pd.to_datetime(spikes.price_date))[key].assign(isolated_spike=True)
    j = j.merge(sp, on=key, how="left")
    j["isolated_spike"] = j.isolated_spike.eq(True).to_numpy(dtype=bool)
    j["abs_pct_move"] = (np.exp(j.logret.abs()) - 1) * 100
    j["category"] = np.select([j.isolated_spike.to_numpy(), (j.abs_pct_move < 10).to_numpy()], ["isolated spike (data error)", "small move in a sticky series"],
                              "real market move (kept)")
    cmp = j.groupby(["category", "commodity"]).size().unstack(fill_value=0)
    cmp["total"] = cmp.sum(axis=1)
    cmp.to_csv(ctx.path("jump_rule_comparison.csv")); print("notebook-03 file:", runs03[-1].parent.name); display(cmp)
    print("spikes not in the notebook-03 list (small z in a volatile series):", int(len(sp) - j.isolated_spike.sum()))
else:
    print("no notebook-03 run found - comparison skipped")
"""),
    ("code", """
# Analysis series = observed values minus isolated spikes (values untouched, spikes left out).
spike_key = set(zip(spikes.commodity, spikes.market, pd.to_datetime(spikes.price_date))) if len(spikes) else set()
obs["isolated_spike"] = [k in spike_key for k in zip(obs.commodity, obs.market, obs.price_date)]
clean = obs[~obs.isolated_spike]
def clean_series(c, m):
    return A.to_series(clean[(clean.commodity == c) & (clean.market == m)], price_col="price")
print(len(obs) - len(clean), "values left out")
"""),
    ("md", "## 3. Coverage per series (overall, and in the daily-collection era since 2019)"),
    ("code", """
cov = pd.DataFrame([{"commodity": c, "market": m, **A.coverage(clean_series(c, m)).__dict__} for c, m in SERIES])
cov["days_since_last_obs"] = [(END - pd.Timestamp(d)).days for d in cov.last_date]
cov["share_weeks_observed"] = (cov.weeks_with_obs / cov.weeks_total).round(3)
cov.to_csv(ctx.path("series_coverage.csv"), index=False)
cov[["commodity", "market", "first_date", "last_date", "n_obs", "n_obs_since_2019", "share_days_observed_since_2019",
     "weeks_with_obs", "weeks_total", "share_weeks_observed", "longest_gap_days", "days_since_last_obs"]]
"""),
    ("md", "## 4. Irregular intervals: which days are missing since 2019?"),
    ("code", """
daily_era = clean[clean.price_date >= "2019-01-01"]
expected = pd.date_range("2019-01-01", END, freq="D")
wd = pd.DataFrame({"dates_in_calendar": pd.Series(expected.day_name()).value_counts()})
wd["dates_with_any_price"] = daily_era.drop_duplicates("price_date").price_date.dt.day_name().value_counts()
wd["share"] = (wd.dates_with_any_price / wd.dates_in_calendar).round(3)
wd = wd.reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
wd.to_csv(ctx.path("weekday_profile.csv")); display(wd)
gaps = (daily_era.sort_values("price_date").groupby(["commodity", "market"]).price_date.diff().dt.days.dropna() - 1)
print("missing-day runs between consecutive observations (2019+):")
print(gaps[gaps > 0].value_counts().sort_index().head(12).to_string())
"""),
    ("md", "## 5. Trends — weekly prices 2008-2026 (log scale)"),
    ("code", """
commodities = sorted(clean.commodity.unique())
UNIT_LABEL = {"pkr_per_kg": "PKR/kg", "pkr_per_dozen": "PKR/dozen", "pkr_per_100pcs": "PKR/100 pcs"}
unit_of = clean.groupby("commodity").unit_std.first().to_dict()
by_category = {}
for c in commodities:
    by_category.setdefault(CATEGORY.get(c, "other"), []).append(c)
for cat, items in sorted(by_category.items()):          # one figure per category, 3 columns of small panels
    ncol = 3; nrow = -(-len(items) // ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(15, 2.6 * nrow), sharex=True, squeeze=False)
    for ax, c in zip(axes.flat, items):
        for m in sorted(clean[clean.commodity == c].market.unique()):
            w = A.resample(clean_series(c, m), "W").value
            ax.plot(w.index, w, lw=0.7, label=m.replace("_amis", ""))
        ax.set_yscale("log"); ax.set_title(c, loc="left", fontsize=9)
        ax.set_ylabel(UNIT_LABEL.get(unit_of.get(c), unit_of.get(c)), fontsize=8); ax.legend(fontsize=6, ncol=3)
    for ax in list(axes.flat)[len(items):]:
        ax.set_visible(False)
    fig.suptitle(f"Weekly prices (log scale) - {cat}", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / f"weekly_prices_log_{cat}.png", dpi=100); plt.close(fig)
print("figures:", ", ".join(f"weekly_prices_log_{k}.png" for k in sorted(by_category)))
yearly = clean.assign(year=clean.price_date.dt.year).groupby(["commodity", "year"]).price.mean().unstack("year").round(1)
growth = {c: (yearly.loc[c, 2025] / yearly.loc[c, 2019]) ** (1 / 6) - 1 for c in yearly.index
          if pd.notna(yearly.loc[c].get(2019)) and pd.notna(yearly.loc[c].get(2025))}
print("average annual growth of the yearly mean price 2019 -> 2025 (all markets):")
print(pd.Series(growth).mul(100).round(1).astype(str).add(" %").to_string())
yearly[[y for y in yearly.columns if y >= 2015]]
"""),
    ("md", "## 6. Seasonality — calendar-month index (100 = that year's average; full years only)"),
    ("code", """
prof = []
for c, m in SERIES:
    p = A.seasonal_profile(clean_series(c, m))
    if len(p):
        prof.append(p.assign(commodity=c, market=m))
prof = pd.concat(prof, ignore_index=True) if prof else pd.DataFrame()
prof.to_csv(ctx.path("seasonal_profile.csv"), index=False)
heat = prof.groupby(["commodity", "month"]).index_mean.mean().unstack("month").round(0)
strength = (prof.groupby(["commodity", "market"]).index_mean.agg(lambda x: x.max() - x.min())).round(1).rename("peak_to_trough_index_points")
fig, ax = plt.subplots(figsize=(10, 1.2 + 0.32 * len(heat)))
im = ax.imshow(heat.to_numpy(), cmap="RdBu_r", vmin=60, vmax=140, aspect="auto")
ax.set_yticks(range(len(heat)), heat.index); ax.set_xticks(range(12), ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
for (i, k), v in np.ndenumerate(heat.to_numpy()):
    if not np.isnan(v): ax.text(k, i, int(v), ha="center", va="center", fontsize=7)
fig.colorbar(im, ax=ax, label="month index"); ax.set_title("Seasonal index by month (mean of the 3 markets)", loc="left")
fig.tight_layout(); fig.savefig(FIG / "seasonal_index_heatmap.png", dpi=110); plt.close(fig)
display(heat); strength.sort_values(ascending=False)
"""),
    ("md", "## 7. Volatility and stickiness"),
    ("code", """
vol = []
for c, m in SERIES:
    s = clean_series(c, m)
    d = s[s.index >= "2019-01-01"]
    dl = np.log(d).diff()[d.index.to_series().diff().dt.days.eq(1)]           # consecutive days only
    wl = np.log(A.resample(s, "W").value).diff().dropna()
    vol.append({"commodity": c, "market": m, "share_days_unchanged": round(float((dl == 0).mean()), 3) if len(dl) else np.nan,
                "median_abs_daily_change_pct": round(float((np.exp(dl.abs()) - 1).median() * 100), 2) if len(dl) else np.nan,
                "p90_abs_daily_change_pct": round(float((np.exp(dl.abs()) - 1).quantile(0.9) * 100), 2) if len(dl) else np.nan,
                "median_abs_weekly_change_pct": round(float((np.exp(wl.abs()) - 1).median() * 100), 2) if len(wl) else np.nan})
vol = pd.DataFrame(vol); vol.to_csv(ctx.path("volatility.csv"), index=False); vol
"""),
    ("md", "## 8. Market behaviour — do the three cities move together?"),
    ("code", """
rows = []
for c in commodities:
    wk = pd.DataFrame({m.replace("_amis", ""): A.resample(clean_series(c, m), "W").value
                       for m in sorted(clean[clean.commodity == c].market.unique())})
    wk = wk[wk.index >= "2019-01-01"]
    if wk.shape[1] < 2:
        continue
    ret = np.log(wk).diff()
    for i, a in enumerate(wk.columns):
        for b in wk.columns[i + 1:]:
            both = wk[[a, b]].dropna()
            rows.append({"commodity": c, "pair": f"{a}-{b}", "weeks": len(both),
                         "corr_weekly_log_change": round(ret[a].corr(ret[b]), 3),
                         "median_price_ratio": round(float((both[a] / both[b]).median()), 3) if len(both) else np.nan})
mc = pd.DataFrame(rows); mc.to_csv(ctx.path("market_correlation.csv"), index=False); mc
"""),
    ("md", """
## 9. Weekly series definition check

Weeks end on Wednesday (`W-WED`). 2008-2018 has one Wednesday sample per week, 2019+ has up to 7 daily values. For one
weekly series across both eras, the weekly **mean** (2019+) must be close to the **Wednesday value**. Measured on 2019+:
"""),
    ("code", """
rows = []
for c, m in SERIES:
    s = clean_series(c, m); s = s[s.index >= "2019-01-01"]
    if s.empty: continue
    wk = A.resample(s, "W")
    wed = s[s.index.day_of_week == 2]
    both = pd.DataFrame({"mean": wk.value, "wed": wed}).dropna()
    if len(both):
        diff = (both["wed"] / both["mean"] - 1).abs() * 100
        rows.append({"commodity": c, "market": m, "weeks": len(both), "median_abs_diff_pct": round(float(diff.median()), 2),
                     "p90_abs_diff_pct": round(float(diff.quantile(0.9)), 2)})
wdc = pd.DataFrame(rows); wdc.to_csv(ctx.path("weekly_definition_check.csv"), index=False); wdc
"""),
    ("md", """
## 10. How hard is each horizon? Naive-forecast errors (a yardstick, not a model)

Daily: next value = today's value, on the 2019+ calendar (h in days). Weekly: on the W-WED series since 2008
(h in weeks), plus the seasonal-naive (same week last year, lag 52). Evaluated on 2023-01-01 onwards so the
numbers describe the recent regime. Sprint 4 models must beat these.
"""),
    ("code", """
EVAL_FROM = "2023-01-01"
ne = []
for c, m in SERIES:
    s = clean_series(c, m)
    daily = s[s.index >= "2019-01-01"].asfreq("D")
    weekly = A.resample(s, "W").value
    for kind, ser, hs, lag in [("daily_naive", daily, [1, 7, 14, 28], None), ("weekly_naive", weekly, [1, 2, 4, 8, 12], None),
                               ("weekly_seasonal_naive_52", weekly, [1, 2, 4, 8, 12], 52)]:
        e = A.naive_errors(ser, hs, seasonal_lag=lag, since=EVAL_FROM)
        ne.append(e.assign(commodity=c, market=m, method=kind))
ne = pd.concat(ne, ignore_index=True); ne.to_csv(ctx.path("naive_errors.csv"), index=False)
piv = ne.pivot_table(index=["commodity", "method"], columns="horizon", values="mape", aggfunc="median").round(1)
piv
"""),
    ("md", """
## 11. Forecast eligibility (rule written before looking at model results)

A series is forecast in the MVP only if all hold: (a) last observation within **14 days** of the panel end;
(b) **≥ 300 weeks** with data since 2008 (enough for train + several walk-forward folds + yearly seasonality);
(c) **≥ 80 %** of weeks observed in the last 104 weeks.
"""),
    ("code", """
elig = cov[["commodity", "market", "weeks_with_obs", "days_since_last_obs", "last_date"]].copy()
recent = []
for c, m in SERIES:
    w = A.resample(clean_series(c, m), "W")
    tail = w[w.index > END - pd.Timedelta(weeks=104)]
    recent.append(round(float((tail.n_obs > 0).mean()), 3) if len(tail) else 0.0)
elig["share_weeks_last_104"] = recent
elig["fresh"] = elig.days_since_last_obs <= 14
elig["history_ok"] = elig.weeks_with_obs >= 300
elig["recent_ok"] = elig.share_weeks_last_104 >= 0.8
elig["eligible"] = elig.fresh & elig.history_ok & elig.recent_ok
elig.to_csv(ctx.path("forecast_eligibility.csv"), index=False)
print(f"{int(elig.eligible.sum())} of {len(elig)} series eligible")
elig.sort_values(["eligible", "commodity"], ascending=[False, True])
"""),
    ("md", "## 12. Run summary"),
    ("code", """
summary = {
    "data_sources_used": ["amis"],
    "input": {"panel": PANEL.relative_to(REPO_ROOT).as_posix() if PANEL.is_relative_to(REPO_ROOT) else PANEL.name,
              "panel_sha256": panel_sha256, "built_by_notebook04_run": nb04.get("run_id"),
              "rows": int(len(panel)), "observed": int(len(obs))},
    "observation_dates": [str(obs.price_date.min().date()), str(END.date())],
    "series": len(SERIES),
    "isolated_spikes": int(len(spikes)),
    "eligible_series": elig.loc[elig.eligible, ["commodity", "market"]].apply(lambda r: f"{r.commodity}@{r.market}", axis=1).tolist(),
    "weekly_definition_median_abs_diff_pct": float(wdc.median_abs_diff_pct.median()) if len(wdc) else None,
    "naive_mape_median_by_horizon": {k: {str(h): (None if pd.isna(v) else float(v)) for h, v in row.items()}
                                     for k, row in ne.groupby(["method", "horizon"]).mape.median().unstack().iterrows()},
    "figures": [str(p.name) for p in sorted(FIG.glob("*.png"))],
}
write_summary(ctx, summary); print(json.dumps(summary, indent=2, default=str))
"""),
]


def main() -> None:
    cells = [new_markdown_cell(src.strip()) if kind == "md" else new_code_cell(src.strip()) for kind, src in CELLS]
    path = OUT / "05_feature_engineering_and_eda.ipynb"
    nbformat.write(new_notebook(cells=cells, metadata=META), path)
    print("wrote", path.name, len(cells), "cells")


if __name__ == "__main__":
    main()
