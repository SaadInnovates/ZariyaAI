# PySpark ETL Decision

Status: **Experiment planned for Sprint 2 — not yet run.** Production ETL = Pandas (ADR-0003).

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
| Java | Spark 4.3.0 docs: "Spark runs on Java 17/21/25" | OpenJDK 21.0.9 (Android Studio JBR), `JAVA_HOME` set ✅ |
| Python | Spark 4.3.0 docs: Python 3.11+ | uv-managed 3.12 ✅ |
| `pyspark` package | Installed into the project venv (large download, ~hundreds of MB) | Not yet installed |
| Worker Python | `PYSPARK_PYTHON` / `PYSPARK_DRIVER_PYTHON` = the venv's Python (set in the notebook via `sys.executable`) | Handled in the notebook |
| `HADOOP_HOME` + `winutils.exe` (+ `hadoop.dll`) | Spark's docs page does not cover this; it is a commonly reported Windows requirement for **writing** files through Hadoop's local filesystem layer. We will test whether it's needed. | Not set |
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

⏳ Pending — to be filled from the executed notebook (row counts, correctness comparison, timings, memory,
environment, decision).
