"""Run bookkeeping shared by all notebooks: run id, run folder, environment info, summary file.

When a notebook is executed by `scripts/run_notebook.py`, the runner sets ZARIYA_RUN_DIR and
ZARIYA_RUN_ID so the notebook writes its outputs next to the executed copy. When run
interactively in JupyterLab, a new `<timestamp>-interactive` folder is created instead.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from zariya_common.config.settings import get_settings
from zariya_common.utilities.timeutils import PKT, utc_now, utc_stamp


@dataclass
class RunContext:
    notebook: str
    run_id: str
    run_dir: Path
    started_at: datetime
    outputs: list[str] = field(default_factory=list)

    def path(self, filename: str) -> Path:
        """Path for an output file inside the run folder (and remember it for the summary)."""
        p = self.run_dir / filename
        self.outputs.append(p.relative_to(get_settings().repo_root).as_posix())
        return p


def start_run(notebook: str) -> RunContext:
    started = utc_now()
    run_dir_env = os.environ.get("ZARIYA_RUN_DIR")
    if run_dir_env:
        run_dir = Path(run_dir_env)
        run_id = os.environ.get("ZARIYA_RUN_ID", run_dir.name)
    else:
        run_id = f"{utc_stamp(started)}-interactive"
        run_dir = get_settings().artifacts_dir / "notebook_runs" / notebook / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return RunContext(notebook, run_id, run_dir, started)


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             cwd=get_settings().repo_root, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else "no-commits-yet"
    except (OSError, subprocess.TimeoutExpired):
        return "git-unavailable"


def environment_info(packages: tuple[str, ...] = ("pandas", "numpy", "requests", "beautifulsoup4", "pyarrow")) -> dict[str, Any]:
    versions = {}
    for pkg in packages:
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = None
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "git_commit": git_commit(),
        "packages": versions,
    }


def write_summary(ctx: RunContext, summary: dict[str, Any]) -> Path:
    finished = utc_now()
    payload = {
        "notebook": ctx.notebook,
        "run_id": ctx.run_id,
        "started_at_utc": ctx.started_at.isoformat(),
        "finished_at_utc": finished.isoformat(),
        "finished_at_pkt": finished.astimezone(PKT).isoformat(),
        "duration_seconds": round((finished - ctx.started_at).total_seconds(), 1),
        "environment": environment_info(),
        "outputs": ctx.outputs,
        **summary,
    }
    path = ctx.run_dir / "run_summary.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path
