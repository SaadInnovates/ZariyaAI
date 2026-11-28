"""Generates notebooks/data_engineering/06_pyspark_etl_experiment.ipynb (outputs empty).
    uv run python notebooks/_build/build_pyspark_notebook.py
"""
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

OUT = Path(__file__).resolve().parents[1] / "data_engineering" / "06_pyspark_etl_experiment.ipynb"
C = []
md = lambda s: C.append(new_markdown_cell(s.strip()))
code = lambda s: C.append(new_code_cell(s.strip()))

md("""
# 06 — PySpark ETL experiment (local mode)

**Sprint 2 · Purpose:** re-implement the production Pandas transformations in PySpark on the **same input**,
check that both produce the same validated output, and measure runtime/memory on this machine — to decide
(per `docs/PYSPARK_ETL_DECISION.md`) whether production Spark is justified. Spark runs in **local mode**
(your CPU cores act as workers); no cluster.

| | |
|---|---|
| **Inputs** | `data/interim/spark_sample/` written by notebook 04 (AMIS interim rows, catalog lookup CSVs, Pandas output) |
| **Outputs** | `data/processed/spark/*.parquet` (if Spark can write on Windows), comparison + timing tables in the run folder |
| **Prerequisites** | `uv sync --group spark` (PySpark 4.3); Java 17/21/25 with `JAVA_HOME` set; run notebook 04 first |
| **Run** | `uv run --group spark python scripts/run_notebook.py notebooks/data_engineering/06_pyspark_etl_experiment.ipynb` |
| **Runtime** | 2–5 minutes |

Timings describe *this dataset on this machine only*. Spark pays a start-up and coordination cost, so on small
data Pandas is expected to be faster — that is not a general statement about Spark.
""")

code("""
import json, os, sys, time, statistics, platform, subprocess
from datetime import date
import pandas as pd, numpy as np, psutil

from zariya_common.config.settings import get_settings
from zariya_common.utilities.notebook_runs import start_run, environment_info, write_summary
from zariya_common.utilities.timeutils import PKT
from pipelines.processing.catalog import Catalog
from pipelines.processing.standardize import standardize
from pipelines.processing.validate import validate
from pipelines.processing.dedup import deduplicate, NATURAL_KEY

settings = get_settings()
ctx = start_run("06_pyspark_etl_experiment")
SAMPLE = settings.data_dir / "interim" / "spark_sample"
SPARK_OUT = settings.data_dir / "processed" / "spark"
REPEATS = 5
meta = json.loads((SAMPLE / "sample_meta.json").read_text())
TODAY = date.today()
print("Run:", ctx.run_id, "| input:", SAMPLE, "|", meta)
# Spark needs a full JDK 17/21/25 (Android Studio's JBR lacks the jdk.incubator.vector module Spark 4.x loads).
# SPARK_JAVA_HOME in .env points this notebook at that JDK without changing the system JAVA_HOME.
if os.environ.get("SPARK_JAVA_HOME"):
    os.environ["JAVA_HOME"] = os.environ["SPARK_JAVA_HOME"]
    os.environ["PATH"] = os.path.join(os.environ["JAVA_HOME"], "bin") + os.pathsep + os.environ["PATH"]
java = subprocess.run([os.path.join(os.environ.get("JAVA_HOME", ""), "bin", "java"), "-version"], capture_output=True, text=True)
mods = subprocess.run([os.path.join(os.environ.get("JAVA_HOME", ""), "bin", "java"), "--list-modules"], capture_output=True, text=True).stdout
print("jdk.incubator.vector available:", "jdk.incubator.vector" in mods)
print("JAVA_HOME:", os.environ.get("JAVA_HOME")); print((java.stderr or java.stdout).splitlines()[0])
print("HADOOP_HOME:", os.environ.get("HADOOP_HOME"))
print(json.dumps(environment_info(("pandas", "pyspark", "pyarrow", "numpy")), indent=2))
""")

md("## 1. Shared input (identical for both engines)")
code("""
interim = pd.read_parquet(SAMPLE / "amis_interim.parquet")
pandas_reference = pd.read_parquet(SAMPLE / "pandas_output.parquet")
ca = pd.read_csv(SAMPLE / "commodity_aliases.csv", keep_default_na=False)
ma = pd.read_csv(SAMPLE / "market_aliases.csv", keep_default_na=False)
ua = pd.read_csv(SAMPLE / "unit_aliases.csv", keep_default_na=False)
units = pd.read_csv(SAMPLE / "units.csv", keep_default_na=False)
units["kg_per_unit"] = pd.to_numeric(units.kg_per_unit, errors="coerce")
print("interim rows:", len(interim), "| price dates:", interim.price_date.min().date(), "->", interim.price_date.max().date(),
      "| raw payloads:", interim.raw_sha256.nunique())
catalog = Catalog(
    units=[{"code": r.code, "dimension": r.dimension, "kg_per_unit": None if pd.isna(r.kg_per_unit) else float(r.kg_per_unit)} for r in units.itertuples()],
    unit_aliases=[{"source": r.source__code, "alias": r.alias, "unit": r.unit__code} for r in ua.itertuples()],
    commodities=[{"code": c} for c in ca.commodity__code.unique()],
    commodity_aliases=[{"source": r.source__code or None, "alias": r.alias, "commodity": r.commodity__code} for r in ca.itertuples()],
    markets=[{"code": r.market__code, "city": r.market__city__code} for r in ma.drop_duplicates("market__code").itertuples()],
    market_aliases=[{"source": r.source__code, "alias": r.alias, "market": r.market__code} for r in ma.itertuples()],
)
""")

md("## 2. Pandas pipeline (production code) — timed on this input")
code("""
def run_pandas():
    std, _ = standardize(interim.assign(price_date=interim.price_date.dt.date), catalog)
    checked = validate(std, today=TODAY)
    out, _ = deduplicate(checked[checked.quality_status != "invalid"])
    return out

proc = psutil.Process()
rss0 = proc.memory_info().rss
pandas_times = []
for _ in range(REPEATS):
    t = time.perf_counter(); pandas_out = run_pandas(); pandas_times.append(time.perf_counter() - t)
pandas_rss_mb = (proc.memory_info().rss - rss0) / 1e6
pandas_out = pandas_out.assign(price_date=pd.to_datetime(pandas_out.price_date))
print(f"Pandas: {len(pandas_out)} rows | median {statistics.median(pandas_times):.3f}s over {REPEATS} runs")
""")

md("## 3. Start a local SparkSession (start-up time measured separately)")
code("""
os.environ["PYSPARK_PYTHON"] = sys.executable          # Spark workers must use this same Python
os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
from pyspark.sql import SparkSession, functions as F, Window, types as T
t = time.perf_counter()
spark = (SparkSession.builder.master("local[*]").appName("zariya-etl-experiment")
         .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "2g"))
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "8")
         .config("spark.ui.showConsoleProgress", "false")
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")
spark_startup_s = time.perf_counter() - t
print(f"Spark {spark.version} started in {spark_startup_s:.1f}s | master={spark.sparkContext.master} | cores={os.cpu_count()}")
""")

md("## 4. PySpark DataFrames and schemas")
code("""
pdf = interim.copy()
for c in ["min_price", "max_price", "avg_price", "fqp_price"]:      # all-None columns need an explicit type
    pdf[c] = pd.to_numeric(pdf[c], errors="coerce").astype("float64")
pdf["quantity_raw"] = pdf.quantity_raw.astype("string")
pdf["publication_date"] = pdf.publication_date.astype("string")
sdf = spark.createDataFrame(pdf)
sdf.printSchema()
ca_s, ma_s, ua_s, units_s = (spark.createDataFrame(x) for x in (ca, ma, ua, units))
print("rows:", sdf.count())
""")

md("""
## 5. The same transformations in PySpark
Type casting · name normalisation · alias joins (source-specific alias wins over a generic one) · unit conversion
to PKR/kg · the 7 validation rules · natural-key deduplication keeping the latest fetch.
""")
code("""
norm = lambda c: F.lower(F.trim(F.regexp_replace(c, r"\\s+", " ")))
PRICES = ["min_price", "max_price", "avg_price", "fqp_price"]

def spark_pipeline(df):
    df = df.withColumn("price_date", F.to_date("price_date"))
    for c in PRICES:
        df = df.withColumn(c, F.col(c).cast("double"))
    df = df.withColumn("c_key", norm("commodity_raw")).withColumn("m_key", norm("market_raw")).withColumn("u_key", norm("unit_raw"))
    cas = ca_s.select(F.col("source__code").alias("a_src"), norm("alias").alias("a_key"), F.col("commodity__code").alias("a_code"))
    specific = cas.where(F.col("a_src") != "")
    generic = cas.where(F.col("a_src") == "").select(F.col("a_key").alias("g_key"), F.col("a_code").alias("g_code"))
    df = (df.join(specific, (df.source == specific.a_src) & (df.c_key == specific.a_key), "left")
            .join(generic, df.c_key == generic.g_key, "left")
            .withColumn("commodity_code", F.coalesce("a_code", "g_code")).drop("a_src", "a_key", "a_code", "g_key", "g_code"))
    mas = ma_s.select(F.col("source__code").alias("m_src"), norm("alias").alias("mk"), F.col("market__code").alias("market_code"),
                      F.col("market__city__code").alias("city_code"))
    df = df.join(mas, (df.source == mas.m_src) & (df.m_key == mas.mk), "left").drop("m_src", "mk")
    uas = ua_s.select(F.col("source__code").alias("u_src"), norm("alias").alias("uk"), F.col("unit__code").alias("unit_code"))
    df = df.join(uas, (df.source == uas.u_src) & (df.u_key == uas.uk), "left").drop("u_src", "uk")
    mapped = df.where(F.col("commodity_code").isNotNull() & F.col("market_code").isNotNull() & F.col("unit_code").isNotNull())
    us = units_s.select(F.col("code").alias("unit_code"), "dimension", F.col("kg_per_unit").cast("double"))
    mapped = mapped.join(us, "unit_code", "left")
    factor = F.when((F.col("dimension") == "mass") & (F.col("kg_per_unit") > 0), 1.0 / F.col("kg_per_unit"))
    mapped = mapped.withColumn("unit_std_code", F.when(factor.isNotNull(), F.lit("pkr_per_kg")).otherwise(F.col("unit_code")))
    for c in PRICES:
        mapped = mapped.withColumn(f"{c}_std", F.when(factor.isNotNull(), F.round(F.col(c) * factor, 4)).otherwise(F.col(c)))
    # ---- validation (mirrors pipelines/processing/validate.py)
    present = [F.col(c) for c in PRICES]
    any_price = F.greatest(*[F.col(c).isNotNull().cast("int") for c in PRICES]) == 1
    all_zero = any_price & F.expr(" AND ".join(f"({c} IS NULL OR {c} = 0)" for c in PRICES))
    nonpos = any_price & ~all_zero & F.expr(" OR ".join(f"({c} IS NOT NULL AND {c} <= 0)" for c in PRICES))
    lohi = F.col("min_price").isNotNull() & F.col("max_price").isNotNull() & (F.col("min_price") > 0) & (F.col("max_price") > 0)
    min_gt_max = lohi & (F.col("min_price") > F.col("max_price"))
    def outside(c):
        return F.col(c).isNotNull() & (F.col(c) > 0) & ((F.col(c) < F.col("min_price") * 0.99) | (F.col(c) > F.col("max_price") * 1.01))
    ref_out = lohi & ~min_gt_max & (outside("avg_price") | outside("fqp_price"))
    wide = lohi & ~min_gt_max & (F.col("max_price") / F.col("min_price") > 3.0)
    missing_key = F.col("price_date").isNull() | F.col("commodity_code").isNull() | F.col("market_code").isNull()
    future = ~missing_key & (F.col("price_date") > F.lit(TODAY.isoformat()).cast("date"))
    flags = F.array_compact(F.array(
        F.when(missing_key, "missing_key"), F.when(future, "future_date"), F.when(all_zero, "all_zero"),
        F.when(nonpos, "nonpositive_price"), F.when(min_gt_max, "min_gt_max"),
        F.when(ref_out, "ref_outside_range"), F.when(wide, "wide_range")))
    mapped = mapped.withColumn("quality_flags", flags)
    invalid = missing_key | future | all_zero | nonpos | min_gt_max
    mapped = mapped.withColumn("quality_status", F.when(invalid, "invalid").when(ref_out | wide, "suspect").otherwise("valid"))
    ok = mapped.where(F.col("quality_status") != "invalid")
    # ---- dedup: exact duplicates collapse; conflicts keep the latest fetch
    key = ["source", "commodity_code", "market_code", "price_type", "price_date", "unit_std_code"]
    w = Window.partitionBy(*key).orderBy(F.col("fetched_at_utc").desc())
    return ok.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")

spark_times = []
for _ in range(REPEATS):
    t = time.perf_counter(); spark_out = spark_pipeline(sdf).cache(); n_spark = spark_out.count(); spark_times.append(time.perf_counter() - t); spark_out.unpersist()
spark_out = spark_pipeline(sdf).cache(); spark_out.count()
print(f"PySpark: {n_spark} rows | median {statistics.median(spark_times):.3f}s over {REPEATS} runs (after warm-up of the first run included)")
""")

md("## 6. GroupBy aggregation and window functions")
code("""
series_w = Window.partitionBy("commodity_code", "market_code").orderBy("price_date")
enriched = (spark_out
            .withColumn("prev_fqp", F.lag("fqp_price_std").over(series_w))
            .withColumn("pct_change", F.round((F.col("fqp_price_std") / F.col("prev_fqp") - 1) * 100, 2))
            .withColumn("rolling7_mean", F.round(F.avg("fqp_price_std").over(series_w.rowsBetween(-6, 0)), 4)))
weekly = (spark_out.groupBy("commodity_code", "market_code", F.date_trunc("week", "price_date").alias("week"))
          .agg(F.count("*").alias("n"), F.round(F.avg("fqp_price_std"), 4).alias("mean_fqp"),
               F.min("min_price_std").alias("week_min"), F.max("max_price_std").alias("week_max")))
enriched.select("commodity_code", "market_code", "price_date", "fqp_price_std", "pct_change", "rolling7_mean").orderBy("commodity_code", "market_code", "price_date").show(8)
weekly.orderBy("commodity_code", "market_code", "week").show(8)
""")
code("""
# The same window/aggregation in Pandas for an equivalence check
p = pandas_out.sort_values("price_date").copy()
g = p.groupby(["commodity_code", "market_code"]).fqp_price_std
p["rolling7_mean"] = g.transform(lambda s: s.rolling(7, min_periods=1).mean()).round(4)
p["pct_change"] = (g.pct_change(fill_method=None) * 100).round(2)
s_en = enriched.select("commodity_code", "market_code", "price_date", "rolling7_mean", "pct_change").toPandas()
s_en["price_date"] = pd.to_datetime(s_en.price_date)
wcmp = p.merge(s_en, on=["commodity_code", "market_code", "price_date"], suffixes=("_pd", "_sp"))
window_max_diff = float(np.nanmax(np.abs(wcmp.rolling7_mean_pd - wcmp.rolling7_mean_sp)))
pct_max_diff = float(np.nanmax(np.abs(wcmp.pct_change_pd - wcmp.pct_change_sp))) if wcmp.pct_change_pd.notna().any() else 0.0
print("max |rolling7 diff| =", window_max_diff, "| max |pct_change diff| =", pct_max_diff)
""")

md("## 7. Write Parquet (Windows may need Hadoop helpers — the outcome is recorded either way)")
code("""
write_status = "not attempted"
try:
    SPARK_OUT.mkdir(parents=True, exist_ok=True)
    spark_out.drop("quality_flags").write.mode("overwrite").parquet(str(SPARK_OUT / "amis_standardized.parquet"))
    weekly.write.mode("overwrite").parquet(str(SPARK_OUT / "amis_weekly.parquet"))
    write_status = "ok"
except Exception as exc:
    write_status = f"failed: {type(exc).__name__}: {str(exc).splitlines()[0][:300]}"
print("Parquet write:", write_status)
""")

md("## 8. Correctness: PySpark vs Pandas on the same input")
code("""
cols = ["min_price_std", "max_price_std", "fqp_price_std", "avg_price_std"]
sp = spark_out.select("source", "commodity_code", "market_code", "price_type", "price_date", "unit_std_code",
                      *cols, "quality_status").toPandas()
sp["price_date"] = pd.to_datetime(sp.price_date)
key = ["source", "commodity_code", "market_code", "price_type", "price_date", "unit_std_code"]
m = pandas_out[key + cols + ["quality_status"]].merge(sp, on=key, how="outer", suffixes=("_pd", "_sp"), indicator=True)
only_pd, only_sp = int((m._merge == "left_only").sum()), int((m._merge == "right_only").sum())
both = m[m._merge == "both"]
diffs = {c: float(np.nanmax(np.abs(both[f"{c}_pd"] - both[f"{c}_sp"]))) if both[f"{c}_pd"].notna().any() else 0.0 for c in cols}
status_mismatch = int((both.quality_status_pd != both.quality_status_sp).sum())
ref_match = len(pandas_reference) == len(pandas_out)
comparison = {"pandas_rows": len(pandas_out), "spark_rows": len(sp), "only_in_pandas": only_pd, "only_in_spark": only_sp,
              "max_abs_value_diff": diffs, "quality_status_mismatches": status_mismatch,
              "window_rolling7_max_diff": window_max_diff, "window_pct_change_max_diff": pct_max_diff,
              "pandas_matches_notebook04_reference": ref_match}
equivalent = only_pd == 0 and only_sp == 0 and status_mismatch == 0 and max(diffs.values()) < 1e-6 and window_max_diff < 1e-6
comparison["equivalent"] = bool(equivalent)
pd.Series(comparison).to_frame("value").to_csv(ctx.path("pandas_vs_pyspark_comparison.csv"))
print(json.dumps(comparison, indent=2))
""")

md("## 9. Runtime and memory (this machine, this input)")
code("""
jvm = [c for c in proc.children(recursive=True) if "java" in c.name().lower()]
jvm_rss_mb = sum(c.memory_info().rss for c in jvm) / 1e6
timing = pd.DataFrame([
    {"engine": "pandas", "startup_s": 0.0, "median_pipeline_s": round(statistics.median(pandas_times), 3),
     "min_s": round(min(pandas_times), 3), "max_s": round(max(pandas_times), 3), "extra_memory_mb": round(pandas_rss_mb, 1)},
    {"engine": "pyspark local[*]", "startup_s": round(spark_startup_s, 1), "median_pipeline_s": round(statistics.median(spark_times), 3),
     "min_s": round(min(spark_times), 3), "max_s": round(max(spark_times), 3), "extra_memory_mb": round(jvm_rss_mb, 1)},
])
timing.to_csv(ctx.path("timing.csv"), index=False)
print(f"Input: {len(interim):,} interim rows. Memory: pandas = growth of this Python process; pyspark = JVM resident memory.")
timing
""")

md("## 10. Conclusion and run summary")
code("""
summary = {
    "data_sources_used": ["amis"],
    "observation_dates": [str(interim.price_date.min().date()), str(interim.price_date.max().date())],
    "collected_at_utc_range": [str(interim.fetched_at_utc.min()), str(interim.fetched_at_utc.max())],
    "input": meta, "spark_version": spark.version, "spark_startup_s": round(spark_startup_s, 2),
    "parquet_write": write_status, "comparison": comparison, "timing": timing.to_dict("records"),
    "machine": {"cpus": os.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 1e9, 1), "platform": platform.platform()},
}
write_summary(ctx, summary)
print(json.dumps({k: summary[k] for k in ["spark_startup_s", "parquet_write"]}, indent=2))
print("Equivalent outputs:", comparison["equivalent"])
spark.stop()
""")

nbformat.write(new_notebook(cells=C, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"},
                                               "language_info": {"name": "python"}}), OUT)
print("wrote", OUT, len(C), "cells")
