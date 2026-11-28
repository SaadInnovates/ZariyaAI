"""Generates data-engineering notebooks 02-04 (outputs empty). Re-run after editing:
    uv run python notebooks/_build/build_de_notebooks.py
Kept in the repo so notebook code can be reviewed as plain Python diffs.
"""
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

OUT = Path(__file__).resolve().parents[1] / "data_engineering"
META = {"kernelspec": {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"},
        "language_info": {"name": "python"}}

SETUP = """
import json, logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from zariya_common.config.settings import get_settings
from zariya_common.utilities.notebook_runs import start_run, environment_info, write_summary
from zariya_common.utilities.notebook_db import django_setup, observations_frame, frame
from zariya_common.utilities.timeutils import today_pkt, PKT

pd.set_option("display.width", 200); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 200)
logging.basicConfig(level=logging.WARNING)
settings = get_settings()
ctx = start_run("{name}")
django_setup()
from django.db import connection
from apps.sources.models import RawFetch
print("Run id:", ctx.run_id, "| folder:", ctx.run_dir)
print("Started:", ctx.started_at.astimezone(PKT).strftime("%Y-%m-%d %H:%M PKT"), "| DB:", connection.vendor, connection.settings_dict["HOST"])
print(json.dumps(environment_info(), indent=2))
"""

PROVENANCE = """
# --- Data provenance (required in every notebook) ---------------------------------------
from apps.sources.models import RawFetch
prov = (frame(RawFetch.objects.filter(status="parsed"), "source__code", "fetched_at", "publication_date")
        .rename(columns={"source__code": "source"}))
prov_summary = prov.groupby("source").agg(raw_payloads=("fetched_at", "size"),
                                          collected_from=("fetched_at", "min"), collected_to=("fetched_at", "max"),
                                          observation_dates_from=("publication_date", "min"),
                                          observation_dates_to=("publication_date", "max"))
prov_summary
"""


def nb(name, cells):
    out = []
    for kind, src in cells:
        out.append(new_markdown_cell(src.strip()) if kind == "md" else new_code_cell(src.strip()))
    nbformat.write(new_notebook(cells=out, metadata=META), OUT / f"{name}.ipynb")
    print("wrote", name, len(out), "cells")


# ===================================================================== 02
nb("02_historical_data_ingestion", [
    ("md", """
# 02 — Historical data ingestion (backfill review)

**Sprint 2 · Purpose:** document what the historical backfill actually collected — runs, raw copies,
record counts, date coverage and gaps — straight from the database and the raw zone.

The backfill itself runs as a resumable command (it takes hours and must not live inside a notebook):
`uv run python backend/django_core/manage.py ingest_amis --mode backfill --start 2019-01-01 --end 2026-11-26`.
This notebook only *inspects* results (optionally it runs a short incremental update — off by default).

| | |
|---|---|
| **Inputs** | PostgreSQL (`docker compose up -d db`), raw zone `data/raw/` |
| **Outputs** | `artifacts/notebook_runs/02_historical_data_ingestion/<run_id>/` (CSV summaries, figure, run_summary.json) |
| **Runtime** | < 1 minute (no network unless `RUN_INCREMENTAL = True`) |
"""),
    ("code", SETUP.replace("{name}", "02_historical_data_ingestion")),
    ("code", """
RUN_INCREMENTAL = False      # True = fetch the last 3 days from AMIS first (~1 minute, polite)
TODAY = today_pkt()
if RUN_INCREMENTAL:
    from django.core.management import call_command
    call_command("ingest_amis", mode="incremental")
"""),
    ("md", "## 1. Ingestion runs"),
    ("code", """
from apps.ingestion.models import IngestionRun, IngestionIssue
runs = frame(IngestionRun.objects.all(), "id", "job_name", "source__code", "mode", "status", "started_at", "finished_at",
             "rows_inserted", "rows_updated", "rows_unchanged", "rows_rejected", "parameters", "error_summary")
runs["pages"] = runs.parameters.map(lambda p: (p or {}).get("pages"))
runs["pages_skipped"] = runs.parameters.map(lambda p: (p or {}).get("pages_skipped"))
runs["pages_failed"] = runs.parameters.map(lambda p: (p or {}).get("pages_failed"))
runs["pages_empty"] = runs.parameters.map(lambda p: (p or {}).get("pages_empty"))
runs.drop(columns=["parameters"]).to_csv(ctx.path("ingestion_runs.csv"), index=False)
runs.drop(columns=["parameters", "error_summary"])
"""),
    ("md", "## 2. Raw zone inventory (immutable source copies)"),
    ("code", """
raw = frame(RawFetch.objects.all(), "source__code", "status", "byte_size", "fetched_at", "file_path")
disk = {}
for src in raw.source__code.unique():
    files = list((settings.raw_dir / src).rglob("*.gz")) + [p for p in (settings.raw_dir / src).rglob("*") if p.suffix in (".html", ".xlsx", ".json")]
    disk[src] = sum(p.stat().st_size for p in files) / 1e6
inventory = raw.groupby(["source__code", "status"]).agg(payloads=("byte_size", "size"), uncompressed_mb=("byte_size", lambda s: round(s.sum() / 1e6, 1)),
                                                     first_fetch=("fetched_at", "min"), last_fetch=("fetched_at", "max")).reset_index()
inventory["stored_mb_on_disk_for_source"] = inventory.source__code.map(lambda s: round(disk.get(s, 0), 1))
inventory.to_csv(ctx.path("raw_inventory.csv"), index=False); inventory
"""),
    ("md", "## 3. AMIS backfill coverage: which (market, date) pages were collected"),
    ("code", """
amis_pages = frame(RawFetch.objects.filter(source__code="amis"), "request_meta", "status")
amis_pages["entity_id"] = amis_pages.request_meta.map(lambda m: m.get("entity_id"))
amis_pages["date"] = pd.to_datetime(amis_pages.request_meta.map(lambda m: m.get("requested_date")))
amis_pages = amis_pages.dropna(subset=["date"])
from apps.catalog.models import MarketAlias
ent = {int(a.external_id): a.market.code for a in MarketAlias.objects.filter(source__code="amis").select_related("market")}
amis_pages["market"] = amis_pages.entity_id.map(ent)
pages_by_year = (amis_pages.assign(year=amis_pages.date.dt.year).groupby(["market", "year", "status"]).size()
                 .unstack(["status"]).fillna(0).astype(int))
pages_by_year.to_csv(ctx.path("amis_pages_by_year.csv")); pages_by_year.tail(30)
"""),
    ("md", "## 4. Observations per series and date coverage\n`coverage` = observed dates ÷ calendar days between the first and last observation. Gaps are **not** filled."),
    ("code", """
obs = observations_frame()
series = (obs.groupby(["source", "price_type", "commodity", "market"])
          .agg(n=("price_date", "size"), first=("price_date", "min"), last=("price_date", "max"),
               suspect=("quality_status", lambda s: int((s == "suspect").sum()))).reset_index())
series["calendar_days"] = (series["last"] - series["first"]).dt.days + 1
series["coverage"] = (series.n / series.calendar_days).round(3)
series.to_csv(ctx.path("series_coverage.csv"), index=False)
series.sort_values(["source", "commodity", "market"])
"""),
    ("code", """
def longest_gaps(g, k=3):
    d = g.sort_values().diff().dt.days.dropna()
    idx = d.nlargest(k).index
    return [(str(g.loc[i - 1].date()) if (i - 1) in g.index else None, int(d.loc[i])) for i in idx]

amis_obs = obs[obs.source == "amis"]
gaps = (amis_obs.groupby(["commodity", "market"]).price_date
        .apply(lambda s: longest_gaps(s.reset_index(drop=True))).rename("longest_gaps_(start, days)"))
gaps.to_csv(ctx.path("amis_longest_gaps.csv")); gaps
"""),
    ("code", """
fig, ax = plt.subplots(figsize=(11, 4))
daily = amis_obs.groupby([amis_obs.price_date.dt.to_period("M"), "market"]).size().unstack("market")
daily.plot(ax=ax)
ax.set_title("AMIS observations per month (target commodities), by market"); ax.set_ylabel("observations"); ax.set_xlabel("")
fig.tight_layout(); fig.savefig(ctx.path("amis_observations_per_month.png"), dpi=120); plt.show()
"""),
    ("md", "## 5. Issues recorded during ingestion"),
    ("code", """
issues = frame(IngestionIssue.objects.all(), "code", "run_id")
issue_summary = issues.groupby("code").size().sort_values(ascending=False).rename("count")
issue_summary.to_csv(ctx.path("issue_summary.csv")); issue_summary
"""),
    ("md", "## 6. Provenance and run summary"),
    ("code", PROVENANCE),
    ("code", """
summary = {
    "data_sources_used": sorted(obs.source.unique().tolist()),
    "observations_total": int(len(obs)),
    "observation_dates": {s: [str(g.price_date.min().date()), str(g.price_date.max().date())] for s, g in obs.groupby("source")},
    "collected_at_utc_range": [str(prov.fetched_at.min()), str(prov.fetched_at.max())],
    "amis_pages_parsed": int((amis_pages.status == "parsed").sum()),
    "amis_pages_failed": int((amis_pages.status == "failed").sum()),
    "series": int(len(series)),
    "backfill_complete_for_phase_A": bool(((amis_pages.status == "parsed") & (amis_pages.date >= "2019-01-01")).sum() >= 3 * ((pd.Timestamp("2026-11-26") - pd.Timestamp("2019-01-01")).days + 1)),
}
print(json.dumps(summary, indent=2, default=str)); write_summary(ctx, summary)
"""),
])

# ===================================================================== 03
nb("03_data_quality_profiling", [
    ("md", """
# 03 — Data quality profiling

**Sprint 2 · Purpose:** measure the quality of what is in the database — missing values, duplicates, unit and
name consistency, validation flags, suspicious jumps and missing dates — and write a data quality report.
Nothing is changed or filled here.

| | |
|---|---|
| **Inputs** | PostgreSQL observations + ingestion issues |
| **Outputs** | `artifacts/notebook_runs/03_data_quality_profiling/<run_id>/data_quality_report.md` + CSVs + figure |
| **Runtime** | < 1 minute |
"""),
    ("code", SETUP.replace("{name}", "03_data_quality_profiling")),
    ("code", """
JUMP_Z = 5.0          # robust z-score threshold on day-over-day log change (median/MAD per series)
obs = observations_frame()
print(len(obs), "observations |", obs.source.value_counts().to_dict())
"""),
    ("md", "## 1. Missing values per column (by source)"),
    ("code", """
cols = ["min_price", "max_price", "avg_price", "fqp_price", "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]
missing = obs.groupby("source")[cols].apply(lambda g: g.isna().mean().round(3)).T
missing.to_csv(ctx.path("missing_by_column.csv")); missing
"""),
    ("md", "Expected structure: AMIS publishes min/max/FQP (no average); PBS publishes min/avg/max (no FQP). Other missing values need explanation."),
    ("md", "## 2. Duplicates on the natural key (must be zero — enforced by a database constraint)"),
    ("code", """
key = ["source", "commodity", "market", "price_type", "price_date", "unit_std"]
dups = obs[obs.duplicated(key, keep=False)]
print("duplicate natural keys:", len(dups))
assert dups.empty, "natural-key duplicates found - investigate before continuing"
"""),
    ("md", "## 3. Validation status and flags"),
    ("code", """
status = obs.groupby(["source", "quality_status"]).size().unstack(fill_value=0)
flags = obs.explode("quality_flags").dropna(subset=["quality_flags"]).groupby(["source", "quality_flags"]).size().rename("rows")
from apps.ingestion.models import IngestionIssue
rejected = frame(IngestionIssue.objects.exclude(code__startswith="unmapped"), "code").value_counts().rename("issues")
status.to_csv(ctx.path("quality_status.csv")); flags.to_csv(ctx.path("quality_flags.csv"))
display(status); display(flags); rejected
"""),
    ("md", "## 4. Units and names"),
    ("code", """
units = obs.groupby(["source", "commodity"]).agg(unit_original=("unit_original", lambda s: sorted(s.unique())),
                                                 unit_std=("unit_std", lambda s: sorted(s.unique()))).reset_index()
units["consistent"] = units.unit_original.map(len) == 1
units.to_csv(ctx.path("units_per_commodity.csv"), index=False); units
"""),
    ("code", """
unmapped = frame(IngestionIssue.objects.filter(code__startswith="unmapped"), "code", "raw_values")
unmapped["name"] = unmapped.raw_values.map(lambda v: v.get("name"))
unmapped["pages"] = unmapped.raw_values.map(lambda v: int(v.get("pages", 0)))
unmapped_names = unmapped.groupby(["code", "name"]).pages.sum().sort_values(ascending=False)
unmapped_names.to_csv(ctx.path("unmapped_names.csv"))
print("Names seen in sources but not in the active catalog (loaded only if an alias is added):", len(unmapped_names))
unmapped_names.head(30)
"""),
    ("md", "## 5. Price ranges and suspicious jumps (flag only — no values changed)"),
    ("code", """
w = obs[(obs.quality_status != "invalid")].copy()
w["price"] = w.fqp_price_std.fillna(w.avg_price_std)
ranges = w.groupby(["source", "commodity", "unit_std"]).price.describe(percentiles=[.01, .5, .99]).round(1)
ranges.to_csv(ctx.path("price_ranges.csv")); ranges
"""),
    ("code", """
import numpy as np
w = w.sort_values("price_date")
w["logret"] = w.groupby(["source", "commodity", "market", "price_type"]).price.transform(lambda s: np.log(s).diff())
def robust_z(s):
    med = s.median(); mad = (s - med).abs().median()
    return (s - med) / (1.4826 * mad) if mad and mad > 0 else s * 0
w["jump_z"] = w.groupby(["source", "commodity", "market", "price_type"]).logret.transform(robust_z)
jumps = w[w.jump_z.abs() > JUMP_Z][["source", "commodity", "market", "price_date", "price", "logret", "jump_z", "raw_sha256"]]
jumps = jumps.sort_values("jump_z", key=abs, ascending=False)
jumps.to_csv(ctx.path("suspicious_jumps.csv"), index=False)
print(f"{len(jumps)} day-over-day moves with |robust z| > {JUMP_Z} ({len(jumps) / max(len(w), 1):.2%} of rows) - review, do not delete:")
jumps.head(20)
"""),
    ("md", "## 6. Missing dates (share of calendar days observed, per series and year)"),
    ("code", """
a = w[w.source == "amis"].assign(year=lambda d: d.price_date.dt.year)
import calendar
days_in_year = pd.Series({y: (366 if calendar.isleap(y) else 365) for y in sorted(a.year.unique())})
cov = (a.groupby(["commodity", "market", "year"]).price_date.nunique().unstack("year")
       .div(days_in_year, axis=1).round(2))
cov.to_csv(ctx.path("amis_daily_coverage_by_year.csv"))
fig, ax = plt.subplots(figsize=(12, max(4, 0.3 * len(cov))))
im = ax.imshow(cov.fillna(0).values, aspect="auto", vmin=0, vmax=1, cmap="viridis")
ax.set_yticks(range(len(cov))); ax.set_yticklabels([f"{c} @ {m}" for c, m in cov.index], fontsize=8)
ax.set_xticks(range(len(cov.columns))); ax.set_xticklabels(cov.columns)
fig.colorbar(im, ax=ax, label="share of days with a price"); ax.set_title("AMIS daily coverage by year")
fig.tight_layout(); fig.savefig(ctx.path("amis_daily_coverage_by_year.png"), dpi=120); plt.show()
cov
"""),
    ("md", "## 7. Data quality report"),
    ("code", PROVENANCE),
    ("code", """
def tbl(x):
    return "```\\n" + x.to_string() + "\\n```"
lines = [f"# Data quality report — run {ctx.run_id}", "",
         f"Generated {ctx.started_at.astimezone(PKT):%Y-%m-%d %H:%M PKT}. Observations: {len(obs):,}.", "",
         "## Provenance", tbl(prov_summary), "",
         "## Validation status", tbl(status), "",
         "## Missing values (share of rows)", tbl(missing), "",
         f"## Natural-key duplicates: {len(dups)}", "",
         f"## Suspicious jumps (|robust z| > {JUMP_Z}): {len(jumps)} rows — listed in suspicious_jumps.csv (flag only)", "",
         f"## Unmapped source names: {len(unmapped_names)} (top 15)", tbl(unmapped_names.head(15).to_frame()), "",
         "## AMIS daily coverage by year", tbl(cov)]
report = ctx.path("data_quality_report.md"); report.write_text("\\n".join(lines), encoding="utf-8")
summary = {"data_sources_used": sorted(obs.source.unique().tolist()), "observations": int(len(obs)),
           "observation_dates": {s: [str(g.price_date.min().date()), str(g.price_date.max().date())] for s, g in obs.groupby("source")},
           "collected_at_utc_range": [str(prov.fetched_at.min()), str(prov.fetched_at.max())],
           "duplicates": int(len(dups)), "suspicious_jumps": int(len(jumps)),
           "quality_status": status.to_dict(), "unmapped_names": int(len(unmapped_names))}
write_summary(ctx, summary); print("Report:", report)
"""),
])

# ===================================================================== 04
nb("04_cleaning_and_normalization", [
    ("md", """
# 04 — Cleaning and normalisation

**Sprint 2 · Purpose:** produce the analysis-ready datasets used by EDA and forecasting, and the shared input
for the PySpark comparison (notebook 06).

Rules: wholesale (AMIS) and retail (PBS) stay separate; prices in PKR/kg where a valid conversion exists;
**missing dates stay missing** (a regular calendar is built with an `observed` flag — no prices are invented);
invalid rows are never used; suspect rows are kept with their flag (`EXCLUDE_SUSPECT` switch).

| | |
|---|---|
| **Inputs** | PostgreSQL observations; raw zone (for the PySpark sample input) |
| **Outputs** | `data/processed/amis_wholesale_daily.parquet`, `data/processed/pbs_retail_weekly.parquet`, `data/interim/spark_sample/*` (+ run folder summaries) |
| **Runtime** | 1–3 minutes (re-parses one year of raw AMIS pages for the PySpark sample) |
"""),
    ("code", SETUP.replace("{name}", "04_cleaning_and_normalization")),
    ("code", """
EXCLUDE_SUSPECT = False
SPARK_SAMPLE_DAYS = 365            # raw AMIS pages re-parsed into the shared Pandas/PySpark input
PROCESSED = settings.data_dir / "processed"; PROCESSED.mkdir(parents=True, exist_ok=True)
SPARK_DIR = settings.data_dir / "interim" / "spark_sample"; SPARK_DIR.mkdir(parents=True, exist_ok=True)
obs = observations_frame()
keep = obs.quality_status.isin(["valid"] if EXCLUDE_SUSPECT else ["valid", "suspect"])
clean = obs[keep].copy()
print(f"{len(obs)} observations -> {len(clean)} used ({(~keep).sum()} excluded)")
"""),
    ("md", "## 1. AMIS wholesale daily panel (regular calendar, gaps marked, not filled)\nTarget price = **FQP in PKR/kg** as published; `mid_price_std` = (min+max)/2 is a *derived* convenience column."),
    ("code", """
w = clean[(clean.source == "amis") & (clean.price_type == "wholesale")].copy()
w["mid_price_std"] = (w.min_price_std + w.max_price_std) / 2
cols = ["commodity", "market", "city", "price_date", "min_price_std", "max_price_std", "fqp_price_std", "mid_price_std",
        "unit_std", "quality_status", "revision", "raw_sha256"]
w = w[cols]
panels = []
for (c, m), g in w.groupby(["commodity", "market"]):
    idx = pd.date_range(g.price_date.min(), g.price_date.max(), freq="D")
    p = g.set_index("price_date").reindex(idx)
    p.index.name = "price_date"
    p["commodity"], p["market"], p["city"] = c, m, g.city.iloc[0]
    p["unit_std"] = g.unit_std.iloc[0]
    p["observed"] = p.fqp_price_std.notna() | p.min_price_std.notna()
    panels.append(p.reset_index())
daily = pd.concat(panels, ignore_index=True)[["commodity", "market", "city", "price_date", "observed"] + cols[4:]]
assert not daily.duplicated(["commodity", "market", "price_date"]).any()
assert (daily.loc[~daily.observed, ["fqp_price_std", "min_price_std", "max_price_std"]].isna().all(axis=None)), "gap rows must have no prices"
out_daily = PROCESSED / "amis_wholesale_daily.parquet"; daily.to_parquet(out_daily, index=False)
coverage = daily.groupby(["commodity", "market"]).agg(days=("observed", "size"), observed=("observed", "sum"))
coverage["share_observed"] = (coverage.observed / coverage.days).round(3)
coverage.to_csv(ctx.path("panel_coverage.csv")); print("wrote", out_daily, daily.shape); coverage
"""),
    ("md", "## 2. PBS retail weekly table"),
    ("code", """
r = clean[(clean.source == "pbs") & (clean.price_type == "retail")][
    ["commodity", "market", "city", "price_date", "unit_std", "min_price_std", "avg_price_std", "max_price_std", "quality_status", "raw_sha256"]]
out_pbs = PROCESSED / "pbs_retail_weekly.parquet"; r.to_parquet(out_pbs, index=False)
print("wrote", out_pbs, r.shape, "| weeks:", sorted(r.price_date.dt.date.unique()))
r.pivot_table(index="commodity", columns="city", values="avg_price_std", aggfunc="last")
"""),
    ("md", """
## 3. Shared input for the PySpark experiment (notebook 06)
Raw AMIS pages for the last `SPARK_SAMPLE_DAYS` are re-parsed into the **interim** schema (exactly what the
Pandas pipeline consumes), plus the catalog lookup tables as CSV. The Pandas pipeline output on that same input
is written next to it, so notebook 06 can compare row-for-row.
"""),
    ("code", """
from pipelines.ingestion.raw_store import RawStore
from pipelines.ingestion.sources import amis
from pipelines.processing.transform import amis_city_view_to_interim
from pipelines.processing.standardize import standardize
from pipelines.processing.validate import validate
from pipelines.processing.dedup import deduplicate
from apps.catalog.services import build_catalog
from apps.catalog.models import MarketAlias, CommodityAlias, UnitAlias, Unit

store = RawStore()
since = (today_pkt() - timedelta(days=SPARK_SAMPLE_DAYS)).isoformat()
alias_by_entity = {int(a.external_id): a.alias for a in MarketAlias.objects.filter(source__code="amis")}
pages = RawFetch.objects.filter(source__code="amis", status="parsed", request_meta__requested_date__gte=since)
parts = []
for rf in pages.iterator():
    rec = store.find_by_hash("amis", rf.sha256)
    d = date.fromisoformat(rf.request_meta["requested_date"])
    _, grid = amis.parse_price_grid(store.read_bytes(rec).decode("utf-8"), expected_date=d)
    inter, _ = amis_city_view_to_interim(grid, price_date=d, market_raw=alias_by_entity[rf.request_meta["entity_id"]],
                                         raw_sha256=rf.sha256, fetched_at=rf.fetched_at)
    parts.append(inter)
interim = pd.concat(parts, ignore_index=True)
interim["price_date"] = pd.to_datetime(interim.price_date)
interim.to_parquet(SPARK_DIR / "amis_interim.parquet", index=False)

frame(CommodityAlias.objects.filter(commodity__is_active=True), "source__code", "alias", "commodity__code").to_csv(SPARK_DIR / "commodity_aliases.csv", index=False)
frame(MarketAlias.objects.filter(market__is_active=True), "source__code", "alias", "market__code", "market__city__code").to_csv(SPARK_DIR / "market_aliases.csv", index=False)
frame(UnitAlias.objects.all(), "source__code", "alias", "unit__code").to_csv(SPARK_DIR / "unit_aliases.csv", index=False)
frame(Unit.objects.all(), "code", "dimension", "kg_per_unit").to_csv(SPARK_DIR / "units.csv", index=False)

import time
t0 = time.perf_counter()
std, unmapped = standardize(interim.assign(price_date=interim.price_date.dt.date), build_catalog())
checked = validate(std, today=today_pkt())
pandas_out, _ = deduplicate(checked[checked.quality_status != "invalid"])
pandas_seconds = time.perf_counter() - t0
pandas_out = pandas_out.assign(price_date=pd.to_datetime(pandas_out.price_date), quality_flags=pandas_out.quality_flags.map(",".join))
pandas_out.to_parquet(SPARK_DIR / "pandas_output.parquet", index=False)
meta = {"pages": pages.count(), "interim_rows": len(interim), "unmapped_rows": len(unmapped), "pandas_output_rows": len(pandas_out),
        "pandas_pipeline_seconds": round(pandas_seconds, 3), "since": since}
(SPARK_DIR / "sample_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8"); meta
"""),
    ("md", "## 4. Provenance and run summary"),
    ("code", PROVENANCE),
    ("code", """
summary = {"data_sources_used": ["amis", "pbs"],
           "observation_dates": {"amis": [str(daily.price_date.min().date()), str(daily.price_date.max().date())],
                                 "pbs": [str(r.price_date.min().date()), str(r.price_date.max().date())] if len(r) else None},
           "collected_at_utc_range": [str(prov.fetched_at.min()), str(prov.fetched_at.max())],
           "excluded_rows": int((~keep).sum()), "exclude_suspect": EXCLUDE_SUSPECT,
           "outputs": {"amis_daily": str(out_daily), "pbs_weekly": str(out_pbs), "spark_sample": str(SPARK_DIR)},
           "amis_panel_rows": int(len(daily)), "amis_panel_observed": int(daily.observed.sum()), "spark_sample": meta}
write_summary(ctx, summary); print(json.dumps(summary, indent=2, default=str))
"""),
])
