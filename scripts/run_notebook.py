"""Execute a notebook top-to-bottom without modifying the source notebook.

Usage (from the repository root):
    uv run python scripts/run_notebook.py notebooks/data_engineering/01_source_audit.ipynb
    uv run python scripts/run_notebook.py <notebook> --timeout 3600

Writes to artifacts/notebook_runs/<notebook-name>/<UTC-timestamp>/:
    <notebook-name>.executed.ipynb   the notebook with all outputs (saved even if a cell fails)
    run.log                          start/end time, status, error (if any)
    run_summary.json + other files   written by the notebook itself
Exit code 0 = all cells ran; 1 = a cell failed (see run.log and the executed notebook).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notebook", type=Path)
    ap.add_argument("--timeout", type=int, default=3600, help="max seconds per cell (default 3600)")
    args = ap.parse_args()

    nb_path = args.notebook.resolve()
    if not nb_path.exists():
        print(f"Notebook not found: {nb_path}", file=sys.stderr)
        return 2
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = REPO_ROOT / "artifacts" / "notebook_runs" / nb_path.stem / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ["ZARIYA_RUN_DIR"] = str(run_dir)
    os.environ["ZARIYA_RUN_ID"] = stamp

    nb = nbformat.read(nb_path, as_version=4)
    client = NotebookClient(nb, timeout=args.timeout, kernel_name="python3",
                            resources={"metadata": {"path": str(REPO_ROOT)}})
    started = time.monotonic()
    status, error = "success", ""
    print(f"Running {nb_path.name} -> {run_dir}")
    try:
        client.execute()
    except CellExecutionError as exc:
        status, error = "failed", str(exc)
    except Exception:  # kernel died, timeout, etc.
        status, error = "failed", traceback.format_exc()
    finally:
        out_nb = run_dir / f"{nb_path.stem}.executed.ipynb"
        nbformat.write(nb, out_nb)
        duration = time.monotonic() - started
        shown = nb_path.relative_to(REPO_ROOT).as_posix() if nb_path.is_relative_to(REPO_ROOT) else str(nb_path)
        (run_dir / "run.log").write_text(
            f"notebook: {shown}\nrun_id: {stamp}\nstatus: {status}\n"
            f"duration_seconds: {duration:.1f}\n\n{error}\n",
            encoding="utf-8",
        )
    print(f"Status: {status} ({duration:.0f}s). Executed notebook: {out_nb}")
    if error:
        print(error[-3000:], file=sys.stderr)
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
