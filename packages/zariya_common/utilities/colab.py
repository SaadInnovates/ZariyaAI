"""Helpers for the ML notebooks (notebooks/machine_learning) on Google Colab — the same notebooks also run locally.

Real AMIS data must not be published (the repo and workflow artifacts are public), so everything moves through the
PRIVATE Supabase Storage bucket with the RAW_S3_* keys:

    exports/ml/<snapshot id>.tar.gz and exports/ml/latest.tar.gz     dataset snapshot (workflow ml-dataset.yml)
    exports/ml_runs/<snapshot id>/<notebook>.tar.gz                   results of one notebook run (this module)

On Colab the keys come from Colab Secrets (key icon in the left bar, "Notebook access" switched on); locally from
`.env`. Secret VALUES are never printed — only which names were found.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path
from typing import Any

from zariya_common.config.settings import get_settings

SNAPSHOT_PREFIX = "exports/ml"
RESULTS_PREFIX = "exports/ml_runs"
SECRET_NAMES = ("RAW_S3_ENDPOINT", "RAW_S3_REGION", "RAW_S3_BUCKET", "RAW_S3_ACCESS_KEY_ID", "RAW_S3_SECRET_ACCESS_KEY")
REQUIRED_SECRETS = ("RAW_S3_ENDPOINT", "RAW_S3_ACCESS_KEY_ID", "RAW_S3_SECRET_ACCESS_KEY")
MIN_PANDAS_MAJOR = 3
_SNAPSHOT_MEMBER = re.compile(r"^data/ml_snapshots/(?P<id>[A-Za-z0-9_.-]+)/(?P<file>[A-Za-z0-9_.-]+)$")


class SnapshotError(RuntimeError):
    pass


def in_colab() -> bool:
    return "google.colab" in sys.modules


def ensure_runtime() -> dict[str, str]:
    """The project code expects pandas >= 3. Colab ships an older pandas: the setup cell installs a new one, but a
    copy imported before the install stays in memory — then the runtime is restarted once (re-run all cells)."""
    import pandas as pd

    if int(pd.__version__.split(".")[0]) < MIN_PANDAS_MAJOR:
        if in_colab():
            print(f"pandas {pd.__version__} is loaded; restarting the runtime to load the new version. "
                  "When it is back, run all cells again (Runtime > Run all).")
            os.kill(os.getpid(), 9)
        raise RuntimeError(f"pandas >= {MIN_PANDAS_MAJOR} needed, found {pd.__version__} (run `uv sync --group notebooks --group ingest`)")
    import numpy as np

    return {"python": sys.version.split()[0], "pandas": pd.__version__, "numpy": np.__version__}


def load_secrets() -> list[str]:
    """Put the RAW_S3_* keys into os.environ (Colab Secrets, else `.env`). Returns the names found, never values."""
    get_settings()                                     # loads .env locally (never overrides real env variables)
    if in_colab():
        from google.colab import userdata

        for name in SECRET_NAMES:
            if os.environ.get(name):
                continue
            try:
                value = userdata.get(name)
            except Exception:                          # SecretNotFoundError / NotebookAccessError
                value = None
            if value:
                os.environ[name] = value
    return [n for n in SECRET_NAMES if os.environ.get(n)]


def s3_client():
    missing = [n for n in REQUIRED_SECRETS if not os.environ.get(n)]
    if missing:
        where = "Colab Secrets (key icon, Notebook access ON)" if in_colab() else ".env"
        raise SnapshotError(f"missing {', '.join(missing)} — add them to {where}")
    import boto3

    client = boto3.client("s3", endpoint_url=os.environ["RAW_S3_ENDPOINT"], region_name=os.environ.get("RAW_S3_REGION"),
                          aws_access_key_id=os.environ["RAW_S3_ACCESS_KEY_ID"],
                          aws_secret_access_key=os.environ["RAW_S3_SECRET_ACCESS_KEY"])
    return client, os.environ.get("RAW_S3_BUCKET", "zariya-raw")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_root() -> Path:
    return get_settings().data_dir / "ml_snapshots"


def verify_snapshot(directory: Path) -> dict[str, Any]:
    """Check every file listed in manifest.json against its sha256. Returns the manifest."""
    directory = Path(directory)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise SnapshotError(f"{directory} has no manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for name, expected in manifest["files_sha256"].items():
        p = directory / name
        if not p.exists():
            raise SnapshotError(f"snapshot file missing: {name}")
        if _sha256(p) != expected:
            raise SnapshotError(f"sha256 mismatch for {name}: the snapshot is damaged or was changed")
    if manifest.get("snapshot_id") != directory.name:
        raise SnapshotError(f"folder {directory.name} does not match snapshot id {manifest.get('snapshot_id')}")
    return manifest


def _newest_local(root: Path) -> Path | None:
    dirs = [d for d in root.glob("*") if (d / "manifest.json").exists()] if root.exists() else []
    return max(dirs, key=lambda d: d.name) if dirs else None


def fetch_snapshot(snapshot: str = "latest", root: Path | None = None, client=None) -> Path:
    """Folder of the verified snapshot `snapshot` (an id or "latest"). A snapshot already on disk is reused;
    otherwise it is downloaded from the private bucket. Without bucket keys, "latest" falls back to the newest
    local snapshot (e.g. one built with `manage.py export_ml_dataset`)."""
    root = Path(root) if root else snapshot_root()
    if snapshot != "latest" and (root / snapshot / "manifest.json").exists():
        verify_snapshot(root / snapshot)
        return root / snapshot
    if client is None:
        try:
            client = s3_client()
        except SnapshotError:
            local = _newest_local(root) if snapshot == "latest" else None
            if local is None:
                raise
            print(f"no bucket keys: using the newest local snapshot {local.name}")
            verify_snapshot(local)
            return local
    s3, bucket = client
    data = s3.get_object(Bucket=bucket, Key=f"{SNAPSHOT_PREFIX}/{snapshot}.tar.gz")["Body"].read()
    snap_id = None
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = [m for m in tar.getmembers() if m.isfile()]
        for m in members:
            match = _SNAPSHOT_MEMBER.match(m.name)
            if not match:
                raise SnapshotError(f"unexpected file in the snapshot archive: {m.name!r}")
            if snap_id not in (None, match["id"]):
                raise SnapshotError("the archive holds more than one snapshot")
            snap_id = match["id"]
        if snap_id is None:
            raise SnapshotError("the snapshot archive is empty")
        dest = root / snap_id
        dest.mkdir(parents=True, exist_ok=True)
        for m in members:
            (dest / _SNAPSHOT_MEMBER.match(m.name)["file"]).write_bytes(tar.extractfile(m).read())
    verify_snapshot(dest)
    print(f"downloaded {len(data) / 1e6:.1f} MB: snapshot {snap_id} (sha256 verified)")
    return dest


def results_key(snapshot_id: str, name: str) -> str:
    return f"{RESULTS_PREFIX}/{snapshot_id}/{name}.tar.gz"


def results_tag(notebook: str, quick: bool) -> str:
    """QUICK smoke runs are stored apart from full runs, so they never count as (or overwrite) real results."""
    return f"{notebook}-quick" if quick else notebook


def results_exist(snapshot_id: str, name: str, client=None) -> bool:
    """True if exports/ml_runs/<snapshot id>/<name>.tar.gz is in the bucket (False without bucket keys)."""
    if client is None:
        try:
            client = s3_client()
        except SnapshotError:
            return False
    s3, bucket = client
    try:
        s3.head_object(Bucket=bucket, Key=results_key(snapshot_id, name))
        return True
    except Exception:                                  # botocore ClientError 404 / 403
        return False


def list_results(snapshot_id: str, client=None) -> list[str]:
    """Names of the result archives stored for a snapshot."""
    s3, bucket = client or s3_client()
    prefix = f"{RESULTS_PREFIX}/{snapshot_id}/"
    objs = s3.list_objects_v2(Bucket=bucket, Prefix=prefix).get("Contents", [])
    return sorted(o["Key"][len(prefix):].removesuffix(".tar.gz") for o in objs if o["Key"].endswith(".tar.gz"))


def upload_results(snapshot_id: str, name: str, paths: list[Path | str], client=None) -> str | None:
    """Pack repo-relative `paths` (files or folders) into exports/ml_runs/<snapshot id>/<name>.tar.gz.
    Without bucket keys (local run) nothing is uploaded: the files are already on this machine."""
    repo = get_settings().repo_root
    if client is None:
        try:
            client = s3_client()
        except SnapshotError as e:
            print(f"not uploaded ({e}); results stay in the local folders")
            return None
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in paths:
            p = Path(p)
            full = p if p.is_absolute() else repo / p
            if full.exists():
                tar.add(full, arcname=full.resolve().relative_to(repo.resolve()).as_posix())
    s3, bucket = client
    key = results_key(snapshot_id, name)
    s3.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    print(f"uploaded {len(buf.getvalue()) / 1e6:.2f} MB to the private bucket: {key}")
    return key


def download_results(snapshot_id: str, name: str, client=None) -> list[str]:
    """Unpack exports/ml_runs/<snapshot id>/<name>.tar.gz into the repo (safe 'data' filter). Returns file names."""
    repo = get_settings().repo_root
    s3, bucket = client or s3_client()
    data = s3.get_object(Bucket=bucket, Key=results_key(snapshot_id, name))["Body"].read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(repo, filter="data")
        return [m.name for m in tar.getmembers() if m.isfile()]
