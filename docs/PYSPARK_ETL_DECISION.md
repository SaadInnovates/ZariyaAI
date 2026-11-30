# PySpark ETL Decision

Status: **Official experiment executed 2026-11-30 (run `20261130T164434Z`, one full backfilled year).**
Production ETL = Pandas (ADR-0003). Conclusion: **production Spark is not justified.**

## 1. Jupyter, Pandas and Spark are complementary

| Thing | What it is | Role in Zariya |
|---|---|---|
| Jupyter | An interactive environment for running code cell by cell | Where we explore, validate and run experiments |
| Pandas | An in-memory DataFrame library (single machine, single process) | MVP production ETL and most analysis |
| Apache Spark | A distributed data-processing engine (JVM) that splits work across cores/machines | Evaluated in a local experiment |
| PySpark | The Python API for Spark | Used *inside* a Jupyter notebook, in local mode |

"Local mode" means Spark runs entirely on your laptop, using its CPU cores as workers — no cluster.
Spark pays a fixed start-up and coordination cost; on small data, Pandas is usually faster. Spark pays off
when data no longer fits comfortably in one machine's memory or when work must be spread across machines.

## 2. The experiment (`notebooks/data_engineering/06_pyspark_etl_experiment.ipynb`)

**Input:** the same raw/interim sample used by the Pandas notebook 04 (identical files, recorded by hash).

**Steps (mirroring the Pandas pipeline):**
1. Start a local `SparkSession` (`master("local[*]")`, `spark.driver.memory=2g`, session time zone UTC).
2. Read input; print and check schemas.
3. Cleaning: type casting, trimming, null handling, commodity/market alias mapping (joined from the same alias
   tables exported to CSV), unit conversion with the same factors, duplicate removal on the natural key.
4. Aggregations: `groupBy` commodity × market × week/month (min/max/mean, counts).
5. Window functions: lag-1 change, 7-step rolling mean per series (ordered by date) — matching Pandas outputs.
6. Write to Parquet under `data/processed/spark/`.
7. **Correctness comparison** with Pandas output: row counts, natural-key set equality, column-wise value
   differences within a numeric tolerance (e.g. 1e-6), null patterns. Any mismatch is investigated, not ignored.
8. **Timing** (controlled, environment-specific): Spark session start-up measured separately; each pipeline run
   repeated (e.g. 5 times, median reported) after a warm-up; same machine, same input, other apps closed.
9. **Memory:** driver process peak RSS (via `psutil`) and Pandas process peak; noted as approximate.
10. Write `run_summary.json` and a short comparison table to `artifacts/metrics/pyspark_vs_pandas.*`.

We do **not** claim Spark is faster or slower in general from this run; it describes this dataset on this machine.

## 3. Windows prerequisites (verify before running)

| Item | Requirement | Current state (2026-11-26) |
|---|---|---|
| Java | Spark 4.3.0 docs: "Spark runs on Java 17/21/25" | Android Studio JBR 21.0.9 **fails**: `Module jdk.incubator.vector not found` (JBR is a trimmed JDK). **Fixed 2026-11-28:** Temurin 21.0.13.1 LTS ZIP (SHA-256 verified) in `C:\Users\<you>\.jdks\`, used via `SPARK_JAVA_HOME` in `.env`; the system `JAVA_HOME` is unchanged ✅ |
| Python | Spark 4.3.0 docs: Python 3.11+ | uv-managed 3.12 ✅ |
| `pyspark` package | Optional `spark` group: `uv sync --group spark` | pyspark 4.3.0 installed ✅ |
| Worker Python | `PYSPARK_PYTHON` / `PYSPARK_DRIVER_PYTHON` = the venv's Python (set in the notebook via `sys.executable`) | Handled in the notebook |
| `HADOOP_HOME` + `winutils.exe` (+ `hadoop.dll`) | Needed for Spark file **writes** on Windows. **Verified 2026-11-28:** Parquet write fails with `FileNotFoundException: HADOOP_HOME and hadoop.home.dir are unset`. Reads, transformations and the in-memory comparison work. | Not set. Remediation options below (not applied: third-party binaries need your approval) |
| RAM | Driver capped at 2 GB; machine has 7.4 GB total | Close other heavy apps |

**Verification commands** (run in Sprint 2 after the env exists — I will confirm exact output with you):

```powershell
java -version
echo $env:JAVA_HOME
uv run python -c "import pyspark; print(pyspark.__version__)"
```

```bat
java -version
echo %JAVA_HOME%
uv run python -c "import pyspark; print(pyspark.__version__)"
```

### If file writes fail on Windows (e.g. errors mentioning `winutils`, `HADOOP_HOME` or `NativeIO$Windows`)

Options, in order of preference — we'll pick one together when/if it happens:

1. **Run the notebook's Spark part in Docker** (Linux Spark image, project folder mounted). No third-party
   Windows binaries on your machine; Docker Desktop is needed anyway.
2. **Install Hadoop Windows native helpers** (`winutils.exe`, `hadoop.dll`) matching the Hadoop version bundled
   with PySpark, set `HADOOP_HOME` and add `%HADOOP_HOME%\bin` to `PATH`. Apache does not publish official
   Windows builds of these; community builds exist — review the source before using them.
3. **If the JBR (Android Studio) JDK causes problems**, install a standard JDK 21 (e.g. Eclipse Temurin 21) and
   point `JAVA_HOME` to it.

Time-box: ≤ 0.5 day. If still blocked, record the verified error and remediation path here, mark DE-16 as
blocked-with-remediation, and continue — the Pandas pipeline is unaffected.

## 4. Production adoption criteria

Spark replaces Pandas in production only if **all** of these hold, with measurements:

1. **Need:** at least one of
   - the Pandas ETL's peak memory exceeds ~50% of the production VPS RAM after reasonable optimisation
     (dtypes, chunked reads, Parquet, column pruning), or
   - incremental ETL runtime persistently exceeds its schedule window (e.g. > 15 min for a daily run), or
   - data volume/sources grow (e.g. national coverage, many years of high-frequency data) such that the above is
     projected within the next planning period;
2. **Correctness parity:** Spark output matches the validated Pandas output on the same input;
3. **Operability:** the extra JVM/container footprint fits the VPS budget, and the job can be run and debugged
   with documented commands;
4. **Simpler alternatives considered** (e.g. DuckDB/Polars, better indexing, incremental processing) and rejected
   with reasons.

If adopted: a small reusable job in `pipelines/pyspark/` running in local mode inside a container —
still **no cluster**.

## 5. Results

### Preliminary run — 2026-11-28, run `20261128T053545Z` (Claude, small sample while the backfill runs)

Input: 74 AMIS city-view pages (2026-11-03 → 2026-11-27) → 4,802 interim rows. Machine: 12 logical cores, 8 GB RAM,
Windows 11, Spark 4.3.0 `local[*]`, driver memory 2 GB, Temurin 21.

| Check | Result |
|---|---|
| Output rows Pandas / PySpark | 341 / 341 |
| Keys only in one engine | 0 / 0 |
| Max absolute difference (min/max/FQP/avg PKR/kg) | 0.0 |
| Quality-status mismatches | 0 |
| Window functions (lag % change, 7-row rolling mean) | identical (max diff 0.0) |
| **Equivalent** | **yes** |
| Parquet write from Spark | **failed**: Windows `winutils` (see §3) |

| Engine | Start-up | Median pipeline (5 runs) | Extra memory |
|---|---|---|---|
| Pandas | 0 s | **0.23 s** | ~5 MB |
| PySpark `local[*]` | 38.7 s | 2.90 s | ~1,339 MB (JVM) |

Note: this run's alias export still included inactive commodities (e.g. Potato Store), giving 341 rows vs 318 in the
production-equivalent reference. Both engines used the same lookups, so equivalence holds; the export is now
active-only for the official run.

**Interpretation (this data, this machine):** identical results; Pandas is about 12× faster per run and avoids Spark's
~39 s start-up and ~1.3 GB JVM footprint. Even a full year (~1,100 pages) stays far below the adoption thresholds
in §4 (memory > 50% of VPS RAM, runtime > the schedule window).

### Official run — 2026-11-30, run `20261130T164434Z`

Input: one full year of AMIS city-view pages (2025-11-30 → 2026-11-30, Lahore/Faisalabad/Multan) prepared by notebook 04
run `20261130T150131Z`: **1,110 pages → 67,764 interim rows** (62,325 of them commodities outside our catalog, dropped by
both engines via the same active-only alias table) → **5,384 output rows**. Machine: 12 logical cores, 8 GB RAM, Windows 11,
Spark 4.3.0 `local[*]`, Temurin 21. **Driver memory 1 GB** (lowered from 2 GB because only ~2.6 GB RAM was free; an
earlier attempt the same evening was killed by Windows for low memory while Docker Desktop and a browser were open).
Git commit `8e33346`.

| Check | Result |
|---|---|
| Output rows Pandas / PySpark | 5,384 / 5,384 |
| Keys only in one engine | 0 / 0 |
| Max absolute difference (min/max/FQP/avg PKR/kg) | 0.0 |
| Quality-status mismatches | 0 |
| Window: 7-row rolling mean | identical (max diff 0.0) |
| Window: lag-1 % change (rounded to 2 dp) | max diff **0.01 percentage points** — rounding of exact halves (Spark `round` = half-up, pandas = half-to-even); not a logic difference |
| Pandas output = notebook 04 reference | yes |
| **Equivalent** | **yes** |
| Parquet write from Spark | **failed** again: Windows `winutils` / `HADOOP_HOME` (see §3) |

| Engine | Start-up | Median pipeline (5 runs) | Min–max | Extra memory |
|---|---|---|---|---|
| Pandas | 0 s | **2.20 s** | 2.18–2.34 s | ~34 MB |
| PySpark `local[*]` | 19.3 s | 4.89 s | 4.41–12.03 s | ~1,560 MB (JVM) |

(Pandas end-to-end in notebook 04, including reading the 1,110 raw pages: 6.38 s.)

**Interpretation (this data, this machine):** identical results. Pandas is ~2.2× faster per run (the gap narrowed from
~12× on the small sample, as expected: Spark's fixed overhead matters less as data grows) and avoids Spark's ~19 s
start-up and ~1.5 GB JVM footprint — which on this 8 GB machine was enough to get a run killed. A full year is ~5k
clean rows; even all 19 years (~51k observations) is tiny for a single process. None of the §4 adoption criteria is
close to being met.

### Decision (final, 2026-11-30)
**Keep Pandas for production ETL. Do not adopt Spark.** Revisit only if a §4 criterion is measured (e.g. national
coverage with many more markets/commodities); consider DuckDB/Polars first. DE-16 (local PySpark experiment) is
**done**; the Windows Parquet write remains a documented environment limitation with remediation in §3 — it does not
affect the comparison (done in memory) or the production pipeline.
